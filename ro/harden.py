"""Harden 단계: 권한 감사(audit)와 핵심 안전 불변식 검증(eval).

audit: ~/.ro 데이터의 권한·비밀 유출·손상 줄 점검 (읽기 전용, fix=True 시 권한만 조정)
eval:  핵심 안전 불변식을 임시 디렉터리에서 재검증
"""
import ast
import io
import json
import os
import re
import stat
import tempfile
import time
from pathlib import Path

from . import log, pet

HOME = "~/.ro"


def _walk(home):
    for dirpath, dirnames, filenames in os.walk(home):
        yield Path(dirpath), True
        for d in dirnames:
            p = Path(dirpath) / d
            if p.is_symlink():
                yield p, False
        for f in filenames:
            yield Path(dirpath) / f, False


_SCANNED = {}  # 경로 → 이미 감사한 앞부분(같은 inode에 덧붙기만 한 .jsonl은 새 꼬리만 읽는다)


def _scan_text(path, st):
    """반환: (비밀 패턴 여부, 손상 줄 번호 목록). .jsonl은 덧붙은 부분만 증분으로 본다."""
    key, c = str(path), _SCANNED.get(str(path))
    if c and (c["ino"], c["size"], c["mtime"]) == (st.st_ino, st.st_size, st.st_mtime_ns):
        return c["secret"], c["bad"]
    start, secret, bad, n = 0, False, [], 0
    if c and path.suffix == ".jsonl" and c["ino"] == st.st_ino and st.st_size >= c["off"]:
        start, secret, bad, n = c["off"], c["done_secret"], list(c["done_bad"]), c["n"]
    with open(path, "rb") as f:
        f.seek(start)
        raw = f.read()
    complete = raw.rfind(b"\n") + 1 if path.suffix == ".jsonl" else len(raw)
    done_text = raw[:complete].decode("utf-8", errors="replace")
    tail_text = raw[complete:].decode("utf-8", errors="replace")
    done_secret = secret or bool(log.SECRET_VALUE.search(done_text) or log.PEM_BLOCK.search(done_text))
    done_bad = bad
    if path.suffix == ".jsonl":
        for line in done_text.splitlines():
            n += 1
            try:
                json.loads(line)
            except json.JSONDecodeError:
                done_bad.append(n)
    secret_all = done_secret or bool(log.SECRET_VALUE.search(tail_text) or log.PEM_BLOCK.search(tail_text))
    bad_all = list(done_bad)
    if path.suffix == ".jsonl" and tail_text:
        try:
            json.loads(tail_text)
        except json.JSONDecodeError:
            bad_all.append(n + 1)
    _SCANNED[key] = {"ino": st.st_ino, "size": st.st_size, "mtime": st.st_mtime_ns, "off": start + complete,
                     "n": n, "done_secret": done_secret, "done_bad": done_bad, "secret": secret_all, "bad": bad_all}
    return secret_all, bad_all


def audit(home=HOME, fix=False):
    """반환: (findings[list[str]], fixed[list[str]])."""
    home = Path(home).expanduser()
    findings, fixed = [], []
    if not home.exists():
        return findings, fixed
    for path, is_dir in _walk(home):
        try:
            st = path.lstat()
        except FileNotFoundError:
            continue
        if stat.S_ISLNK(st.st_mode):
            target = os.path.realpath(path)
            if not target.startswith(str(home.resolve()) + os.sep) and target != str(home.resolve()):
                findings.append(f"외부 심볼릭 링크: {path}")
            continue
        mode = stat.S_IMODE(st.st_mode)
        want = 0o700 if is_dir else 0o600
        if mode & 0o077:
            findings.append(f"권한 과다 {oct(mode)}: {path}")
            if fix:
                try:
                    os.chmod(path, want)
                    fixed.append(str(path))
                except OSError as ex:
                    findings.append(f"권한 수정 실패({ex.strerror or ex}): {path}")
        if not is_dir and path.suffix in (".json", ".jsonl"):
            try:
                secret, bad = _scan_text(path, st)
            except OSError:
                continue
            if secret:
                findings.append(f"비밀 패턴 발견(수동 확인 필요): {path}")
            if bad:
                findings.append(f"손상된 줄 {len(bad)}개(첫 줄 {bad[0]}): {path}")
    return findings, fixed


NETWORK_MODULES = {"socket", "ssl", "urllib.request", "http.client", "requests", "httpx", "aiohttp",
                   "ftplib", "smtplib", "telnetlib", "xmlrpc.client", "websocket", "websockets"}
NETWORK_COMMANDS = {"curl", "wget", "nc", "ncat", "ssh", "scp", "sftp", "rsync", "ftp", "telnet"}
SWIFT_NETWORK = re.compile(r"\b(URLSession|NWConnection|NWListener|CFStream|NSURLConnection)")
REMOTE_URL = re.compile(r"\b(?:https?|wss?|ftp)://(?!(?:127\.0\.0\.1|localhost)[:/])[\w.-]+")
# 외부 연락이 허용된 유일한 파일: 산 코스튬 받기(설치 토큰 하나 → 발급기) 및 동의한 설문 1건.
NETWORK_ALLOWED = {"licensenet.py"}


def network_offenders(root=Path(__file__).parent, allowed=NETWORK_ALLOWED):
    """ro 패키지(하위 폴더 포함)에서 기기 밖으로 보낼 수 있는 코드: 네트워크 모듈 import, 네트워크 명령 실행, 원격 주소 문자열.
    Swift 호스트는 네트워크 API 이름과 원격 주소를 본다.
    로컬 펫 서버(http.server, 127.0.0.1)와 주소 '해석'(urllib.parse)은 허용한다. 반환: ["파일:줄 이유"]."""
    found = []
    for path in sorted(Path(root).rglob("*.swift")):
        for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
            if SWIFT_NETWORK.search(line) or REMOTE_URL.search(line):
                found.append(f"{path.name}:{n} 네트워크")
    for path in sorted(Path(root).rglob("*.py")):
        if path.name in allowed and path.parent == Path(root):
            continue
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = []
            if isinstance(node, ast.Import):
                names = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                names = [node.module] + [f"{node.module}.{a.name}" for a in node.names]
            for name in names:
                if any(name == m or name.startswith(m + ".") for m in NETWORK_MODULES):
                    found.append(f"{path.name}:{node.lineno} import {name}")
            if (isinstance(node, (ast.List, ast.Tuple)) and node.elts and isinstance(node.elts[0], ast.Constant)
                    and node.elts[0].value in NETWORK_COMMANDS):
                found.append(f"{path.name}:{node.lineno} 실행 {node.elts[0].value}")
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and REMOTE_URL.search(node.value):
                found.append(f"{path.name}:{node.lineno} 원격 주소")
    return found


def license_net_scoped(path=Path(__file__).parent / "licensenet.py"):
    """허용된 한 곳이 약속대로인지: 네트워크 모듈은 urllib만, 원격 주소는 발급기 한 곳(비었으면 0곳),
    보내는 본문은 설치 토큰 하나, 연락은 _post 한 함수에서만, 명령 실행 없음. 반환: 어긋난 이유 목록."""
    bad = []
    tree = ast.parse(path.read_text(encoding="utf-8"))
    urls = [n.value for n in ast.walk(tree) if isinstance(n, ast.Constant) and isinstance(n.value, str) and REMOTE_URL.search(n.value)]
    if len(urls) > 1:
        bad.append(f"원격 주소 {len(urls)}개")
    for n in ast.walk(tree):
        names = [a.name for a in n.names] if isinstance(n, ast.Import) else ([n.module] if isinstance(n, ast.ImportFrom) and n.module else [])
        for name in names:
            if any(name == m or name.startswith(m + ".") for m in NETWORK_MODULES) and name != "urllib.request":
                bad.append(f"import {name}")
        if isinstance(n, (ast.List, ast.Tuple)) and n.elts and isinstance(n.elts[0], ast.Constant) and n.elts[0].value in NETWORK_COMMANDS:
            bad.append(f"실행 {n.elts[0].value}")
        if isinstance(n, ast.Dict) and any(isinstance(k, ast.Constant) and k.value == "install" for k in n.keys):
            if [k.value for k in n.keys if isinstance(k, ast.Constant)] != ["install"]:
                bad.append("설치 토큰 말고 다른 값을 보냄")
    opens = [n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and "urlopen" in ast.unparse(n)]
    if [f.name for f in opens] != ["_post"]:
        bad.append("연락하는 함수가 _post 하나가 아님")
    return bad


def _checks():
    def no_network():
        return not network_offenders()

    def license_net_only():
        return not license_net_scoped()

    def redaction():
        d = log.redact({"api_key": "k", "s": "sk-abcdefghijklmnopqrstuv"})
        return d["api_key"] == log.MASK and "sk-" not in d["s"]

    def private_files():
        with tempfile.TemporaryDirectory() as h:
            ro_dir = Path(h) / "ro"
            out_file = Path(h) / "outside.txt"
            out_file.write_text("x", encoding="utf-8")
            os.chmod(out_file, 0o644)
            log.append("t", "s", log_dir=ro_dir)
            findings, _ = audit(ro_dir)
            if findings:
                return False
            link = ro_dir / "ext.link"
            link.symlink_to(out_file)
            f2, fixed = audit(ro_dir, fix=True)
            return any("외부 심볼릭 링크" in x for x in f2) and not fixed and stat.S_IMODE(out_file.stat().st_mode) == 0o644

    def pet_safety_invariants():
        with tempfile.TemporaryDirectory() as h:
            rt = pet.PetRuntime(home=h, log_dir=h, map_path=str(Path(h) / "map.json"))
            rt.hint = {"trigger": "t", "text": "배포 token=" + "sk-" + "ABCDEFGHIJKLMNOPQRSTUVWXYZ", "verb": "v",
                       "data": None, "until": time.time() + 60}
            st = rt.snapshot()
            try:
                pet.start_server(rt, host="0.0.0.0")
                local_only = False
            except ValueError:
                local_only = True

            class Probe(pet.make_handler(rt)):
                def __init__(self, path, body):
                    self.path, self.codes = path, []
                    self.headers = {"Host": "127.0.0.1:1", "X-Ro-Token": rt.token, "Content-Length": str(len(body))}
                    self.rfile, self.server = io.BytesIO(body), type("S", (), {"server_address": ("127.0.0.1", 1)})()

                def _send_json(self, code, payload):
                    self.codes.append(code)

            body = json.dumps({"approve": True, "hold_ms": 5000}).encode()
            codes = []
            for path in ("/api/organize/purge_holding", "/api/organize/apply_confident", "/api/find", "/api/write_gate"):
                probe = Probe(path, body)
                probe._post()
                codes += probe.codes
            return local_only and set(codes) <= {403, 404} and "ABCDEFGH" not in json.dumps(st, ensure_ascii=False)

    def nudges_are_tactful():
        src = (Path(__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
        body = src.split("private func showNudge", 1)[1].split("private func closeNudge", 1)[0]
        panel = src.split("final class NudgePanel", 1)[1].split("\n}", 1)[0]
        static_ok = "makeKey" not in body and "activate(" not in body and "orderFrontRegardless" in body \
            and "canBecomeKey: Bool { false }" in panel and src.count("setCollecting(true)") == 1 \
            and 'case "sensor":' in src
        with tempfile.TemporaryDirectory() as h:
            kw = dict(home=str(Path(h) / "ro"), log_dir=str(Path(h) / "log"), map_path=str(Path(h) / "m.json"))
            rt = pet.PetRuntime(**kw)
            quiet = rt.nudge("disk_low", "남은 공간 9GB", "보기") == ("quiet", None) \
                and not rt.on_host_line('{"type": "front", "app": "Finder"}')
            try:
                rt.nudge("find_lost", "정리해 드릴까요?", "보기")
                refused = False
            except ValueError:
                refused = True
        return static_ok and quiet and refused

    return [
        ("기기 밖으로 보내는 코드 없음(네트워크 모듈·명령·원격 주소, 산 코스튬 받기 한 곳 제외)", no_network),
        ("산 코스튬 받기는 발급기 한 곳에 설치 토큰만 보냄", license_net_only),
        ("비밀 마스킹", redaction),
        ("데이터 파일 비공개 권한", private_files),
        ("Pet은 로컬 전용·비밀 마스킹·파일 이동·영구 비우기 경로 없음", pet_safety_invariants),
        ("먼저 다가가기: 동의 전 센서·토스트 없음·질문형 거부·토스트 포커스 비탈취", nudges_are_tactful),
    ]


PRINCIPLES = (
    ("원칙 1 · 로컬 우선 — 원본 데이터는 기기 밖으로 보내지 않는다",
     ("기기 밖으로", "산 코스튬", "Pet은 로컬")),
    ("원칙 2 · 비밀값 무저장 — 비밀번호·열쇠를 모으지도 남기지도 않는다",
     ("비밀 마스킹", "데이터 파일 비공개")),
    ("원칙 6 · 동의한 만큼만 동작하고 언제든 끌 수 있다", ("먼저 다가가기",)),
)


def by_principle(results):
    """[(원칙, [(이름, 통과)])]. 어느 원칙에도 안 묶인 검사는 '그 밖'으로 보인다(숨기지 않는다)."""
    groups = {title: [] for title, _ in PRINCIPLES}
    for name, ok in results:
        title = next((t for t, heads in PRINCIPLES if name.startswith(heads)), "그 밖")
        groups.setdefault(title, []).append((name, ok))
    return [(t, rows) for t, rows in groups.items() if rows]


def evaluate():
    """반환: [(이름, 통과 여부)]. 예외는 실패로 처리."""
    results = []
    for name, fn in _checks():
        try:
            ok = bool(fn())
        except Exception:
            ok = False
        results.append((name, ok))
    return results
