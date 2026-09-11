from abc import ABC, abstractmethod
from pydantic import BaseModel, Field
from typing import List, Optional, Union


class Message(BaseModel):
    role: str
    content: str


class UnifiedRequest(BaseModel):
    provider: str
    model: str
    messages: List[Message]
    temperature: Optional[float] = 0.7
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
    model: str = "gemini-embedding-001"
    provider: str = "gemini"
    task_type: str = "RETRIEVAL_DOCUMENT"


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
