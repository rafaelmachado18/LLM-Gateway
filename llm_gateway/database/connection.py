from sqlalchemy import create_engine
from sqlalchemy.orm import declarative_base, sessionmaker
from config import settings

# Cria o motor de conexão usando a URL validada pelo Pydantic Settings
engine = create_engine(settings.DATABASE_URL)

# Configura a fábrica de sessões do banco de dados
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# Classe base que nossos modelos vão herdar para gerar as tabelas automaticamente
Base = declarative_base()

def get_db():
    """Gerenciador de contexto para injetar a sessão do banco nas rotas do FastAPI."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()