"""펫 파일 찾기 창구. 검색 결과를 화면용으로 바꾸고, 고른 파일은 서버가 쥔 불투명 토큰(fid)으로만 연다.

화면(웹뷰)에는 절대 경로를 넘기지 않고 fid(옛 화면은 번호)만 오간다. 번호는 마지막 검색 기준이라
검색이 이어지면 다른 파일을 가리킬 수 있어, 파일마다 세션 안에서 바뀌지 않는 fid를 준다(최근 FID_MAX개). 열기·복사·기록은 허용 폴더·비밀·링크·dataless를 다시 검사한다.
"""
from collections import OrderedDict
from datetime import datetime, timedelta
import os
import re
import secrets
import sqlite3
import subprocess
import threading
import time
from pathlib import Path

from . import config, find, findeval, findsignals, log, moment

COVIEW_WINDOW_SEC = 600
TEMP_SUFFIXES = (".crdownload", ".part", ".download", ".tmp")

LABELS = dict(zip(findeval.DEFAULT_ROOTS, ("Downloads", "Documents", "Desktop", "iCloud Drive")))
MAX_QUESTION = 300
DOWNLOAD_NEEDED = "내려받기 필요"
SESSION_TTL = 30 * 60
FID_MAX = 500   # 세션이 기억하는 파일 토큰 수(오래 안 쓴 것부터 버린다)

DOC_EXTS = {".pdf", ".docx", ".doc", ".hwp", ".hwpx", ".rtf", ".txt", ".md", ".pages", ".pptx", ".ppt", ".key", ".odt"}
SHEET_EXTS = {".xlsx", ".xls", ".csv", ".tsv", ".numbers"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".heic", ".gif", ".webp", ".tiff", ".bmp"}

_COUNTS = re.compile(r"^후보 (\d+)개 중 (\d+)개 본문 확인")
_HOW = ("지원 범위:", "이름에 없어 본문까지", "이름에 일부 낱말만", "OCR 불가")


def short_notes(notes):
    """터미널 기본 출력: 설명문은 빼되, 못 본 파일이 있다는 사실은 한 줄로 남긴다(없는 척하지 않는다)."""
    out = []
    for n in notes:
        m = _COUNTS.match(n)
        if m:
            left = int(m[1]) - int(m[2])
            if left:
                out.append(f"본문을 못 본 파일 {left}개(이름·형식 때문이거나 시간이 모자람) — 자세히: --verbose")
        elif not n.startswith(_HOW):
            out.append(n)
    return out


def _allowed(home, roots=None):
    allowed = []
    for root in findeval.default_roots(home) if roots is None else roots:
        raw = str(root).strip()
        if not raw:
            continue
        norm = Path(os.path.normpath(os.path.abspath(os.path.expanduser(raw))))
        safe = find._safe_path(norm)
        if safe is not None and safe.is_dir() and safe not in allowed:
            allowed.append(safe)
    return allowed


def _dataless(path):
    try:
        return bool(getattr(Path(path).stat(), "st_flags", 0) & 0x40000000)
    except OSError:
        return False


def _facet(path, reasons=()):
    ext = Path(path).suffix.lower()
    joined = " ".join(str(r) for r in (reasons or ()))
    if "OCR" in joined or ext in IMAGE_EXTS:
        return "ocr"
    if ext in SHEET_EXTS:
        return "sheet"
    if ext in DOC_EXTS:
        return "doc"
    return "other"


def _time_meta(path, now_ts):
    try:
        mtime = Path(path).stat().st_mtime
    except OSError:
        return "", False
    dt = datetime.fromtimestamp(mtime)
    today = datetime.fromtimestamp(now_ts).date()
    d = dt.date()
    if d == today:
        return f"오늘 {dt.strftime('%H:%M')}", True
    if d == today - timedelta(days=1):
        return "어제", True
    return d.isoformat(), False


def where(path, roots):
    """'iCloud Drive › Archive › 참고 자료'처럼 허용 폴더 기준 위치. 파일 이름은 뺀다."""
    path = Path(path)
    owner = max((r for r in roots if path.is_relative_to(r)), key=lambda r: len(r.parts), default=None)
    if owner is None:
        return ""
    known = {Path(raw).expanduser().absolute(): label for raw, label in LABELS.items()}
    parts = [known.get(owner, findeval.nfc(owner.name))]
    parts += [findeval.nfc(part) for part in path.relative_to(owner).parent.parts]
    return " › ".join(parts)


class FindSession:
    def __init__(self, home=config.HOME, spotlight=True, opener=None, clock=time.time):
        self.home = home
        self.spotlight = spotlight
        self.opener = opener or (lambda args: subprocess.run(args, capture_output=True, timeout=10).returncode == 0)
        self.clock = clock
        self.lock = threading.Lock()
        self._searching = 0   # 지금 도는 찾기 수: 검색 미리 준비(prewarm)가 물러날 때 본다
        self.last = None  # {"paths": [Path], "roots": [Path], "ts": float}
        self.recent = None  # {"paths": [Path], "roots": [Path], "ts": float}
        self._fids = OrderedDict()   # fid → {"path": Path, "roots": [Path], "ts": float} (LRU, 경로는 서버에만)
        self._fid_by_path = {}

    def _fid_for(self, path, roots):
        """파일 하나의 세션 토큰. 같은 파일은 같은 fid를 다시 쓰고, FID_MAX를 넘으면 가장 오래 안 쓴 것을 버린다."""
        path = Path(path)
        with self.lock:
            fid = self._fid_by_path.get(path)
            if fid is None:
                fid = secrets.token_urlsafe(9)
                self._fid_by_path[path] = fid
            self._fids[fid] = {"path": path, "roots": list(roots), "ts": self.clock()}
            self._fids.move_to_end(fid)
            while len(self._fids) > FID_MAX:
                old, entry = self._fids.popitem(last=False)
                self._fid_by_path.pop(entry["path"], None)
            return fid

    def busy(self):
        with self.lock:
            return self._searching > 0

    def _item(self, rank, row, roots, now_ts, sibling_ranks=None):
        path = Path(row["path"])
        flags = list(row.get("flags", []))
        reasons = list(row.get("reasons", []))
        when, is_recent = _time_meta(path, now_ts)
        item = {"rank": rank, "fid": self._fid_for(path, roots), "name": findeval.nfc(path.name), "where": where(path, roots),
                "ext": findeval.nfc(path.suffix.lstrip(".")).upper()[:5] or "FILE",
                "facet": _facet(path, reasons), "modified": when, "is_recent": is_recent,
                "reasons": reasons, "flags": flags,
                "dataless": DOWNLOAD_NEEDED in flags or _dataless(path)}
        if row.get("snippet"):
            item["snippet"] = log.redact(str(row["snippet"]))
        siblings = []
        for idx, s in enumerate(row.get("siblings", [])):
            spath = Path(s["path"])
            entry = {"fid": self._fid_for(spath, roots), "name": findeval.nfc(spath.name),
                     "modified": s.get("modified", ""), "where": where(spath, roots)}
            if sibling_ranks and idx < len(sibling_ranks):
                entry["rank"] = sibling_ranks[idx]
            siblings.append(entry)
        if siblings:
            item["siblings"] = siblings
        return item

    def search(self, question, body=None, wide=False):
        if not isinstance(question, str) or not question.strip():
            return {"ok": False, "error": "찾을 파일을 말해 주세요."}
        question = question.strip()
        if len(question) > MAX_QUESTION:
            return {"ok": False, "error": f"질문이 너무 길어요({MAX_QUESTION}자 이하)."}
        if body is not None and not isinstance(body, bool):
            return {"ok": False, "error": "body는 true/false여야 합니다."}
        started = time.perf_counter()
        limit = 20 if wide else 8
        with self.lock:
            self._searching += 1
        try:
            result = find.search(question, limit=limit, spotlight=self.spotlight, body=body, home=self.home)
        except ValueError as exc:
            return {"ok": False, "error": str(exc)}
        except (OSError, sqlite3.Error):
            return {"ok": False, "error": "검색 범위 또는 본문 색인을 확인하지 못했어요."}
        finally:
            with self.lock:
                self._searching -= 1
        elapsed = (time.perf_counter() - started) * 1000
        now_ts = self.clock()
        roots = _allowed(self.home)
        shown = list(result["results"])
        relaxed = []
        for group in result["relaxed"]:
            relaxed.append({"message": group["message"], "rows": list(group["results"]), "start": len(shown) + 1})
            shown.extend(group["results"])
        try:
            recording = findsignals.enabled(self.home)
        except (OSError, ValueError):
            recording = False
        event_id = None
        if recording:
            try:
                event_id = findsignals.record_query(question, result, shown, elapsed, body, self.home)
            except (ValueError, OSError):
                event_id = None
        if wide and moment.active(self.home) and result["results"]:
            pool = []
            for p, st in findeval.walk(roots):
                if not p.name.lower().endswith(TEMP_SUFFIXES) and find._safe_path(p, roots) is not None:
                    pool.append((p, st.st_mtime))
                    if len(pool) >= 400:
                        break
            for row in result["results"][:5]:
                rpath = Path(row["path"])
                try:
                    rmtime = rpath.stat().st_mtime
                except OSError:
                    continue
                sibs = row.setdefault("siblings", [])
                seen_sib = {rpath} | {Path(s["path"]) for s in sibs}
                peers = sorted(
                    ((abs(mt - rmtime), p, mt) for p, mt in pool if p not in seen_sib and abs(mt - rmtime) <= COVIEW_WINDOW_SEC),
                    key=lambda x: (x[0], str(x[1])),
                )
                for _, peer_p, peer_mt in peers:
                    if len(sibs) >= 4:
                        break
                    sibs.append({
                        "path": peer_p,
                        "modified": datetime.fromtimestamp(peer_mt).date().isoformat(),
                        "reason": "이때 같이 본 파일",
                    })
                    seen_sib.add(peer_p)
        all_paths = [Path(row["path"]) for row in shown]
        sib_map = {}
        for idx, row in enumerate(result["results"]):
            sranks = []
            for s in row.get("siblings", []):
                all_paths.append(Path(s["path"]))
                sranks.append(len(all_paths))
            sib_map[idx] = sranks
        items = [self._item(i + 1, row, roots, now_ts, sib_map.get(i))
                 for i, row in enumerate(result["results"])]
        groups = [{"message": g["message"], "items": [self._item(g["start"] + i, row, roots, now_ts)
                                                       for i, row in enumerate(g["rows"])]} for g in relaxed]
        with self.lock:
            self.last = {"paths": all_paths, "roots": roots, "ts": now_ts}
        try:
            asked = config.load(self.home).get("find_signals_asked") is True or moment.state(self.home)["asked"]
        except OSError:
            asked = True
        return {"ok": True, "query": question, "n": len(items), "ms": round(elapsed), "items": items,
                "relaxed": groups, "notes": list(result["notes"]), "body": bool(result["parsed"]["body"]),
                "recording": recording and event_id is not None, "consent": not recording and not asked}

    def recent_files(self, limit=3):
        """0글자 단일 호흡 화면에 보여 줄 방금 보고 있던 파일(선택 기록 우선 + 하위 폴더 최근 수정, 절대 경로 미노출)."""
        roots = _allowed(self.home)
        now_ts = self.clock()
        cap = max(1, int(limit))
        chosen, seen = [], set()
        try:
            for p in findsignals.recent_picks(self.home, roots=roots, limit=cap):
                if not p.name.lower().endswith(TEMP_SUFFIXES) and p not in seen:
                    seen.add(p)
                    chosen.append(p)
        except (OSError, ValueError):
            pass
        cands = []
        for idx, (p, st) in enumerate(findeval.walk(roots)):
            if idx >= 600:
                break
            if p in seen or p.name.lower().endswith(TEMP_SUFFIXES):
                continue
            safe = find._safe_path(p, roots)
            if safe is not None and safe.is_file():
                cands.append((st.st_mtime, safe))
        cands.sort(key=lambda x: (-x[0], str(x[1])))
        for _, p in cands:
            if len(chosen) >= cap:
                break
            if p not in seen:
                seen.add(p)
                chosen.append(p)
        with self.lock:
            self.recent = {"paths": chosen, "roots": roots, "ts": now_ts}
        out = []
        for idx, p in enumerate(chosen, 1):
            when, is_rec = _time_meta(p, now_ts)
            out.append({
                "recent_rank": idx,
                "name": findeval.nfc(p.name),
                "where": where(p, roots),
                "ext": findeval.nfc(p.suffix.lstrip(".")).upper()[:5] or "FILE",
                "facet": _facet(p),
                "modified": when,
                "is_recent": is_rec,
                "dataless": _dataless(p),
            })
        return out

    def open_recent(self, recent_rank, reveal=False):
        with self.lock:
            rec = self.recent
        if not rec or not 0 <= self.clock() - rec["ts"] < SESSION_TTL:
            return {"ok": False, "error": "최근 목록이 오래되었어요. 창을 다시 열어 주세요."}
        if type(recent_rank) is not int or not 1 <= recent_rank <= len(rec["paths"]):
            return {"ok": False, "error": "화면에 표시된 번호가 아니에요."}
        safe = find._safe_path(rec["paths"][recent_rank - 1], rec["roots"])
        if safe is None or not safe.is_file():
            return {"ok": False, "error": "그 파일은 이제 없거나 열 수 없는 위치예요."}
        if not reveal and _dataless(safe):
            return {"ok": False, "error": "iCloud에서 아직 내려받지 않은 파일이에요. Finder에서 보기로 내려받아 주세요."}
        args = ["open", "-R", str(safe)] if reveal else ["open", str(safe)]
        try:
            opened = self.opener(args)
        except (OSError, subprocess.TimeoutExpired):
            opened = False
        return {"ok": True} if opened else {"ok": False, "error": "파일을 열지 못했어요."}

    def copy_bundle(self, ranks=(), notes=(), fids=()):
        """선택한 검색 결과(fid, 옛 화면은 번호)와 메모를 비밀값·신원번호 마스킹 후 클립보드용 텍스트로 묶는다(외부 앱 포커스 전환 없음)."""
        if not all(isinstance(x, (list, tuple)) for x in (ranks, notes, fids)):
            return {"ok": False, "error": "선택 목록 형식이 올바르지 않아요."}
        lines = []
        seen = set()
        for ref in [f for f in fids[:30] if isinstance(f, str)] + [r for r in ranks[:30] if type(r) is int]:
            safe, _ = self._target(ref)
            if safe is None or safe in seen:
                continue
            seen.add(safe)
            lines.append(f"- {findeval.display_path(safe)}")
        for raw_note in notes[:30]:
            if isinstance(raw_note, str) and raw_note.strip():
                lines.append(f"- [메모] {raw_note.strip()[:400]}")
        if not lines:
            return {"ok": False, "error": "복사할 항목을 먼저 골라 주세요."}
        text = log.redact_identity(log.redact("\n".join(lines)))
        return {"ok": True, "text": text, "count": len(lines)}

    def _target(self, ref):
        """ref가 문자열이면 fid, 정수면 마지막 검색의 번호(옛 화면 호환)."""
        if isinstance(ref, str):
            with self.lock:
                entry = self._fids.get(ref)
            if entry is None or not 0 <= self.clock() - entry["ts"] < SESSION_TTL:
                return None, "검색한 지 오래돼서 목록이 사라졌어요. 다시 찾아 주세요."
            path, roots = entry["path"], entry["roots"]
        else:
            with self.lock:
                last = self.last
            if not last or not 0 <= self.clock() - last["ts"] < SESSION_TTL:
                return None, "검색한 지 오래돼서 목록이 사라졌어요. 다시 찾아 주세요."
            if type(ref) is not int or not 1 <= ref <= len(last["paths"]):
                return None, "화면에 표시된 번호가 아니에요."
            path, roots = last["paths"][ref - 1], last["roots"]
        safe = find._safe_path(path, roots)
        if safe is None or not safe.is_file():
            return None, "그 파일은 이제 없거나 열 수 없는 위치예요."
        return safe, ""

    def open(self, ref, reveal=False):
        path, error = self._target(ref)
        if path is None:
            return {"ok": False, "error": error}
        if not reveal and _dataless(path):
            return {"ok": False, "error": "iCloud에서 아직 내려받지 않은 파일이에요. Finder에서 보기로 내려받아 주세요."}
        args = ["open", "-R", str(path)] if reveal else ["open", str(path)]
        try:
            opened = self.opener(args)
        except (OSError, subprocess.TimeoutExpired):
            opened = False
        if not opened:
            return {"ok": False, "error": "파일을 열지 못했어요."}
        if not reveal:  # 연 파일이 곧 고른 파일이다: 기록이 켜져 있으면 선택으로 남긴다
            rank = ref if type(ref) is int else self._rank_in_last(path)
            if rank is not None:
                self._record(rank)
        return {"ok": True}

    def _rank_in_last(self, safe):
        """fid로 연 파일이 마지막 검색 목록에 있으면 그 번호(기록은 마지막 검색 기준이다). 없으면 None."""
        with self.lock:
            last = self.last
        for i, p in enumerate((last or {}).get("paths", []), 1):
            if find._safe_path(p, last["roots"]) == safe:
                return i
        return None

    def _record(self, rank, answer=None):
        try:
            if findsignals.enabled(self.home):
                return findsignals.record_pick(rank, answer, self.home)
        except (ValueError, OSError):
            pass
        return None

    def pick(self, rank, answer=None):
        """rank=None이면 '못 찾았어요'. answer는 사용자가 알려 준 실제 파일 경로(허용 폴더 안만)."""
        try:
            if not findsignals.enabled(self.home):
                return {"ok": False, "error": "기억하기가 꺼져 있어요."}
            if rank is not None and type(rank) is not int:
                return {"ok": False, "error": "번호가 올바르지 않아요."}
            if answer is not None and (not isinstance(answer, str) or not answer.strip() or len(answer) > 1024):
                return {"ok": False, "error": "파일 경로를 확인해 주세요."}
            event = findsignals.record_pick(rank, answer.strip() if answer else None, self.home)
        except (ValueError, OSError) as exc:
            return {"ok": False, "error": str(exc) if isinstance(exc, ValueError) else "기록하지 못했어요."}
        return {"ok": True, "found_rank": event.get("found_rank")}

    def signals(self, on):
        if not isinstance(on, bool):
            return {"ok": False, "error": "on은 true/false여야 합니다."}
        try:
            findsignals.set_enabled(self.home, on)
            config.update(self.home, find_signals_asked=True)
        except (ValueError, OSError):
            return {"ok": False, "error": "설정을 저장하지 못했어요."}
        return {"ok": True, "recording": on}

    def dismiss_consent(self):
        try:
            config.update(self.home, find_signals_asked=True)
        except OSError:
            return {"ok": False, "error": "설정을 저장하지 못했어요."}
        return {"ok": True}
