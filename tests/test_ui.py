"""Browser end-to-end and accessibility checks of the web app (headless Chromium through Playwright for Node)."""
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent


def _node_has(module: str) -> bool:
    if not shutil.which("node"):
        return False
    probe = subprocess.run(["node", "-e", f"require('{module}')"], capture_output=True, cwd=ROOT, check=False)
    return probe.returncode == 0


@pytest.mark.skipif(not _node_has("playwright"), reason="Node with Playwright is not installed")
def test_web_app_end_to_end():
    result = subprocess.run(["node", str(ROOT / "tests" / "ui" / "ui_check.js")], capture_output=True, text=True, timeout=300, check=False)
    assert result.returncode == 0, result.stdout + result.stderr


@pytest.mark.skipif(not (_node_has("playwright") and _node_has("axe-core")), reason="Run npm ci to install axe-core")
def test_web_app_meets_wcag_22_aa():
    result = subprocess.run(["node", str(ROOT / "tests" / "ui" / "a11y_check.js")], capture_output=True, text=True, timeout=300, check=False)
    assert result.returncode == 0, result.stdout + result.stderr
