"""scripts/test-fast.py(docs/PERF-DESIGN.md P8): 병렬 실행기가 합계와 실패를 직렬 실행처럼 알려 주는지 본다."""
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SCRIPT = REPO / "scripts" / "test-fast.py"


def _run(*args):
    return subprocess.run([sys.executable, str(SCRIPT), *map(str, args)], cwd=REPO, capture_output=True, text=True, timeout=120)


def test_sums_counts_across_files(tmp_path):
    (tmp_path / "test_a.py").write_text("import pytest\ndef test_1(): pass\ndef test_2(): pass\n"
                                        "@pytest.mark.skip\ndef test_3(): pass\n")
    (tmp_path / "test_b.py").write_text("def test_1(): pass\n")
    out = _run("-j", "2", tmp_path / "test_a.py", tmp_path / "test_b.py")
    assert out.returncode == 0, out.stdout + out.stderr
    assert out.stdout.strip().splitlines()[-1].startswith("3 passed, 1 skipped in ")


def test_failure_is_shown_and_exit_code_is_one(tmp_path):
    (tmp_path / "test_bad.py").write_text("def test_no():\n    assert 1 == 2\n")
    (tmp_path / "test_ok.py").write_text("def test_yes(): pass\n")
    out = _run(tmp_path / "test_bad.py", tmp_path / "test_ok.py")
    assert out.returncode == 1
    assert f"=== 실패: {(tmp_path / 'test_bad.py').resolve()}" in out.stdout
    assert out.stdout.strip().splitlines()[-1].startswith("1 failed, 1 passed in ")


def test_rejects_zero_jobs():
    assert _run("-j", "0").returncode == 2
