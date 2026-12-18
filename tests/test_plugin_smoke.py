"""Ejecuta tests/plugin_smoke.mjs con Node si está disponible (Node 22.18+)."""

import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SCRIPT = ROOT / "tests" / "plugin_smoke.mjs"


def _node_supports_ts() -> bool:
    node = shutil.which("node")
    if not node:
        return False
    try:
        result = subprocess.run(
            [node, "-p", "process.features.typescript ?? 'no'"],
            capture_output=True, text=True, timeout=10,
        )
        return result.returncode == 0 and result.stdout.strip() == "strip"
    except Exception:
        return False


@unittest.skipUnless(_node_supports_ts(), "requiere Node 22.18+ con type stripping")
class PluginSmokeTests(unittest.TestCase):
    def test_smoke(self):
        result = subprocess.run(
            ["node", str(SCRIPT)],
            capture_output=True, cwd=str(ROOT), timeout=120,
        )
        stdout = result.stdout.decode("utf-8", "replace")
        stderr = result.stderr.decode("utf-8", "replace")
        self.assertEqual(result.returncode, 0, f"STDOUT:\n{stdout}\nSTDERR:\n{stderr}")
        self.assertIn("SMOKE OK", stdout)


if __name__ == "__main__":
    unittest.main()
