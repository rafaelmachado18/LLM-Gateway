"""Executa todas as suítes de testes negativos e de segurança em processos isolados."""

import os
import subprocess
import sys

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
TEST_FILES = [
    "test_llm_gateway_security.py",
    "test_semantic_rag_security.py",
    "test_support_agent_security.py",
]


def main() -> int:
    failed = False
    for test_file in TEST_FILES:
        path = os.path.join(TESTS_DIR, test_file)
        print(f"\n=== Executando {test_file} ===")
        result = subprocess.run([sys.executable, path, "-v"], check=False)
        if result.returncode != 0:
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
