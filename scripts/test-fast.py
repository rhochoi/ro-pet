#!/usr/bin/env python3
"""시험 파일을 CPU 수만큼 나눠 동시에 돌린다(docs/PERF-DESIGN.md P8). 표준 라이브러리만 쓴다.

    python3 scripts/test-fast.py            # tests/test_*.py 전부
    python3 scripts/test-fast.py -j 4 tests/test_find.py tests/test_ocr.py

파일마다 따로 `python -m pytest -q`를 띄우므로 파일끼리는 프로세스·환경 변수·tmp_path가 갈린다.
한 파일 안의 순서는 직렬 실행과 같다. 끝에 직렬 실행과 같은 모양의 합계 한 줄을 찍고,
하나라도 실패하면 그 파일의 출력 끝부분을 보여 주고 종료 코드 1로 끝난다.
"""
import argparse
import os
import re
import subprocess
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
COUNT = re.compile(r"(\d+) (passed|failed|skipped|errors?|xfailed|xpassed|subtests passed|subtests failed|subtests skipped)")
ORDER = ("failed", "passed", "skipped", "errors", "xfailed", "xpassed", "subtests failed", "subtests passed", "subtests skipped")


def run(path):
    start = time.monotonic()
    proc = subprocess.run([sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", str(path)],
                          cwd=REPO, capture_output=True, text=True)
    lines = proc.stdout.strip().splitlines()
    summary = lines[-1] if lines else ""
    counts = {}
    for n, key in COUNT.findall(summary):
        key = "errors" if key == "error" else key
        counts[key] = counts.get(key, 0) + int(n)
    # 5: 모은 시험 없음(정상). 그 밖의 0 아닌 코드는 실패다.
    ok = proc.returncode in (0, 5)
    return path, ok, counts, time.monotonic() - start, proc.stdout + proc.stderr


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("-j", "--jobs", type=int, default=os.cpu_count() or 2)
    ap.add_argument("paths", nargs="*", type=Path)
    args = ap.parse_args(argv)
    if args.jobs < 1:
        ap.error("-j는 1 이상이어야 합니다.")
    paths = args.paths or sorted((REPO / "tests").glob("test_*.py"))
    start = time.monotonic()
    results = []
    with ThreadPoolExecutor(max_workers=args.jobs) as pool:
        # 오래 걸리는 파일을 먼저 넣으면 끝이 덜 늘어진다: 크기를 대신 쓴다
        futures = [pool.submit(run, p) for p in sorted(paths, key=lambda p: -p.stat().st_size)]
        for future in as_completed(futures):
            results.append(future.result())
    total, failed = {}, []
    for path, ok, counts, _, output in results:
        for key, n in counts.items():
            total[key] = total.get(key, 0) + n
        if not ok:
            failed.append((path, output))
    for path, output in failed:
        shown = Path(path).resolve()
        print(f"\n=== 실패: {shown.relative_to(REPO) if shown.is_relative_to(REPO) else shown}")
        print("\n".join(output.strip().splitlines()[-40:]))
    slowest = sorted(results, key=lambda r: -r[3])[:3]
    print("가장 오래 걸린 파일: " + ", ".join(f"{Path(r[0]).name} {r[3]:.1f}초" for r in slowest))
    parts = [f"{total[k]} {k}" for k in ORDER if total.get(k)]
    print(f"{', '.join(parts) or '시험 없음'} in {time.monotonic() - start:.2f}s (파일 {len(results)}개, 동시 {args.jobs}개)")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
