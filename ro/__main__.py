"""Run ro desktop pet: `python3 -m ro` (macOS desktop overlay) or `python3 -m ro --browser`."""
import argparse
import sys

from . import pet


def main(argv=None):
    raw = list(sys.argv[1:] if argv is None else argv)
    if raw and raw[0] == "pet":
        raw = raw[1:]
    ap = argparse.ArgumentParser(prog="ro-pet", description=__doc__)
    ap.add_argument("--browser", action="store_true", help="open in a browser tab instead of a desktop overlay")
    ap.add_argument("--no-wander", action="store_true", help="do not let the pet stroll along the screen bottom")
    ap.add_argument("--no-kill", action="store_true", help="do not stop an existing ro-pet-host process")
    ap.add_argument("--port", type=int, default=0, help="local port (default: any free port)")
    ap.add_argument("--build-only", action="store_true", help="compile the macOS host and exit")
    args = ap.parse_args(raw)

    res = pet.launch(
        port=args.port,
        mode="browser" if args.browser else "overlay",
        wander=not args.no_wander,
        build_only=args.build_only,
        no_kill=args.no_kill,
    )
    if args.build_only:
        print(res or "swiftc not found")
        return 0 if res else 1
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("중단했습니다.", file=sys.stderr)
        raise SystemExit(130)
