"""검색 미리 준비(ro pro, docs/PERF-DESIGN.md P7): 펫이 떠 있는 동안 바뀐 파일만 본문 색인에 미리 읽어 둔다.

- 기본은 꺼짐. 설정의 '검색 미리 준비' 스위치(config `find_prewarm`)로 켠다. 끄면 다음 차례부터 바로 멈춘다.
- 전원 어댑터에 연결돼 있고, 사용자가 입력 중이 아니고, 찾기가 돌고 있지 않을 때만 일한다.
- 한 차례에 WORK_SECONDS만, CHUNK개씩 끊어서 읽는다. 찾기가 시작되면 다음 조각에서 물러난다.
- 읽는 범위·검사는 `ro find`와 같다(findeval.walk + Index.ensure). 원본은 읽기만 하고 Mac 밖으로 보내는 것은 없다.
"""
import subprocess
import time

from . import config, findeval, log

KEY = "find_prewarm"
EVERY = 10 * 60          # 차례 사이 간격(초)
WORK_SECONDS = 60        # 한 차례에 쓰는 시간 상한
CHUNK = 25               # 한 번에 읽는 파일 수
CHUNK_BUDGET = 5         # 조각 하나의 추출 예산(초)


def enabled(home=config.HOME):
    return config.load(home).get(KEY) is True


def set_enabled(home, on):
    if not isinstance(on, bool):
        raise ValueError("on은 true/false여야 합니다.")
    config.update(home, **{KEY: on})
    return on


def on_ac_power(runner=subprocess.run):
    """전원 어댑터에 연결돼 있는가. 알 수 없으면 아니라고 본다(배터리를 쓰지 않는 쪽)."""
    try:
        out = runner(["pmset", "-g", "ps"], capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return False
    return bool(out) and "'AC Power'" in out.splitlines()[0]


def _changed(index, walked):
    """색인에 없거나 크기·수정 시각이 달라진 파일만. 못 읽은 그림의 재시도 여부는 ensure가 정한다."""
    known = {row[0]: (row[1], row[2]) for row in index.db.execute("SELECT path,size,mtime_ns FROM files")}
    return [p for p, st in walked if known.get(str(p)) != (st.st_size, st.st_mtime_ns)]


def refresh(home=config.HOME, *, may_run=lambda: True, clock=time.monotonic, work_seconds=WORK_SECONDS):
    """한 차례 미리 읽기. 반환: {"indexed": 읽어 저장한 수, "left": 이번에 못 다 읽고 남긴 수}."""
    from . import find
    from .findindex import Index
    token = find._FOLDERS.set({})   # 찾기와 같은 폴더 링크 기억(한 차례 안에서만)
    try:
        roots = findeval.default_roots(home)
        walked = list(findeval.walk(roots))
        allowed = {p for p, _ in walked}
        with Index(home, roots) as index:
            todo = _changed(index, walked)
        done, start = 0, clock()
        while todo and clock() - start < work_seconds and may_run():
            chunk, todo = todo[:CHUNK], todo[CHUNK:]
            with Index(home, roots) as index:
                counts = index.ensure(chunk, budget_s=CHUNK_BUDGET, allowed=allowed)
            done += counts["indexed"]
        return {"indexed": done, "left": len(todo)}
    finally:
        find._FOLDERS.reset(token)


def tick(runtime, power=on_ac_power, now=None):
    """지금 한 차례 돌 때인가 보고, 그렇다면 돈다. 돌지 않았으면 None."""
    home = runtime.home
    now = time.time() if now is None else now
    tact = getattr(runtime, "tact", None)

    def may_run():
        return (enabled(home) and not runtime.finder.busy()
                and not (tact is not None and tact._busy(time.time()) == "입력 중"))

    if runtime.edition != "pro" or not may_run() or not power():
        return None
    res = refresh(home, may_run=may_run)
    if res["indexed"]:
        log.append("find_prewarm", f"검색 미리 준비: {res['indexed']}개 읽음", res, log_dir=runtime.log_dir)
    return res


def run_forever(runtime, stop, every=EVERY):
    while not stop.wait(every):
        try:
            tick(runtime)
        except Exception:   # 미리 준비가 실패해도 펫은 멈추지 않는다. 찾기는 그때 직접 읽는다
            continue
