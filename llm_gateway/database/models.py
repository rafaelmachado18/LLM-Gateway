import uuid
from datetime import datetime
from sqlalchemy import Column, String, Integer, Float, DateTime, Boolean
from database.connection import Base


class RequestLog(Base):
    __tablename__ = "request_logs"

    id = Column(String, primary_key=True, default=lambda: str(uuid.uuid4()))
    api_key = Column(String, nullable=False, index=True)

    requested_provider = Column(String, nullable=False)
    requested_model = Column(String, nullable=False)
    served_provider = Column(String, nullable=False)
    served_model = Column(String, nullable=False)

    prompt_tokens = Column(Integer, default=0)
    completion_tokens = Column(Integer, default=0)
    total_tokens = Column(Integer, default=0)
    cost = Column(Float, default=0.0)
    latency_ms = Column(Integer, nullable=False)
    status_code = Column(Integer, nullable=False)

    created_at = Column(DateTime, default=datetime.utcnow)


class ApiKey(Base):
    __tablename__ = "api_keys"

    key = Column(String, primary_key=True)
    team = Column(String, nullable=False, index=True)
    active = Column(Boolean, nullable=False, default=True)
    max_tokens = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=datetime.utcnow)
