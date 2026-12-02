"""CLI 시작 속도(docs/PERF-DESIGN.md P6): 하위 명령에 필요한 모듈만 그때 불러온다."""
import json
import subprocess
import sys
from pathlib import Path
from unittest import mock

from ro import cli, find

REPO = Path(__file__).resolve().parents[1]
HEAVY = ["ro.harden", "ro.pet", "ro.find", "ro.organize", "ro.storage", "unittest.mock", "importlib.metadata"]


def _loaded_after(args, tmp_path):
    code = ("import json, sys\nfrom ro import cli\ntry:\n    cli.main(%r)\nexcept SystemExit:\n    pass\n"
            "print(json.dumps(sorted(m for m in %r if m in sys.modules)))" % (args, HEAVY))
    out = subprocess.run([sys.executable, "-c", code], cwd=REPO, capture_output=True, text=True, timeout=60,
                         env={"HOME": str(tmp_path), "PATH": "/usr/bin:/bin"})
    return json.loads(out.stdout.strip().splitlines()[-1])


def test_version_and_help_do_not_load_heavy_modules(tmp_path):
    assert _loaded_after(["--help"], tmp_path) == []
    assert _loaded_after(["--version"], tmp_path) == ["importlib.metadata"]   # 버전을 읽을 때만


def test_subcommand_loads_what_it_needs(tmp_path):
    assert "ro.harden" in _loaded_after(["eval"], tmp_path)


def test_lazy_module_sees_patches():
    # 시험이 실제 모듈을 바꿔 끼우면 cli 쪽에서도 바로 보인다
    with mock.patch.object(find, "_safe_path", return_value=None):
        assert cli.find._safe_path("/x") is None
    assert cli.find._safe_path is find._safe_path
