import time
from fastapi import HTTPException
from database.redis_connection import redis_client


class RateLimiter:
    def __init__(self, max_tokens: int, refill_rate_per_sec: float):
        self.max_tokens = max_tokens
        self.refill_rate = refill_rate_per_sec

    async def check_limit(self, api_key: str, estimated_tokens: int, max_tokens: int | None = None):
        teto = max_tokens if max_tokens is not None else self.max_tokens
        tokens_key = f"rate_limit:{api_key}:tokens"
        time_key = f"rate_limit:{api_key}:last_time"

        async with redis_client.pipeline(transaction=True) as pipe:
            pipe.get(tokens_key)
            pipe.get(time_key)
            results = await pipe.execute()

            current_tokens_str = results[0]
            last_time_str = results[1]
            now = time.time()

            if current_tokens_str is None:
                current_tokens = float(teto)
            else:
                current_tokens = float(current_tokens_str)
                last_time = float(last_time_str or now)
                time_passed = now - last_time
                refill = time_passed * self.refill_rate
                current_tokens = min(teto, current_tokens + refill)

            if current_tokens < estimated_tokens:
                raise HTTPException(
                    status_code=429,
                    detail=(
                        f"Rate limit exceeded. Try again later. "
                        f"Required: {estimated_tokens}, Available: {int(current_tokens)}"
                    ),
                )

            current_tokens -= estimated_tokens
            pipe.set(tokens_key, current_tokens)
            pipe.set(time_key, now)
            await pipe.execute()

    async def refund(self, api_key: str, tokens: int, max_tokens: int | None = None):
        if tokens <= 0:
            return
        teto = max_tokens if max_tokens is not None else self.max_tokens
        tokens_key = f"rate_limit:{api_key}:tokens"
        atual = await redis_client.get(tokens_key)
        if atual is None:
            return
        novo = min(teto, float(atual) + tokens)
        await redis_client.set(tokens_key, novo)
