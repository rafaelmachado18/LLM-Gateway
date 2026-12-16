import os
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, MagicMock, patch

SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "support_agent"))
sys.path.insert(0, SERVICE_DIR)

os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")

from fastapi.testclient import TestClient  # noqa: E402
import httpx  # noqa: E402
from database.database import get_db  # noqa: E402
import main as agent_main  # noqa: E402
from services.pdf_service import resolve_safe_upload_path  # noqa: E402
import services.ai_service as agent_ai  # noqa: E402


class TestSupportAgentSecurity(unittest.TestCase):
    def setUp(self):
        self.fake_db = MagicMock()

        def override_get_db():
            yield self.fake_db

        agent_main.app.dependency_overrides[get_db] = override_get_db
        self.client = TestClient(agent_main.app)

    def tearDown(self):
        agent_main.app.dependency_overrides.clear()

    def test_chat_rejects_malicious_session_ids(self):
        malicious_ids = [
            "sessao;DROP_TABLE",
            "sessao com espaco",
            "a" * 65,
            "sessao$admin",
        ]
        for sid in malicious_ids:
            res = self.client.post(f"/chat/{sid}", json={"message": "olá"})
            self.assertEqual(res.status_code, 400, f"session_id malicioso deveria falhar: {sid}")

    def test_chat_rejects_empty_or_oversized_message(self):
        res_empty = self.client.post("/chat/sessao_1", json={"message": ""})
        self.assertEqual(res_empty.status_code, 422)

        res_ws = self.client.post("/chat/sessao_1", json={"message": "   "})
        self.assertEqual(res_ws.status_code, 400)

        res_big = self.client.post("/chat/sessao_1", json={"message": "x" * 10_001})
        self.assertEqual(res_big.status_code, 422)

    def test_upload_rejects_fake_pdf_and_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            nome, target = resolve_safe_upload_path(tmpdir, "../../../etc/shadow.pdf")
            self.assertEqual(nome, "shadow.pdf")
            self.assertTrue(target.startswith(os.path.realpath(tmpdir) + os.sep))

        res_fake = self.client.post(
            "/upload",
            files={"file": ("payload.pdf", b"MZ\x90\x00not_a_pdf", "application/pdf")},
        )
        self.assertEqual(res_fake.status_code, 400)
        self.assertIn("PDF válido", res_fake.json()["detail"])

    def test_retrieve_rejects_invalid_limits_and_scores(self):
        res_limit = self.client.post("/retrieve", json={"query": "teste", "limite": 999})
        self.assertEqual(res_limit.status_code, 422)

        res_score = self.client.post("/retrieve", json={"query": "teste", "score_threshold": 1.5})
        self.assertEqual(res_score.status_code, 422)

    def test_chat_gateway_failure_returns_502_without_leaking_key(self):
        with patch(
            "main.SupportAgent.processar_pergunta",
            new=AsyncMock(side_effect=httpx.ConnectError("Gateway offline key=support-agent")),
        ):
            res = self.client.post("/chat/sessao_valida", json={"message": "oi"})

        self.assertEqual(res.status_code, 502)
        self.assertNotIn("support-agent", res.text)

    def test_ai_service_routes_via_gateway_not_direct_sdk(self):
        self.assertFalse(hasattr(agent_ai, "genai"))

    def test_metrics_endpoint_exposed(self):
        res = self.client.get("/metrics")
        self.assertEqual(res.status_code, 200)
        self.assertIn("http_request", res.text)


if __name__ == "__main__":
    unittest.main()
