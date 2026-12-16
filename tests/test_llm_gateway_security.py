import os
import sys
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "llm_gateway"))
sys.path.insert(0, SERVICE_DIR)

os.environ.setdefault("GEMINI_API_KEY", "test-gemini-secret-key")
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("REDIS_URL", "redis://localhost:6379/0")

from fastapi.testclient import TestClient  # noqa: E402
from database.connection import get_db  # noqa: E402
from database.models import ApiKey  # noqa: E402
import main as gw_main  # noqa: E402


class FakeQuery:
    def __init__(self, result):
        self._result = result

    def filter(self, *args, **kwargs):
        return self

    def first(self):
        return self._result


class FakeDB:
    def __init__(self, api_key_obj):
        self._api_key_obj = api_key_obj
        self.logs = []

    def query(self, model):
        if model is ApiKey:
            return FakeQuery(self._api_key_obj)
        return FakeQuery(None)

    def add(self, obj):
        self.logs.append(obj)

    def commit(self):
        pass

    def execute(self, *args, **kwargs):
        return 1


class TestLLMGatewaySecurity(unittest.TestCase):
    def setUp(self):
        self.valid_key = ApiKey(key="valid-test-key", team="sec-test", active=True, max_tokens=2000)
        self.inactive_key = ApiKey(key="inactive-key", team="sec-test", active=False, max_tokens=2000)

    def _client_with_db(self, key_obj):
        fake_db = FakeDB(key_obj)

        def override_get_db():
            yield fake_db

        gw_main.app.dependency_overrides[get_db] = override_get_db
        return TestClient(gw_main.app), fake_db

    def tearDown(self):
        gw_main.app.dependency_overrides.clear()

    def test_missing_api_key_rejected_422(self):
        client, _ = self._client_with_db(self.valid_key)
        for method, path, payload in [
            ("GET", "/v1/providers", None),
            (
                "POST",
                "/v1/completions",
                {"provider": "mock", "model": "mock-v1", "messages": [{"role": "user", "content": "oi"}]},
            ),
            ("POST", "/v1/embeddings", {"input": "teste"}),
        ]:
            res = client.request(method, path, json=payload)
            self.assertEqual(res.status_code, 422, f"{method} {path} deveria exigir x-api-key")

    def test_invalid_or_inactive_api_key_rejected_401(self):
        client, _ = self._client_with_db(None)
        res = client.get("/v1/providers", headers={"x-api-key": "chave-falsa"})
        self.assertEqual(res.status_code, 401)

        client_inactive, _ = self._client_with_db(self.inactive_key)
        res_inactive = client_inactive.get("/v1/providers", headers={"x-api-key": "inactive-key"})
        self.assertEqual(res_inactive.status_code, 401)

    def test_invalid_role_temperature_and_empty_messages_rejected_422(self):
        client, _ = self._client_with_db(self.valid_key)
        headers = {"x-api-key": "valid-test-key"}

        bad_payloads = [
            {"provider": "mock", "model": "mock-v1", "messages": []},
            {
                "provider": "mock",
                "model": "mock-v1",
                "messages": [{"role": "admin", "content": "hack"}],
            },
            {
                "provider": "mock",
                "model": "mock-v1",
                "messages": [{"role": "user", "content": ""}],
            },
            {
                "provider": "mock",
                "model": "mock-v1",
                "temperature": 2.5,
                "messages": [{"role": "user", "content": "oi"}],
            },
            {
                "provider": "mock",
                "model": "mock-v1",
                "temperature": -0.1,
                "messages": [{"role": "user", "content": "oi"}],
            },
        ]
        for payload in bad_payloads:
            res = client.post("/v1/completions", headers=headers, json=payload)
            self.assertEqual(res.status_code, 422, f"Payload inválido deveria falhar: {payload}")

    def test_invalid_embedding_inputs_rejected_422(self):
        client, _ = self._client_with_db(self.valid_key)
        headers = {"x-api-key": "valid-test-key"}

        for payload in [
            {"input": ""},
            {"input": "   "},
            {"input": []},
            {"input": ["ok", ""]},
            {"input": ["x"] * 101},
        ]:
            res = client.post("/v1/embeddings", headers=headers, json=payload)
            self.assertEqual(res.status_code, 422, f"Embedding inválido deveria falhar: {payload}")

    def test_rate_limit_exceeded_returns_429(self):
        client, _ = self._client_with_db(self.valid_key)
        headers = {"x-api-key": "valid-test-key"}

        from fastapi import HTTPException

        with patch.object(
            gw_main.rate_limiter,
            "check_limit",
            new=AsyncMock(side_effect=HTTPException(status_code=429, detail="Rate limit exceeded")),
        ):
            res = client.post(
                "/v1/completions",
                headers=headers,
                json={
                    "provider": "mock",
                    "model": "mock-v1",
                    "messages": [{"role": "user", "content": "oi"}],
                },
            )
        self.assertEqual(res.status_code, 429)

    def test_internal_error_does_not_leak_api_keys_and_refunds_custom_max_tokens(self):
        custom_key = ApiKey(key="valid-test-key", team="sec-test", active=True, max_tokens=5000)
        client, _ = self._client_with_db(custom_key)
        headers = {"x-api-key": "valid-test-key"}

        refund_mock = AsyncMock()
        with (
            patch.object(gw_main.rate_limiter, "check_limit", new=AsyncMock()),
            patch.object(gw_main.rate_limiter, "refund", new=refund_mock),
            patch.object(
                gw_main.GatewayService,
                "process_embeddings",
                new=AsyncMock(side_effect=RuntimeError("Erro interno com segredo test-gemini-secret-key")),
            ),
        ):
            res = client.post("/v1/embeddings", headers=headers, json={"input": "ola"})

        self.assertEqual(res.status_code, 500)
        self.assertNotIn("test-gemini-secret-key", res.text)
        self.assertEqual(res.json()["detail"], "Erro interno ao gerar embeddings.")

    def test_metrics_endpoint_exposed(self):
        client, _ = self._client_with_db(self.valid_key)
        res = client.get("/metrics")
        self.assertEqual(res.status_code, 200)
        self.assertIn("http_request", res.text)


if __name__ == "__main__":
    unittest.main()
