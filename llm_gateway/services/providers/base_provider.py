from abc import ABC, abstractmethod
from pydantic import BaseModel, Field, field_validator
from typing import List, Literal, Optional, Union


class Message(BaseModel):
    role: Literal["system", "user", "assistant"]
    content: str = Field(..., min_length=1, max_length=100_000)


class UnifiedRequest(BaseModel):
    provider: str = Field(..., min_length=1, max_length=50)
    model: str = Field(..., min_length=1, max_length=100)
    messages: List[Message] = Field(..., min_length=1, max_length=100)
    temperature: Optional[float] = Field(default=0.7, ge=0.0, le=2.0)
    stream: Optional[bool] = False


class UnifiedResponse(BaseModel):
    content: str
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int
    provider: str
    model: str
    cost: float = 0.0


class EmbeddingRequest(BaseModel):
    input: Union[str, List[str]]
    model: str = Field(default="gemini-embedding-001", min_length=1, max_length=100)
    provider: str = Field(default="gemini", min_length=1, max_length=50)
    task_type: str = Field(default="RETRIEVAL_DOCUMENT", min_length=1, max_length=64)

    @field_validator("input")
    @classmethod
    def validate_input(cls, v: Union[str, List[str]]) -> Union[str, List[str]]:
        if isinstance(v, str):
            if not v.strip():
                raise ValueError("input não pode ser vazio.")
            if len(v) > 100_000:
                raise ValueError("input excede o tamanho máximo permitido.")
            return v
        if not v:
            raise ValueError("lista de input não pode ser vazia.")
        if len(v) > 100:
            raise ValueError("máximo de 100 textos por requisição de embeddings.")
        for item in v:
            if not isinstance(item, str) or not item.strip():
                raise ValueError("todos os itens de input devem ser strings não vazias.")
            if len(item) > 100_000:
                raise ValueError("item de input excede o tamanho máximo permitido.")
        return v


class EmbeddingResponse(BaseModel):
    provider: str
    model: str
    embeddings: List[List[float]]
    prompt_tokens: int
    cost: float = 0.0


class BaseProvider(ABC):

    @abstractmethod
    async def generate(self, request: UnifiedRequest) -> UnifiedResponse:
        pass

    @abstractmethod
    async def stream(self, request: UnifiedRequest):
        pass
