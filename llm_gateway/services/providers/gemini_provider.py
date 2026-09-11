from google import genai
from google.genai import types
from config import settings
from services.providers.base_provider import BaseProvider, UnifiedRequest, UnifiedResponse, Message

# 1. No novo SDK, inicializamos um objeto Client central
client = genai.Client(api_key=settings.GEMINI_API_KEY)

class GeminiProvider(BaseProvider):
    
    def _traduzir_mensagens(self, messages: list[Message]) -> list[types.Content]:
        """
        O novo SDK exige os objetos types.Content e types.Part para formatar
        o histórico de mensagens corretamente.
        """
        gemini_messages = []
        for msg in messages:
            role = "model" if msg.role == "assistant" else "user"
            gemini_messages.append(
                types.Content(
                    role=role, 
                    parts=[types.Part.from_text(text=msg.content)]
                )
            )
        return gemini_messages

    async def generate(self, request: UnifiedRequest) -> UnifiedResponse:
        """Chamada padrão (espera a resposta inteira ficar pronta)."""
        
        mensagens = self._traduzir_mensagens(request.messages)
        
        # 2. As chamadas assíncronas agora ficam dentro de client.aio.models
        resposta = await client.aio.models.generate_content(
            model=request.model,
            contents=mensagens,
            config=types.GenerateContentConfig(
                temperature=request.temperature,
            )
        )
        
        # Extrai os tokens usando a mesma nomenclatura da API
        meta = resposta.usage_metadata
        prompt_tokens = meta.prompt_token_count if meta else 0
        completion_tokens = meta.candidates_token_count if meta else 0
        total_tokens = meta.total_token_count if meta else 0

        return UnifiedResponse(
            content=resposta.text,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=total_tokens,
            provider="gemini",
            model=request.model
        )

    async def stream(self, request: UnifiedRequest):
        """Chamada em Streaming (devolve a resposta pedaço por pedaço)."""
        
        mensagens = self._traduzir_mensagens(request.messages)
        
        # 3. O streaming ganhou um método dedicado: generate_content_stream
        resposta_stream = await client.aio.models.generate_content_stream(
            model=request.model,
            contents=mensagens,
            config=types.GenerateContentConfig(
                temperature=request.temperature,
            )
        )
        
        async for chunk in resposta_stream:
            if chunk.text:
                yield chunk.text

    async def embed(self, textos: list[str], model: str, task_type: str) -> tuple[list[list[float]], int]:
        res = await client.aio.models.embed_content(
            model=model,
            contents=textos,
            config=types.EmbedContentConfig(task_type=task_type),
        )
        vetores = [item.values for item in res.embeddings]
        tokens = 0
        meta = getattr(res, "usage_metadata", None)
        if meta and getattr(meta, "prompt_token_count", None):
            tokens = meta.prompt_token_count
        else:
            tokens = sum(len(t) for t in textos) // 4
        return vetores, tokens