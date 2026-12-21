#!/usr/bin/env python3
"""시험 파일을 CPU 수만큼 나눠 동시에 돌린다. 표준 라이브러리만 쓴다.

    python3 scripts/test-fast.py            # tests/test_*.py 전부
    python3 scripts/test-fast.py -j 4 tests/test_pet.py tests/test_site.py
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
