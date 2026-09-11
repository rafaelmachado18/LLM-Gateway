import asyncio
from services.providers.base_provider import BaseProvider, UnifiedRequest, UnifiedResponse

class MockProvider(BaseProvider):
    async def generate(self, request: UnifiedRequest) -> UnifiedResponse:
        # Simula o tempo de latência de uma IA processando a resposta
        await asyncio.sleep(0.5)
        
        return UnifiedResponse(
            content="[FALLBACK ATIVADO - PROVEDOR DE SEGURANÇA] A IA principal falhou, mas o Gateway interceptou a queda e entregou esta mensagem.",
            prompt_tokens=10,
            completion_tokens=25,
            total_tokens=35,
            provider="mock",
            model="mock-v1"
        )

    async def stream(self, request: UnifiedRequest):
        # Simula o stream de pedaços da resposta
        await asyncio.sleep(0.2)
        yield "[FALLBACK ATIVADO] "
        await asyncio.sleep(0.2)
        yield "O sistema "
        await asyncio.sleep(0.2)
        yield "de resiliência "
        await asyncio.sleep(0.2)
        yield "funcionou!"