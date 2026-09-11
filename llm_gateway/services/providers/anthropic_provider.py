from anthropic import AsyncAnthropic
from config import settings
from services.providers.base_provider import BaseProvider, UnifiedRequest, UnifiedResponse, Message


class AnthropicProvider(BaseProvider):
    def __init__(self):
        if not settings.ANTHROPIC_API_KEY:
            raise ValueError("ANTHROPIC_API_KEY não configurada")
        self.client = AsyncAnthropic(api_key=settings.ANTHROPIC_API_KEY)

    def _separar_sistema_e_mensagens(self, messages: list[Message]) -> tuple[str | None, list[dict]]:
        system_prompt = None
        anthropic_messages = []

        for msg in messages:
            if msg.role == "system":
                system_prompt = msg.content
            else:
                role = "assistant" if msg.role == "assistant" else "user"
                anthropic_messages.append({"role": role, "content": msg.content})

        return system_prompt, anthropic_messages

    async def generate(self, request: UnifiedRequest) -> UnifiedResponse:
        system_prompt, mensagens = self._separar_sistema_e_mensagens(request.messages)

        params = {
            "model": request.model,
            "messages": mensagens,
            "max_tokens": 4096,
            "temperature": request.temperature,
        }
        if system_prompt:
            params["system"] = system_prompt

        resposta = await self.client.messages.create(**params)
        usage = resposta.usage
        prompt_tokens = usage.input_tokens if usage else 0
        completion_tokens = usage.output_tokens if usage else 0

        return UnifiedResponse(
            content=resposta.content[0].text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
            provider="anthropic",
            model=request.model,
        )

    async def stream(self, request: UnifiedRequest):
        system_prompt, mensagens = self._separar_sistema_e_mensagens(request.messages)

        params = {
            "model": request.model,
            "messages": mensagens,
            "max_tokens": 4096,
            "temperature": request.temperature,
        }
        if system_prompt:
            params["system"] = system_prompt

        async with self.client.messages.stream(**params) as stream:
            async for text in stream.text_stream:
                yield text
