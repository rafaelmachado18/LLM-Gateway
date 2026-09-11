from sqlalchemy import Column, Integer, String, Text, DateTime
from sqlalchemy.sql import func
from .database import Base  # Importa a Base que definimos no database.py

class ChatMessage(Base):
    """
    Tabela que armazena o histórico de mensagens de cada conversa.
    Fundamental para a memória de curto prazo da IA.
    """
    __tablename__ = "messages"

    id = Column(Integer, primary_key=True, index=True)
    
    # O session_id agrupa todas as mensagens de um mesmo chat
    session_id = Column(String, index=True)
    
    # Define se a mensagem foi do usuário ou da própria IA
    role = Column(String) # 'user' ou 'assistant'
    
    # O conteúdo da mensagem (o texto em si)
    content = Column(Text)
    
    # Timestamp automático para mantermos a ordem cronológica correta
    created_at = Column(DateTime(timezone=True), server_default=func.now())

class UserSession(Base):
    """
    Tabela para armazenar informações extras sobre a sessão do usuário.
    Pode ser usada para guardar o nome do usuário ou preferências.
    """
    __tablename__ = "sessions"

    id = Column(Integer, primary_key=True, index=True)
    session_id = Column(String, unique=True, index=True)
    user_name = Column(String, nullable=True) # Onde ele lembrará quem é você