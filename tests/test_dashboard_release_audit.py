import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_release_audit_passes_current_static_app():
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_dashboard_release.py")],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    result = json.loads(completed.stdout)
    assert result["status"] == "PASS"
    assert all(result["checks"].values())


def test_dashboard_release_audit_does_not_claim_live_data_coverage():
    completed = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "audit_dashboard_release.py")],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )
    result = json.loads(completed.stdout)
    assert "technical_rows" in result
    assert "fundamental_rows" in result
    # The audit validates shell and schema only; empty rows are a valid offline state.
