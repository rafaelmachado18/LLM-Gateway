import os
import sys
import tempfile
import unittest
from unittest.mock import AsyncMock, patch

SERVICE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "semantic_rag"))
sys.path.insert(0, SERVICE_DIR)

from fastapi.testclient import TestClient  # noqa: E402
import httpx  # noqa: E402
import main as rag_main  # noqa: E402
from services.pdf_service import resolve_safe_upload_path  # noqa: E402
import services.ai_service as rag_ai  # noqa: E402


class TestSemanticRAGSecurity(unittest.TestCase):
    def setUp(self):
        self.client = TestClient(rag_main.app)

    def test_path_traversal_sanitized_inside_uploads(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            nome, target = resolve_safe_upload_path(tmpdir, "../../etc/passwd.pdf")
            self.assertEqual(nome, "passwd.pdf")
            self.assertTrue(target.startswith(os.path.realpath(tmpdir) + os.sep))

            nome_win, target_win = resolve_safe_upload_path(tmpdir, "..\\..\\windows\\system32\\cmd.pdf")
            self.assertEqual(nome_win, "cmd.pdf")
            self.assertTrue(target_win.startswith(os.path.realpath(tmpdir) + os.sep))

            for bad_name in ["", ".", "..", "evil\x00.pdf"]:
                with self.assertRaises(ValueError):
                    resolve_safe_upload_path(tmpdir, bad_name)

    def test_upload_rejects_non_pdf_and_fake_pdf_magic_bytes(self):
        # Extensão proibida
        res_txt = self.client.post(
            "/upload",
            files={"file": ("script.sh", b"#!/bin/sh\nrm -rf /", "text/plain")},
        )
        self.assertEqual(res_txt.status_code, 400)

        # Extensão .pdf mas conteúdo XSS/HTML falso (sem magic bytes %PDF)
        res_fake = self.client.post(
            "/upload",
            files={"file": ("fake.pdf", b"<script>alert(1)</script>", "application/pdf")},
        )
        self.assertEqual(res_fake.status_code, 400)
        self.assertIn("PDF válido", res_fake.json()["detail"])

        # Arquivo vazio
        res_empty = self.client.post(
            "/upload",
            files={"file": ("vazio.pdf", b"", "application/pdf")},
        )
        self.assertEqual(res_empty.status_code, 400)

    def test_upload_rejects_oversized_pdf(self):
        with patch("services.pdf_service.MAX_PDF_BYTES", 10):
            res = self.client.post(
                "/upload",
                files={"file": ("grande.pdf", b"%PDF-1.4 " + b"A" * 50, "application/pdf")},
            )
        self.assertEqual(res.status_code, 400)
        self.assertIn("limite", res.json()["detail"])

    def test_ask_rejects_empty_or_whitespace_or_oversized_question(self):
        res_empty = self.client.post("/ask", json={"pergunta": ""})
        self.assertEqual(res_empty.status_code, 422)

        res_ws = self.client.post("/ask", json={"pergunta": "   "})
        self.assertEqual(res_ws.status_code, 400)

        res_big = self.client.post("/ask", json={"pergunta": "a" * 10_001})
        self.assertEqual(res_big.status_code, 422)

    def test_ask_upstream_gateway_failure_returns_502_without_leaking_key(self):
        with patch(
            "main.gerar_embeddings",
            new=AsyncMock(side_effect=httpx.ConnectError("Connection refused with key dev-local")),
        ):
            res = self.client.post("/ask", json={"pergunta": "Qual o prazo de garantia?"})

        self.assertEqual(res.status_code, 502)
        self.assertNotIn("dev-local", res.text)
        self.assertEqual(res.json()["detail"], "Falha ao comunicar com o LLM Gateway.")

    def test_ai_service_routes_via_gateway_not_direct_sdk(self):
        self.assertFalse(hasattr(rag_ai, "genai"))

    def test_metrics_endpoint_exposed(self):
        res = self.client.get("/metrics")
        self.assertEqual(res.status_code, 200)
        self.assertIn("http_request", res.text)


if __name__ == "__main__":
    unittest.main()
