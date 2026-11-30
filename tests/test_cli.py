"""The command line: exit codes, JSON output, strict mode and folder search."""

import json
import subprocess
import sys
from pathlib import Path

from x12validator.cli import main
from tests.helpers import REMIT_835, set_element, x12

ROOT = Path(__file__).resolve().parent.parent
SAMPLES = ROOT / "samples"


def test_valid_file_exits_0(capsys):
    assert main([str(SAMPLES / "valid" / "837p_office_visit.x12")]) == 0
    out = capsys.readouterr().out
    assert "PASS" in out and "837P" in out and "1 claim " in out


def test_invalid_file_exits_1_and_shows_the_issue(capsys):
    assert main([str(SAMPLES / "invalid" / "837_claim_total_mismatch.x12")]) == 1
    out = capsys.readouterr().out
    assert "FAIL" in out and "CLAIM_TOTAL_MISMATCH" in out and "CLM02" in out


def test_folder_is_searched(capsys):
    assert main([str(SAMPLES / "valid")]) == 0
    assert "4 of 4 files passed" in capsys.readouterr().out


def test_json_output(capsys):
    main(["--json", str(SAMPLES / "invalid" / "835_payment_total_mismatch.x12")])
    data = json.loads(capsys.readouterr().out)
    assert data[0]["valid"] is False
    assert data[0]["issues"][0]["code"] == "PAYMENT_TOTAL_MISMATCH"
    assert data[0]["issues"][0]["location"] == "BPR02"


def test_strict_mode_fails_on_warnings(tmp_path, capsys):
    path = tmp_path / "warning.835"
    path.write_text(x12(set_element(REMIT_835, "CLP", 5, "25")), encoding="utf-8")
    assert main([str(path)]) == 0
    assert main(["--strict", str(path)]) == 1


def test_no_files_exits_2(tmp_path, capsys):
    assert main([str(tmp_path)]) == 2


def test_unreadable_file_exits_2(tmp_path, capsys):
    assert main([str(tmp_path / "missing.x12")]) == 2


def test_python_dash_m():
    result = subprocess.run([sys.executable, "-m", "x12validator", str(SAMPLES / "valid")],
                            capture_output=True, text=True, cwd=ROOT)
    assert result.returncode == 0, result.stderr
    assert "files passed" in result.stdout
