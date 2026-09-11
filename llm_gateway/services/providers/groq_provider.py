import httpx
from config import settings
from services.providers.base_provider import BaseProvider, UnifiedRequest, UnifiedResponse, Message


GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


class GroqProvider(BaseProvider):
    def __init__(self):
        if not settings.GROQ_API_KEY:
            raise ValueError("GROQ_API_KEY não configurada")
        self.api_key = settings.GROQ_API_KEY

    def _mensagens(self, messages: list[Message]) -> list[dict]:
        return [{"role": msg.role, "content": msg.content} for msg in messages]

    async def generate(self, request: UnifiedRequest) -> UnifiedResponse:
        payload = {
            "model": request.model,
            "messages": self._mensagens(request.messages),
            "temperature": request.temperature,
            "stream": False,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            resposta = await client.post(
                GROQ_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            )
            resposta.raise_for_status()
            data = resposta.json()

        escolha = data["choices"][0]["message"]["content"]
        usage = data.get("usage") or {}
        prompt_tokens = usage.get("prompt_tokens", 0)
        completion_tokens = usage.get("completion_tokens", 0)
        total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)

        return UnifiedResponse(
            content=escolha,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            provider="groq",
            model=request.model,
        )

    async def stream(self, request: UnifiedRequest):
        payload = {
            "model": request.model,
            "messages": self._mensagens(request.messages),
            "temperature": request.temperature,
            "stream": True,
        }
        async with httpx.AsyncClient(timeout=60.0) as client:
            async with client.stream(
                "POST",
                GROQ_URL,
                headers={"Authorization": f"Bearer {self.api_key}"},
                json=payload,
            ) as resposta:
                resposta.raise_for_status()
                async for line in resposta.aiter_lines():
                    if not line.startswith("data: "):
                        continue
                    data = line[6:]
                    if data.strip() == "[DONE]":
                        break
                    import json
                    evento = json.loads(data)
                    delta = evento["choices"][0].get("delta") or {}
                    texto = delta.get("content")
                    if texto:
                        yield texto
