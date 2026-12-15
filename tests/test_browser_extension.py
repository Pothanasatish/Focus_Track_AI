"""
Pytest wrapper that executes the Node.js Browser Extension test suite
(`tests/test_extension.js`) with mocked Chrome APIs.
"""

from __future__ import annotations

import subprocess
from pathlib import Path


def test_browser_extension_sync_and_retry_queue() -> None:
    script = Path(__file__).resolve().parent / "test_extension.js"
    proc = subprocess.run(
        ["node", str(script)],
        capture_output=True,
        text=True,
        timeout=15,
        check=False,
    )
    assert proc.returncode == 0, f"Extension tests failed:\n{proc.stdout}\n{proc.stderr}"
    assert "PASSED" in proc.stdout
