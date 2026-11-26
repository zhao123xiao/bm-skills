import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
TOOL = ROOT / "skill" / "bm-skills" / "tools" / "measurement_failure_ledger_selfcheck.py"


def test_selfcheck_does_not_report_pass_when_assertions_are_optimized_away():
    normal = subprocess.run([sys.executable, str(TOOL)], capture_output=True, text=True)
    optimized = subprocess.run([sys.executable, "-O", str(TOOL)], capture_output=True, text=True)

    assert normal.returncode == 0 and "PASS:" in normal.stdout
    assert optimized.returncode == 1
    assert "optimization mode disables assert-based checks" in optimized.stderr
    assert "PASS:" not in optimized.stdout
