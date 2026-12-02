"""검색 미리 준비(docs/PERF-DESIGN.md P7): 기본 꺼짐, pro 전용, 전원 연결·쉬는 동안에만, 바뀐 파일만."""
import json
import os
import subprocess
import urllib.error
import urllib.request
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

os.environ.setdefault("RO_LANG", "source")
from ro import config, find, findindex, findui, log, pet, prewarm  # noqa: E402

AC = "Now drawing from 'AC Power'\n -InternalBattery-0\t100%; charged; 0:00 remaining present: true\n"
BATTERY = "Now drawing from 'Battery Power'\n -InternalBattery-0\t81%; discharging; 3:29 remaining present: true\n"


@pytest.fixture
def area(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    root = tmp_path / "Documents"
    root.mkdir()
    home = tmp_path / "state"
    config.update(home, find_roots=[str(root)])
    for i in range(30):
        (root / f"note{i}.txt").write_text(f"합성 본문 {i}\n")
    return root, home


def _runtime(home, edition="pro", busy=False, typing=False):
    tact = SimpleNamespace(_busy=lambda now: "입력 중" if typing else None)
    return SimpleNamespace(home=home, edition=edition, finder=SimpleNamespace(busy=lambda: busy), tact=tact,
                           log_dir=Path(home) / "log")


def _indexed(home):
    with findindex.Index(home) as index:
        return index.db.execute("SELECT count(*) FROM files").fetchone()[0]


def test_off_by_default_and_only_bools(area):
    _, home = area
    assert prewarm.enabled(home) is False
    with pytest.raises(ValueError):
        prewarm.set_enabled(home, "yes")
    assert prewarm.set_enabled(home, True) is True and prewarm.enabled(home)


@pytest.mark.parametrize("out, expected", [(AC, True), (BATTERY, False), ("", False)])
def test_power_check(out, expected):
    assert prewarm.on_ac_power(lambda *a, **k: SimpleNamespace(stdout=out)) is expected


def test_power_check_fails_closed():
    def boom(*a, **k):
        raise subprocess.TimeoutExpired("pmset", 5)
    assert prewarm.on_ac_power(boom) is False


def test_refresh_reads_only_changed_files(area):
    root, home = area
    assert prewarm.refresh(home) == {"indexed": 30, "left": 0}
    assert prewarm.refresh(home) == {"indexed": 0, "left": 0}       # 그대로면 하나도 다시 읽지 않는다
    (root / "note3.txt").write_text("바뀐 본문\n")
    (root / "new.txt").write_text("새 파일\n")
    assert prewarm.refresh(home) == {"indexed": 2, "left": 0}
    assert find._FOLDERS.get() is None                               # 폴더 기억은 한 차례 안에서만


def test_refresh_backs_off_and_respects_time_limit(area):
    _, home = area
    assert prewarm.refresh(home, may_run=lambda: False) == {"indexed": 0, "left": 30}
    ticks = iter([0, 0, 100])          # 첫 조각 뒤 시간이 다 됨
    res = prewarm.refresh(home, clock=lambda: next(ticks), work_seconds=60)
    assert res == {"indexed": prewarm.CHUNK, "left": 30 - prewarm.CHUNK}


@pytest.mark.parametrize("why, runtime_kw, power, on", [
    ("mini", {"edition": "mini"}, True, True),
    ("꺼짐", {}, True, False),
    ("배터리", {}, False, True),
    ("찾는 중", {"busy": True}, True, True),
    ("입력 중", {"typing": True}, True, True),
])
def test_tick_does_nothing_unless_allowed(area, why, runtime_kw, power, on):
    _, home = area
    prewarm.set_enabled(home, on)
    assert prewarm.tick(_runtime(home, **runtime_kw), power=lambda: power) is None, why
    assert _indexed(home) == 0, why


def test_tick_reads_and_logs_counts_only(area):
    root, home = area
    prewarm.set_enabled(home, True)
    rt = _runtime(home)
    assert prewarm.tick(rt, power=lambda: True) == {"indexed": 30, "left": 0}
    events = [e for e in log.read_all(log_dir=rt.log_dir) if e["kind"] == "find_prewarm"]
    assert len(events) == 1 and events[0]["data"] == {"indexed": 30, "left": 0}
    assert str(root) not in json.dumps(events)                       # 경로·이름은 남기지 않는다
    assert prewarm.tick(rt, power=lambda: True) == {"indexed": 0, "left": 0}
    assert len([e for e in log.read_all(log_dir=rt.log_dir) if e["kind"] == "find_prewarm"]) == 1   # 할 일 없으면 기록도 없다


def test_turning_off_stops_mid_round(area):
    _, home = area
    prewarm.set_enabled(home, True)
    calls = []
    real = findindex.Index.ensure

    def ensure(self, paths, **kw):
        calls.append(len(paths))
        prewarm.set_enabled(home, False)                              # 첫 조각 도중 사용자가 끔
        return real(self, paths, **kw)

    with mock.patch.object(findindex.Index, "ensure", ensure):
        res = prewarm.tick(_runtime(home), power=lambda: True)
    assert calls == [prewarm.CHUNK] and res["left"] == 30 - prewarm.CHUNK


def test_find_session_reports_busy_while_searching(area):
    _, home = area
    session = findui.FindSession(home, spotlight=False)
    seen = []

    def fake_search(*a, **k):
        seen.append(session.busy())
        raise ValueError("멈춤")   # 찾기 도중 상태만 본다

    with mock.patch.object(find, "search", fake_search):
        session.search("합성")
    assert seen == [True] and session.busy() is False


def _post(rt, path, body):
    srv = pet.start_server(rt, "127.0.0.1", 0)
    try:
        req = urllib.request.Request(f"http://127.0.0.1:{srv.server_address[1]}{path}", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "X-Ro-Token": rt.token})
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, None
    finally:
        srv.shutdown()
        srv.server_close()


def test_pet_api_and_state(tmp_path, monkeypatch):
    monkeypatch.setenv("HOME", str(tmp_path))
    home = tmp_path / "state"
    rt = pet.PetRuntime(home=str(home), log_dir=str(tmp_path / "log"), map_path=str(tmp_path / "map.json"),
                        edition="pro", recover=False)
    assert rt.pro.snapshot()["prewarm"] is False
    assert _post(rt, "/api/find/prewarm", {"on": "yes"})[0] == 400
    assert _post(rt, "/api/find/prewarm", {"on": True}) == (200, {"ok": True, "on": True})
    assert rt.pro.snapshot()["prewarm"] is True
    mini = pet.PetRuntime(home=str(tmp_path / "mini"), log_dir=str(tmp_path / "log2"), map_path=str(tmp_path / "m.json"),
                          edition="mini")
    assert _post(mini, "/api/find/prewarm", {"on": True})[0] != 200           # mini에서는 열리지 않는다
    assert prewarm.enabled(tmp_path / "mini") is False


@pytest.mark.skip(reason="설정 스위치를 뺐다(2026-12-01 시안 A). 미리 준비를 동의로 켤지 결정되면 새 검사로 바꾼다")
def test_settings_switch_is_pro_only_and_translated():
    ui = Path(pet.__file__).parent / "pet_ui"
    html = (ui / "pet.html").read_text(encoding="utf-8")
    tools = html[html.index('id="proToolsDetails"'):html.index('id="previewDetails"')]
    assert 'id="prewarmToggle"' in tools and "checked" not in tools.split('id="prewarmToggle"')[1].split(">")[0]
    i18n = (ui / "i18n.js").read_text(encoding="utf-8")
    assert '"Prepare search ahead": "검색 미리 준비"' in i18n
