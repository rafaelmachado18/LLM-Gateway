import time
from sqlalchemy.orm import Session

from config import settings
from database.models import RequestLog
from services.pricing import calcular_custo
from services.providers.base_provider import UnifiedRequest, UnifiedResponse
from services.providers.gemini_provider import GeminiProvider
from services.providers.mock_provider import MockProvider

MODELOS_PADRAO = {
    "gemini": "gemini-2.5-flash",
    "groq": "llama-3.1-8b-instant",
    "anthropic": "claude-3-5-haiku-latest",
    "mock": "mock-v1",
}


class GatewayService:
    def __init__(
        self,
        db: Session,
        api_key: str,
        rate_limiter=None,
        estimated_tokens: int = 0,
        max_tokens: int | None = None,
    ):
        self.db = db
        self.api_key = api_key
        self.rate_limiter = rate_limiter
        self.estimated_tokens = estimated_tokens
        self.max_tokens = max_tokens
        self.providers = {"mock": MockProvider()}

        if settings.GEMINI_API_KEY:
            self.providers["gemini"] = GeminiProvider()
        if settings.GROQ_API_KEY:
            from services.providers.groq_provider import GroqProvider
            self.providers["groq"] = GroqProvider()
        if settings.ANTHROPIC_API_KEY:
            from services.providers.anthropic_provider import AnthropicProvider
            self.providers["anthropic"] = AnthropicProvider()

    def available_providers(self) -> list[str]:
        return list(self.providers.keys())

    def _cadeia(self, requested: str) -> list[str]:
        pedido = requested.lower()
        ordem: list[str] = []
        if pedido in self.providers:
            ordem.append(pedido)
        elif pedido not in MODELOS_PADRAO and pedido != "mock":
            print(f"[GATEWAY] Provedor '{pedido}' desconhecido. Seguindo a cadeia de fallback.")
        for nome in ("gemini", "groq", "anthropic", "mock"):
            if nome not in ordem and nome in self.providers:
                ordem.append(nome)
        return ordem

    def _adaptar_request(self, request: UnifiedRequest, provider_name: str) -> UnifiedRequest:
        if provider_name == request.provider.lower():
            return request
        return request.model_copy(
            update={
                "provider": provider_name,
                "model": MODELOS_PADRAO.get(provider_name, request.model),
            }
        )

    def _gravar_log(
        self,
        request: UnifiedRequest,
        served_provider: str,
        served_model: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        status_code: int,
    ) -> float:
        total = prompt_tokens + completion_tokens
        cost = calcular_custo(served_model, prompt_tokens, completion_tokens) if status_code == 200 else 0.0
        self.db.add(
            RequestLog(
                api_key=self.api_key,
                requested_provider=request.provider,
                requested_model=request.model,
                served_provider=served_provider,
                served_model=served_model,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total if status_code == 200 else 0,
                latency_ms=latency_ms,
                status_code=status_code,
                cost=cost,
            )
        )
        self.db.commit()
        return cost

    async def _estornar(self):
        if self.rate_limiter and self.estimated_tokens:
            await self.rate_limiter.refund(self.api_key, self.estimated_tokens, self.max_tokens)

    async def process_request(self, request: UnifiedRequest) -> UnifiedResponse:
        cadeia = self._cadeia(request.provider)
        if not cadeia:
            raise ValueError("Nenhum provedor disponível no Gateway.")

        start_time = time.time()
        last_exception = None

        for current_provider in cadeia:
            provider_instance = self.providers.get(current_provider)
            if not provider_instance:
                continue
            adapted = self._adaptar_request(request, current_provider)
            try:
                response = await provider_instance.generate(adapted)
                latency_ms = int((time.time() - start_time) * 1000)
                cost = self._gravar_log(
                    request=request,
                    served_provider=response.provider,
                    served_model=response.model,
                    prompt_tokens=response.prompt_tokens,
                    completion_tokens=response.completion_tokens,
                    latency_ms=latency_ms,
                    status_code=200,
                )
                response.cost = cost
                return response
            except Exception as e:
                print(
                    f"\n[GATEWAY ALERTA] Provedor '{current_provider}' falhou. "
                    f"Motivo: {e}. Acionando próximo da cadeia...\n"
                )
                last_exception = e
                continue

        latency_ms = int((time.time() - start_time) * 1000)
        self._gravar_log(
            request=request,
            served_provider="none",
            served_model="none",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            status_code=500,
        )
        await self._estornar()
        raise last_exception

    async def process_stream_request(self, request: UnifiedRequest):
        cadeia = self._cadeia(request.provider)
        if not cadeia:
            raise ValueError("Nenhum provedor disponível no Gateway.")

        start_time = time.time()
        last_exception = None

        for current_provider in cadeia:
            provider_instance = self.providers.get(current_provider)
            if not provider_instance:
                continue
            adapted = self._adaptar_request(request, current_provider)
            full_content = ""
            yielded = False
            try:
                async for chunk in provider_instance.stream(adapted):
                    yielded = True
                    full_content += chunk
                    yield chunk

                latency_ms = int((time.time() - start_time) * 1000)
                chars_entrada = sum(len(msg.content) for msg in request.messages)
                self._gravar_log(
                    request=request,
                    served_provider=current_provider,
                    served_model=adapted.model,
                    prompt_tokens=chars_entrada // 4,
                    completion_tokens=len(full_content) // 4,
                    latency_ms=latency_ms,
                    status_code=200,
                )
                return
            except Exception as e:
                last_exception = e
                print(f"\n[GATEWAY ALERTA] Stream '{current_provider}' falhou: {e}\n")
                if yielded:
                    yield f"\n[Erro no Streaming do Provedor: {str(e)}]"
                    latency_ms = int((time.time() - start_time) * 1000)
                    self._gravar_log(
                        request=request,
                        served_provider=current_provider,
                        served_model=adapted.model,
                        prompt_tokens=0,
                        completion_tokens=0,
                        latency_ms=latency_ms,
                        status_code=500,
                    )
                    await self._estornar()
                    return
                continue

        yield f"\n[GATEWAY] Todos os provedores falharam no streaming: {last_exception}"
        latency_ms = int((time.time() - start_time) * 1000)
        self._gravar_log(
            request=request,
            served_provider="none",
            served_model="none",
            prompt_tokens=0,
            completion_tokens=0,
            latency_ms=latency_ms,
            status_code=500,
        )
        await self._estornar()

    async def process_embeddings(self, textos: list[str], model: str, task_type: str):
        gemini = self.providers.get("gemini")
        if gemini is None or not hasattr(gemini, "embed"):
            raise ValueError("Embeddings exigem o provedor Gemini configurado.")

        start_time = time.time()
        try:
            vetores, prompt_tokens = await gemini.embed(textos, model=model, task_type=task_type)
            latency_ms = int((time.time() - start_time) * 1000)
            cost = self._gravar_log(
                request=UnifiedRequest(
                    provider="gemini",
                    model=model,
                    messages=[],
                ),
                served_provider="gemini",
                served_model=model,
                prompt_tokens=prompt_tokens,
                completion_tokens=0,
                latency_ms=latency_ms,
                status_code=200,
            )
            return vetores, prompt_tokens, cost
        except Exception:
            latency_ms = int((time.time() - start_time) * 1000)
            self._gravar_log(
                request=UnifiedRequest(provider="gemini", model=model, messages=[]),
                served_provider="none",
                served_model="none",
                prompt_tokens=0,
                completion_tokens=0,
                latency_ms=latency_ms,
                status_code=500,
            )
            await self._estornar()
            raise
