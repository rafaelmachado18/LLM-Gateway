# Preços aproximados em USD por 1 milhão de tokens (input, output).
PRECOS_POR_MODELO: dict[str, tuple[float, float]] = {
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.0-flash": (0.10, 0.40),
    "gemini-embedding-001": (0.15, 0.0),
    "llama-3.3-70b-versatile": (0.59, 0.79),
    "llama-3.1-8b-instant": (0.05, 0.08),
    "claude-3-5-haiku-latest": (0.80, 4.00),
    "claude-3-5-sonnet-latest": (3.00, 15.00),
    "mock-v1": (0.0, 0.0),
}

PRECO_PADRAO = (0.15, 0.60)


def calcular_custo(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    entrada, saida = PRECOS_POR_MODELO.get(model, PRECO_PADRAO)
    custo = (prompt_tokens * entrada + completion_tokens * saida) / 1_000_000
    return round(custo, 8)
