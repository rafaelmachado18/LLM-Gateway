import redis.asyncio as redis
from config import settings

# Cria o pool de conexões com o Redis usando a URL do nosso .env
# decode_responses=True garante que os retornos venham como string e não em bytes
redis_client = redis.from_url(settings.REDIS_URL, decode_responses=True)