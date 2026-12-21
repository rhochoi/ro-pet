"""상태창 메모장(2026-12-15): 노션처럼 줄 앞 기호 + 스페이스로 바로 서식이 되고, ~/.ro/notes.md 한 파일(0600)에만 저장된다."""
import json
import os
import random
import re
import stat
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

os.environ.setdefault("RO_LANG", "source")

from ro import notes, pet
from tests._pet_browser import launch_chromium

try:
    from playwright.sync_api import sync_playwright
except ImportError:  # 선택 의존성
    sync_playwright = None

UI = Path(pet.__file__).parent / "pet_ui"


# Enter·Tab·지우기 점검표(2026-12-15): 이름, 시작 글, 커서([줄, 칸]·"줄,칸-줄,칸" 선택·"all"·None=끝), 누르는 키("="는 글자), 저장되는 글("|"는 줄바꿈)
KEY_CASES = [
    ("제목 앞에서 Enter","# T\n",(0,0),["Enter"],"|# T"),
    ("끝낸 할 일 앞에서 Enter","- [x] a\n",(0,0),["Enter"],"- [ ] |- [x] a"),
    ("하위가 있는 항목 끝에서 Enter","- a\n    - b\n",(0,1),["Enter","=x"],"- a|    - x|    - b"),
    ("굵은 글 끝에서 Enter 뒤 쓰기","**a**\n",(0,1),["Enter","=x"],"**a**|x"),
    ("코드 조각 끝에서 Enter 뒤 쓰기","`a`\n",(0,1),["Enter","=x"],"`a`|x"),
    ("굵은 글 가운데 Enter","**ab** c\n",(0,1),["Enter"],"**a**|**b** c"),
    ("목록에서 Shift+Enter","- a\n",None,["Shift+Enter","=b"],"- a<br>b"),
    ("문단에서 Shift+Enter","a\n",None,["Shift+Enter","=b"],"a|b"),
    ("문단에서 Tab","a\n",None,["Tab","=x"],"ax"),
    ("제목에서 Tab","# a\n",None,["Tab","=x"],"# ax"),
    ("인용에서 Tab","> a\n",None,["Tab","=x"],"> ax"),
    ("목록 아래 문단에서 Tab","- a\nb\n",None,["Tab"],"- a|    - b"),
    ("코드에서 Tab","```\na\n```\n",None,["Tab","=x"],"```|a    x|```"),
    ("--- 치고 Enter","",None,["=---","Enter","=x"],"---|x"),
    ("한글 자판의 ₩₩₩", "", None, ["=₩₩₩ x"], "```|x|```"),
    ("``` 치고 Enter","",None,["=```","Enter","=x"],"```|x|```"),
    ("코드 안 Enter","```\na\n```\n",None,["Enter","=b"],"```|a|b|```"),
    ("코드 가운데 Enter","```\nab\n```\n",(0,1),["Enter","=x"],"```|a|xb|```"),
    ("코드 끝 Enter 두 번","```\na\n```\n",None,["Enter","Enter","=x"],"```|a|```|x"),
    ("코드 다음 빈 줄 Backspace","```\na\n```\n\n\nz\n",(1,0),["Backspace","=x"],"```|ax|```|z"),
    ("하위 딸린 항목 Tab", "- a\n- b\n    - c\n", (1, 1), ["Tab"], "- a|    - b|        - c"),
    ("- 다음 [ ] 치기","",None,["=- [ ] a"],"- [ ] a"),
    ("- 다음 [] 치기","",None,["=- [] a"],"- [ ] a"),
    ("2. 로 시작","",None,["=2. a"],"2\\. a"),
    ("여러 줄 골라 Enter","- abc\n- def\n- ghi\n","0,1-2,1",["Enter"],"- a|- hi"),
    ("거꾸로 골라 Enter","- abc\n- def\n- ghi\n","2,1-0,1",["Enter"],"- a|- hi"),
    ("여러 줄 골라 글자","- abc\n# def\n- [ ] ghi\n","0,1-2,1",["=x"],"- axhi"),
    ("여러 줄 골라 Backspace","- abc\n- def\n- [ ] ghi\n","0,1-2,1",["Backspace"],"- ahi"),
    ("전체 골라 Backspace","# abc\n- def\n","all",["Backspace","=x"],"x"),
    ("줄 끝에서 Delete","a\n- [ ] b\n",(0,1),["Delete"],"ab"),
    ("한 줄 안 골라 Enter","- abcd\n","0,1-0,3",["Enter"],"- a|- d"),
    ("Enter 되돌리기","- ab\n",(0,1),["Enter","Meta+z"],"- ab"),
    ("서식 되돌리기","",None,["=# a","Meta+z","Meta+Shift+z"],"# a"),
    ("Tab 되돌리기","- a\n- b\n",None,["Tab","Meta+z"],"- a|- b"),
    ("앞 번호 잇기","1. a\n",None,["Enter","Enter","=2. b"],"1. a|2. b"),
    ("날짜로 시작","",None,["=12. 25 x","Enter"],"12\\. 25 x"),
    ("빈 줄 여러 개 Enter","a\n",None,["Enter","Enter","=b"],"a||b"),
    ("하위 빈 항목 Enter 끝까지","- a\n    - b\n",None,["Enter","Enter","Enter","=x"],"- a|    - b|x"),
    ("인용 끝내기","> a\n",None,["Enter","Enter","=x"],"> a|x"),
]
SET_CARET = """([c])=>{const B=[...document.querySelectorAll('#noteEditor .nb')];const at=(l,o)=>{const b=B[l];const w=document.createTreeWalker(b,4);let t;while(t=w.nextNode()){if(o<=t.length)return[t,o];o-=t.length;b._l=t}return b._l?[b._l,b._l.length]:[b,b.childNodes.length]};const s=getSelection();noteEditor.focus();
if(c==='all'){s.selectAllChildren(noteEditor);return}
if(typeof c==='string'){const[a,b]=c.split('-').map(x=>x.split(',').map(Number));const p=at(...a),q=at(...b);s.setBaseAndExtent(p[0],p[1],q[0],q[1]);return}
const p=at(...c);s.collapse(p[0],p[1])}"""
# 메모 구조가 멀쩡한가: 블록만 있고, 남은 글꼴 껍데기가 없고, 초점이 메모에 있고, 저장한 글을 다시 열어도 같다
CHECK_NOTE = """()=>{const E=document.querySelector('#noteEditor'),o=[];
for(const n of E.childNodes) if(!(n.nodeType===1&&n.classList.contains('nb'))) o.push('블록 밖 '+(n.outerHTML||n.nodeValue));
for(const b of E.children){ if(b.querySelector('div,p,font')||[...b.querySelectorAll('span')].some(x=>!x.closest('.nb-check')))o.push('이상한 태그 '+b.outerHTML.replace(/<svg.*?<\\/svg>/g,'')); if((b.dataset.t==='todo')!==!!b.querySelector('.nb-check'))o.push('원 어긋남');if(b.dataset.t!=='hr'&&b.getBoundingClientRect().height<18)o.push('납작한 줄 '+b.outerHTML);}
if(document.activeElement!==E)o.push('초점 나감 '+(document.activeElement.id||document.activeElement.className));
const f=(els)=>[...els].map(b=>(b.dataset.l||0)+b.dataset.t+(b.hasAttribute('data-done')?'*':'')+':'+b.textContent.replace(/[\\u200B]/g,'').replace(/\\u00A0/g,' ')).map(x=>x.replace(/^(0p:)\\s+$/,'$1'));
const a=f(E.children);while(a.length>1&&a.at(-1)==='0p:')a.pop();const md=RoNote.serialize();const g=f(RoNote.parse(md.replace(/\\n$/,'')));
if(a.join('|')!==g.join('|'))o.push('다시 열면 다름\\n   지금 '+a.join('|')+'\\n   다시 '+g.join('|'));
return o}"""
FUZZ_START="# 제목\n- 하나\n    - [x] 둘 **굵게** 끝\n    - 셋\n1. 넷\n2. 다섯\n> 인용\n```\ncode\nx\n```\n---\n보통 `줄`\n"
FUZZ_KEYS=["Enter"]*5+["Shift+Enter"]*2+["Tab"]*4+["Shift+Tab"]*2+["Backspace"]*4+["Delete"]*2+["ArrowUp","ArrowDown","ArrowLeft","ArrowRight","Home","End"]*2+["Shift+ArrowDown","Shift+ArrowUp","Shift+ArrowRight","Shift+End","Meta+b","Meta+z","Meta+Shift+z"]
FUZZ_TXT=["가나","a","- ","[] ","# ","1. ","> ","``` ","--- ","**b** ","`c` "," ","12. 25 ","*i* "]


class NotesApiTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rt = pet.PetRuntime(home=self.tmp.name, log_dir=self.tmp.name, map_path=str(Path(self.tmp.name) / "map.json"))

    def test_empty_until_written_then_round_trips_privately(self):
        self.assertEqual(self.rt.notes_api({"op": "get"})["text"], "")
        text = "# 금요일\n- [ ] 미나에게 답장\n- [x] **충전기**\n"
        done = self.rt.notes_api({"op": "set", "text": text})
        self.assertEqual(done, {"ok": True, "rev": notes.rev(text)})
        self.assertEqual(self.rt.notes_api({"op": "get"})["text"], text)
        self.assertEqual(self.rt.notes_api({"op": "get", "rev": done["rev"]}), {"ok": True, "same": True, "rev": done["rev"]})
        path = Path(self.tmp.name) / "notes.md"
        self.assertEqual(stat.S_IMODE(path.stat().st_mode), 0o600)
        self.assertEqual(path.read_text(encoding="utf-8"), text)

    def test_refuses_bad_input_without_touching_the_file(self):
        self.rt.notes_api({"op": "set", "text": "keep"})
        for bad in ({"op": "set", "text": 3}, {"op": "set"}, {"op": "nope"}, {},
                    {"op": "set", "text": "x" * (notes.MAX + 1)}):
            self.assertFalse(self.rt.notes_api(bad)["ok"], bad)
        self.assertEqual(self.rt.notes_api({"op": "get"})["text"], "keep")

    def test_does_not_follow_a_symlink(self):
        outside = Path(self.tmp.name) / "outside.txt"
        outside.write_text("secret")
        (Path(self.tmp.name) / "notes.md").symlink_to(outside)
        self.assertFalse(self.rt.notes_api({"op": "get"})["ok"])
        self.assertFalse(self.rt.notes_api({"op": "set", "text": "x"})["ok"])
        self.assertEqual(outside.read_text(), "secret")

    def test_what_another_app_wrote_is_merged_not_overwritten(self):
        path = Path(self.tmp.name) / "notes.md"
        base = self.rt.notes_api({"op": "set", "text": "a\n\nb\n\nc\n"})["rev"]
        path.write_text("a\n\nb\n\nC\n")                                  # 다른 앱이 셋째 줄을 고쳤다
        got = self.rt.notes_api({"op": "set", "text": "A\n\nb\n\nc\n", "base": base})
        self.assertEqual(got["text"], "A\n\nb\n\nC\n")
        self.assertEqual(path.read_text(), got["text"])
        for mine, theirs, want in (("a\nX\n", "a\nY\n", ("X", "Y")), ("a\nb\nm\n", "a\nb\nt\n", ("m", "t")), ("m\n", "t\n", ("m", "t"))):
            for word in want:
                self.assertIn(word, notes.merge("a\nb\n", mine, theirs))      # 같은 자리를 고쳤으면 둘 다 남긴다

    def test_keeps_the_note_from_before_a_big_delete(self):
        home = Path(self.tmp.name)
        self.rt.notes_api({"op": "set", "text": "여행 준비물 목록과 일정\n"})
        self.rt.notes_api({"op": "set", "text": "\n"})
        self.assertIn("여행 준비물 목록과 일정\n", self.rt.notes_api({"op": "get"})["past"])
        for p in [home / "notes.past", *(home / "notes.past").iterdir()]:
            self.assertEqual(stat.S_IMODE(p.stat().st_mode), 0o700 if p.is_dir() else 0o600)
        for i in range(40):
            self.rt.notes_api({"op": "set", "text": "긴 글을 적었다가 " * 5 + str(i)}); self.rt.notes_api({"op": "set", "text": ""})
        self.assertLessEqual(len(list((home / "notes.past").iterdir())), notes.PAST_KEEP)
        old = sorted((home / "notes.past").iterdir())[0]
        os.utime(old, (1, 1))
        self.rt.notes_api({"op": "set", "text": "다시 적은 긴 글입니다 정말로"}); self.rt.notes_api({"op": "set", "text": ""})
        self.assertFalse(old.exists())                                          # 이레가 지난 글은 남기지 않는다

    def test_a_loosened_note_is_tightened_quietly_but_nothing_else_is(self):
        home = Path(self.tmp.name)
        self.rt.notes_api({"op": "set", "text": "메모"})
        note, other, outside = home / "notes.md", home / "other.txt", home / "outside.txt"
        os.chmod(note, 0o644)                                     # 다른 앱이 저장하면 이렇게 된다
        self.assertEqual(self.rt.snapshot()["mood"], "idle")      # ro가 이유 없이 떨지 않는다
        self.assertEqual(stat.S_IMODE(note.stat().st_mode), 0o600)
        self.assertEqual(note.read_text(), "메모")
        other.write_text("x"); os.chmod(other, 0o644)
        self.rt._disk_cache = None
        self.assertEqual(self.rt.snapshot()["mood"], "anxious")   # 다른 파일은 고치지 않고 알린다
        self.assertEqual(stat.S_IMODE(other.stat().st_mode), 0o644)
        other.unlink(); note.unlink(); outside.write_text("x"); os.chmod(outside, 0o644); note.symlink_to(outside)
        notes.secure(home)
        self.assertEqual(stat.S_IMODE(outside.stat().st_mode), 0o644)   # 링크 너머는 건드리지 않는다

    def test_says_why_it_cannot_open(self):
        path = Path(self.tmp.name) / "notes.md"
        path.write_bytes(b"\xff\xfe\x00"); self.assertEqual(self.rt.notes_api({"op": "get"})["why"], "read")
        path.write_text("x" * (notes.MAX + 1)); self.assertEqual(self.rt.notes_api({"op": "get"})["why"], "long")
        self.assertEqual(self.rt.notes_api({"op": "set", "text": "짧은 글"})["why"], "long")   # 못 연 파일은 덮어쓰지도 않는다
        self.assertEqual(len(path.read_text()), notes.MAX + 1)

    def test_server_opens_it_and_only_notes_get_a_bigger_body(self):
        server = pet.start_server(self.rt)
        self.addCleanup(server.server_close)
        self.addCleanup(server.shutdown)
        base = "http://127.0.0.1:%d" % server.server_address[1]

        def post(path, body):
            req = urllib.request.Request(base + path, data=json.dumps(body).encode(), method="POST",
                                         headers={"Content-Type": "application/json", "X-Ro-Token": self.rt.token,
                                                  "Origin": base})
            try:
                with urllib.request.urlopen(req) as r:
                    return r.status, json.loads(r.read())
            except urllib.error.HTTPError as e:
                return e.code, json.loads(e.read())
        big = "가" * 20_000   # 한글 2만 자 ≈ 60KB: 다른 경로의 32KB 상한을 넘는다
        self.assertEqual(post("/api/notes", {"op": "set", "text": big})[0], 200)
        self.assertEqual(post("/api/notes", {"op": "get"})[1]["text"], big)
        self.assertEqual(post("/api/prefs", {"theme": big})[0], 413)


@unittest.skipUnless(sync_playwright, "playwright/chromium 필요")
class NotesEditorTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pw = sync_playwright().start()
        cls.addClassCleanup(cls.pw.stop)
        cls.browser = launch_chromium(cls.pw)
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.rt = pet.PetRuntime(home=self.tmp.name, log_dir=self.tmp.name, map_path=str(Path(self.tmp.name) / "map.json"))
        self.server = pet.start_server(self.rt)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def open(self):
        ctx = self.browser.new_context(viewport={"width": 388, "height": 760}, reduced_motion="reduce")
        self.addCleanup(ctx.close)
        page = ctx.new_page()
        page.goto("http://127.0.0.1:%d/" % self.server.server_address[1])
        page.wait_for_selector("#stage")
        page.evaluate("setBubbleOpen(true)")
        page.wait_for_selector("#paneNotes", state="visible")
        page.wait_for_function("document.activeElement.id === 'noteEditor'")   # 열면 바로 이어 쓸 수 있다
        if self.saved().strip():
            page.wait_for_function("document.querySelector('#noteEditor').innerText.trim().length > 0")
        return page

    def seen(self, page):   # 첫 줄에 보이는 글(빈 줄을 지키는 보이지 않는 글자는 뺀다)
        return page.inner_text("#noteEditor .nb").replace("\u200b", "").strip()

    def saved(self):
        p = Path(self.tmp.name) / "notes.md"
        return p.read_text(encoding="utf-8") if p.exists() else ""

    def test_symbols_then_space_become_formatting_right_away(self):
        page = self.open()
        kb = page.keyboard
        kb.type("# Friday"); kb.press("Enter")
        self.assertEqual(page.evaluate("document.querySelector('#noteEditor .nb').dataset.t"), "h1")   # 기호는 사라지고 제목이 된다
        self.assertEqual(self.seen(page), "Friday")
        kb.type("[] Reply to Mina"); kb.press("Enter")
        kb.type("Pack the **charger** now"); kb.press("Enter"); kb.press("Enter")   # 빈 할 일에서 Enter: 목록이 끝난다
        kb.type("- Walk"); kb.press("Enter")
        kb.type("Try `brew`"); kb.press("Enter"); kb.press("Enter")
        kb.type("1. one"); kb.press("Enter"); kb.type("two"); kb.press("Enter"); kb.press("Enter")
        kb.type("> calm"); kb.press("Enter"); kb.press("Enter")
        kb.type("---"); kb.type(" ")
        kb.type("end")
        types = page.evaluate("[...document.querySelectorAll('#noteEditor .nb')].map(b => b.dataset.t)")
        self.assertEqual(types, ["h1", "todo", "todo", "li", "li", "ol", "ol", "quote", "hr", "p"])
        self.assertEqual(page.evaluate("document.querySelectorAll('#noteEditor b').length"), 1)
        self.assertEqual(page.evaluate("document.querySelectorAll('#noteEditor code').length"), 1)
        page.click("#noteEditor .nb-check")   # 원을 누르면 끝냄 표시
        self.assertEqual(page.evaluate("[...document.querySelectorAll('#noteEditor [role=checkbox]')].map(c => c.getAttribute('aria-checked'))"), ["true", "false"])
        page.evaluate("RoNote.flush()")
        page.wait_for_function("1", timeout=1000)
        page.wait_for_timeout(300)
        self.assertEqual(self.saved(), "# Friday\n\n- [x] Reply to Mina\n- [ ] Pack the **charger** now\n- Walk\n- Try `brew`\n"
                                       "1. one\n2. two\n\n> calm\n\n---\n\nend\n")

    def test_symbols_arriving_through_the_korean_input_method_work_too(self):
        # Mac 한글 입력기는 스페이스도 조합(insertFromComposition)으로 넣는다. 실제 앱에서만 나던 문제(2026-12-15)
        page = self.open()
        cdp = page.context.new_cdp_session(page)
        for symbol, kind in (("#", "h1"), ("-", "li"), ("[]", "todo")):
            page.keyboard.type(symbol)
            cdp.send("Input.imeSetComposition", {"text": " ", "selectionStart": 1, "selectionEnd": 1})
            cdp.send("Input.insertText", {"text": " "})
            for text in ("ㅇ", "아", "안"):
                cdp.send("Input.imeSetComposition", {"text": text, "selectionStart": 1, "selectionEnd": 1})
            cdp.send("Input.insertText", {"text": "안"})
            self.assertEqual(page.evaluate("(b => b.dataset.t + ':' + b.textContent.replace(/\\u200B/g, ''))(document.querySelector('#noteEditor').lastElementChild)"), kind + ":안")
            page.keyboard.press("Enter")
            if kind != "h1": page.keyboard.press("Enter")
        self.assertEqual(self.md(page), "# 안\n- 안\n- [ ] 안\n")

    def test_an_empty_line_is_never_really_empty(self):
        # 조합을 끝낼 때 WebKit이 빈 줄을 없애 목록이 풀리던 것을 막는다
        page = self.fresh("- a\n")
        page.keyboard.press("Enter")
        self.assertEqual(page.evaluate("document.querySelector('#noteEditor').lastElementChild.textContent"), "\u200b")
        page.keyboard.type("b"); page.keyboard.press("Backspace")
        self.assertEqual(page.evaluate("document.querySelector('#noteEditor').lastElementChild.textContent"), "\u200b")
        self.assertEqual(self.md(page), "- a\n- \n")

    def test_backspace_at_the_start_undoes_only_the_format(self):
        page = self.open()
        page.keyboard.type("[] milk")
        page.keyboard.press("Home")
        page.keyboard.press("Backspace")
        self.assertEqual(page.evaluate("document.querySelector('#noteEditor .nb').dataset.t"), "p")
        self.assertEqual(self.seen(page), "milk")

    def outline(self, page):
        return page.evaluate("[...document.querySelectorAll('#noteEditor .nb')].map(b => `${b.dataset.l || 0}${b.dataset.t}${b.dataset.n || ''}:${b.innerText.replace(/\\u200B/g, '').trim()}`)")

    def test_tab_makes_sub_items_and_shift_tab_brings_them_back_with_their_children(self):
        page = self.open()
        kb = page.keyboard
        kb.type("[] trip"); kb.press("Tab")                      # 첫 항목은 들어갈 상위가 없다
        self.assertEqual(self.outline(page), ["0todo:trip"])
        self.assertEqual(page.evaluate("document.activeElement.id"), "noteEditor")   # 그래도 포커스는 메모에 남는다
        kb.press("Enter"); kb.type("bag"); kb.press("Tab"); kb.press("Tab")          # 한 번에 한 단까지만
        kb.press("Enter"); kb.type("socks"); kb.press("Tab")
        kb.press("Enter"); kb.press("Enter"); kb.type("map")     # 빈 하위 항목에서 Enter: 한 단 올라온다
        self.assertEqual(self.outline(page), ["0todo:trip", "1todo:bag", "2todo:socks", "1todo:map"])
        kb.press("ArrowUp"); kb.press("ArrowUp"); kb.press("Shift+Tab")              # bag을 올리면 socks도 함께 온다
        self.assertEqual(self.outline(page), ["0todo:trip", "0todo:bag", "1todo:socks", "1todo:map"])
        page.evaluate("RoNote.flush()"); page.wait_for_timeout(300)
        self.assertEqual(self.saved(), "- [ ] trip\n- [ ] bag\n    - [ ] socks\n    - [ ] map\n")
        page.reload(); page.wait_for_function("document.querySelectorAll('#noteEditor .nb').length === 4")
        self.assertEqual([x.split(":")[0] for x in self.outline(page)], ["0todo", "0todo", "1todo", "1todo"])

    def test_sub_item_numbers_backspace_and_depth(self):
        page = self.open()
        kb = page.keyboard
        kb.type("1. a"); kb.press("Enter"); kb.type("b"); kb.press("Tab"); kb.press("Enter"); kb.type("c")
        kb.press("Enter"); kb.type("d"); kb.press("Shift+Tab")
        self.assertEqual(self.outline(page), ["0ol1:a", "1ol1:b", "1ol2:c", "0ol2:d"])   # 하위가 끼어도 상위 번호는 이어진다
        kb.press("ArrowUp"); kb.press("Home"); kb.press("Backspace")                     # 하위 항목은 서식보다 단이 먼저 풀린다
        self.assertEqual(self.outline(page), ["0ol1:a", "1ol1:b", "0ol2:c", "0ol3:d"])
        for _ in range(6):
            kb.press("End"); kb.press("Enter"); kb.type("x"); kb.press("Tab")
        self.assertEqual(page.evaluate("Math.max(...[...document.querySelectorAll('#noteEditor .nb')].map(b => +b.dataset.l || 0))"), 3)

    def test_reads_lists_indented_by_two_spaces_four_spaces_or_tabs(self):
        self.rt.notes_api({"op": "set", "text": "- a\n  - b\n    - c\n- d\n\t- [x] e\ntext\n    - lone\n"})
        page = self.open()
        self.assertEqual(self.outline(page), ["0li:a", "1li:b", "2li:c", "0li:d", "1todo:e", "0p:text", "0li:lone"])

    def md(self, page):   # 블록 사이의 칸막이 빈 줄과 빈 할 일의 <br>은 빼고 본다(형식 자체는 test_saved_file_is_standard_markdown이 본다)
        return re.sub(r"\n(\n+)", r"\1", page.evaluate("RoNote.serialize()")).replace("[ ] <br>\n", "[ ] \n")

    def test_command_b_bolds_the_selection_and_takes_it_back(self):
        page = self.open()
        kb = page.keyboard
        kb.type("buy milk now"); kb.press("Home")
        for _ in range(4): kb.press("ArrowRight")
        for _ in range(5): kb.press("Shift+ArrowRight")           # "milk " 뒤 빈칸까지 골라도
        kb.press("Meta+b")
        self.assertEqual(self.md(page), "buy **milk** now\n")     # 표시는 글자에만 붙는다
        self.assertEqual(page.evaluate("getSelection().toString()"), "milk ")
        kb.press("Meta+b")
        self.assertEqual(self.md(page), "buy milk now\n")
        kb.press("End"); kb.press("Meta+b"); kb.type("!!"); kb.press("Meta+b"); kb.type(" ok")   # 고른 글이 없으면 이어 치는 글부터
        self.assertEqual(self.md(page), "buy milk now<b>!!</b> ok\n")

    def test_command_b_over_several_lines_leaves_headings_and_code_alone(self):
        self.rt.notes_api({"op": "set", "text": "# Title\n- one\n- [ ] two\n```\nx\n```\n"})
        page = self.open()
        page.keyboard.press("ControlOrMeta+a"); page.keyboard.press("Meta+b")
        self.assertEqual(self.md(page), "# Title\n- **one**\n- [ ] **two**\n```\nx\n```\n")
        page.keyboard.press("Meta+b")
        self.assertEqual(self.md(page), "# Title\n- one\n- [ ] two\n```\nx\n```\n")

    def test_bold_over_other_formats_survives_reopening(self):
        for text in ("**a *b* c**", "*a **b** c*", "**a `x*y` b**", "<b>a *b*</b>", "~~a **b**~~", "2 ** 3 ** 4", "a * b * c", "**a** **b**"):
            self.rt.notes_api({"op": "set", "text": text + "\n"})
            page = self.open()
            self.assertEqual(self.md(page).replace("\\*", "*"), text + "\n")   # 글자로 쓴 *에는 \\가 붙는다
        self.rt.notes_api({"op": "set", "text": "a *b* `c` d\n"})
        page = self.open()
        page.keyboard.press("ControlOrMeta+a"); page.keyboard.press("Meta+b")
        saved = self.md(page)
        self.assertEqual(saved, "**a *b* `c` d**\n")
        self.assertEqual(page.evaluate("t => { const d = document.createElement('div'); d.append(...RoNote.parse(t)); return d.innerText.replace(/\\u200B/g, '').trim(); }", saved), "a b c d")

    def fresh(self, text):
        self.rt.notes_api({"op": "set", "text": text})
        return self.open()

    def test_enter_tab_and_delete_in_every_kind_of_line(self):
        page = self.open()
        for name, text, caret, keys, want in KEY_CASES:
            with self.subTest(name):
                page.wait_for_function("RoNote.settled()")
                self.rt.notes_api({"op": "set", "text": text})
                page.evaluate("async () => { await RoNote.load(); getSelection().removeAllRanges(); noteEditor.blur(); RoNote.focusEnd(); }")
                page.evaluate(SET_CARET, [[page.evaluate("noteEditor.children.length - 1"), 999]])
                if caret is not None:
                    page.evaluate(SET_CARET, [caret if isinstance(caret, str) else list(caret)])
                for k in keys:
                    page.keyboard.type(k[1:]) if k[0] == "=" else page.keyboard.press(k)
                self.assertEqual(self.md(page).rstrip("\n").replace("\n", "|"), want)
                self.assertEqual(page.evaluate(CHECK_NOTE), [])

    LONG = "\n" + "\n".join("- line %d" % i for i in range(40)) + "\n"

    def next_line(self, page):
        page.evaluate("() => new Promise(r => requestAnimationFrame(() => requestAnimationFrame(r)))")
        return page.evaluate("(n => n.hidden ? null : n.innerText.trim())(document.getElementById('noteNext'))")

    def test_next_line_shows_the_first_open_todo_only_when_it_is_out_of_sight(self):
        page = self.fresh("- [x] train\n- [ ] pack\n    - [x] bag\n    - [ ] charger\n- [ ] print\n" + self.LONG)
        self.assertEqual(self.next_line(page), "charger")                  # 끝낸 일은 건너뛰고, 하위가 남았으면 그 안의 첫 일
        self.assertFalse(page.is_visible("#notesBrand"))
        page.evaluate("noteEditor.scrollTop = 0"); page.wait_for_timeout(60)
        self.assertIsNone(self.next_line(page))                            # 이미 보이면 두 번 보이지 않는다
        self.assertTrue(page.is_visible("#notesBrand"))
        page.evaluate("noteEditor.scrollTop = 9999"); page.wait_for_timeout(60)
        self.assertEqual(self.next_line(page), "charger")
        for text in ("- [ ] short\n", "no todo" + self.LONG, "- [x] all\n- [ ] <br>\n" + self.LONG):
            self.rt.notes_api({"op": "set", "text": text}); page.evaluate("RoNote.load()"); page.wait_for_timeout(150)
            self.assertIsNone(self.next_line(page), text[:20])

    def test_pressing_the_next_line_finishes_it_and_brings_the_next(self):
        page = self.fresh("- [ ] pack\n    - [ ] charger\n- [ ] print\n" + self.LONG)
        spot = "(() => { const s = getSelection(); return [document.activeElement.id, s.anchorNode.textContent, s.anchorOffset]; })()"
        before, top = page.evaluate(spot), page.evaluate("noteEditor.scrollTop")
        page.click("#noteNext")
        self.assertEqual(page.get_attribute("#noteNext", "aria-checked"), "true")     # 끝냄 표시를 먼저 보여 주고
        self.assertEqual(page.evaluate(spot), before)                                 # 쓰던 자리는 그대로
        self.assertEqual(page.evaluate("noteEditor.scrollTop"), top)
        for want in ("pack", "print", None):                                          # 하위를 끝내면 상위, 그다음 일, 없으면 ro
            page.wait_for_timeout(550)
            self.assertEqual(self.next_line(page), want)
            if want: page.click("#noteNext")
        page.wait_for_function("RoNote.settled()")
        self.assertTrue(self.saved().startswith("- [x] pack\n    - [x] charger\n- [x] print\n"))
        page.keyboard.press("Meta+z"); page.wait_for_timeout(100)
        self.assertEqual(self.next_line(page), "print")                               # 잘못 눌렀으면 ⌘Z
        page.keyboard.type("!")
        self.assertIn("line 39!", self.md(page))                                      # 이어 쓰면 쓰던 줄에 들어간다

    def test_a_long_next_line_never_pushes_the_icons(self):
        page = self.fresh("- [ ] " + "여행자 보험 서류 다시 확인하고 메일로 보내기 " * 3 + "\n" + self.LONG)
        box = page.evaluate("['noteNext','lookBtn','closeBtn','bubble'].map(i => { const r = document.getElementById(i).getBoundingClientRect(); return [r.left, r.right, r.height]; })")
        self.assertLessEqual(box[0][1], box[1][0]); self.assertEqual(box[1][2], 28)
        self.assertLessEqual(box[2][1], box[3][1] - 16)
        page.click("#lookBtn"); self.assertFalse(page.is_visible("#noteNext"))        # 꾸미기·옷장에는 없다
        page.click("#pageBack"); self.assertTrue(page.is_visible("#noteNext"))

    def test_undo_reaches_the_note_before_a_big_delete_but_never_an_unrelated_old_one(self):
        self.rt.notes_api({"op": "set", "text": "여행 준비물과 일정을 길게 적은 글\n"})
        self.rt.notes_api({"op": "set", "text": ""})
        page = self.open()                                                  # 크게 지운 채 다시 켰다
        page.keyboard.press("Meta+z"); page.wait_for_timeout(100)
        self.assertIn("여행 준비물", self.md(page))
        page.close()
        self.rt.notes_api({"op": "set", "text": "오늘 새로 적은 글, 앞의 글과는 길이가 비슷하다\n"})
        page = self.open()
        page.keyboard.type("가")
        for _ in range(6): page.keyboard.press("Meta+z")
        self.assertEqual(self.md(page), "오늘 새로 적은 글, 앞의 글과는 길이가 비슷하다\n")   # 열었을 때의 글에서 멈춘다

    def test_a_long_note_follows_the_caret(self):
        css = (UI / "pet.css").read_text(encoding="utf-8")
        self.assertIn(".note-editor { position: absolute; inset: 0 0 32px; overflow-y: auto;", css)   # flex 높이는 WebKit에서 늘어난다(실측)
        page = self.fresh("\n".join("line %d" % i for i in range(60)) + "\n")
        for _ in range(3): page.keyboard.press("Enter")
        self.assertTrue(page.evaluate("""(() => { const l = document.querySelector('#noteEditor').lastElementChild.getBoundingClientRect(),
            e = noteEditor.getBoundingClientRect(); return l.bottom <= e.bottom + 1; })()"""))

    def test_random_keys_never_break_the_note_and_undo_returns_to_the_start(self):
        for seed in range(4):
            rnd = random.Random(seed)
            page = self.fresh(FUZZ_START)
            first = self.md(page)
            done = []
            for _ in range(45):
                if rnd.random() < .35:
                    done.append("=" + rnd.choice(FUZZ_TXT)); page.keyboard.type(done[-1][1:])
                else:
                    k = rnd.choice(FUZZ_KEYS)
                    if k == "Shift+Tab": continue        # 목록 밖에서는 머리줄 버튼으로 나가는 길이다
                    done.append(k); page.keyboard.press(k)
                self.assertEqual(page.evaluate(CHECK_NOTE), [], (seed, done[-6:]))
            for _ in range(200): page.keyboard.press("Meta+z")
            self.assertEqual(self.md(page), first, seed)

    def test_saved_file_is_standard_markdown(self):
        # 외부 해석기(remark GFM)로 무작위 메모를 판정해 찾은 자리들(2026-12-16). 다른 앱에서도 같은 뜻으로 읽히는 적기다
        page = self.open()
        for blocks, want in (
            ([["p", "가"], ["p", "나"]], "가\n\n나\n"),                                   # 붙여 적으면 한 문단이 된다
            ([["li", "가"], ["p", "나"]], "- 가\n\n나\n"),                                 # 붙여 적으면 목록 안의 글이 된다
            ([["p", "가"], ["hr", ""]], "가\n\n---\n"),                                    # 붙여 적으면 제목이 된다
            ([["li", "가"], ["li", "", 1]], "- 가\n\n    - \n"),                           # 빈 하위 항목이 윗줄을 제목으로 만든다
            ([["todo", ""]], "- [ ] <br>\n"),                                              # 내용이 없으면 할 일이 아니다
            ([["quote", "# 가"]], "> \\# 가\n"), ([["ol", "- 가"]], "1. \\- 가\n"),
            ([["h1", "가 #"]], "# 가 \\#\n"),
            ([["p", "<b>\"메모\"</b>는 <b>굵게</b>는"]], "<b>\"메모\"</b>는 **굵게**는\n"),    # 문장부호 뒤에 조사가 붙으면 **가 닫히지 않는다
            ([["p", "5 * 3"]], "5 * 3\n"), ([["p", "3~5시 7~9시"]], "3\\~5시 7\\~9시\n"),
        ):
            got = page.evaluate("""bs => { const ed = document.querySelector('#noteEditor'); ed.replaceChildren(...bs.map(([t, html, l]) => {
                const b = RoNote.parse({li: '- x', ol: '1. x', todo: '- [ ] x', quote: '> x', h1: '# x', hr: '---', p: 'x'}[t])[0];
                if (t !== 'hr') { b.lastChild.remove(); b.insertAdjacentHTML('beforeend', html); } if (l) b.dataset.l = l; return b; })); return RoNote.serialize(); }""", blocks)
            self.assertEqual(got, want)
            again = page.evaluate("t => { document.querySelector('#noteEditor').replaceChildren(...RoNote.parse(t.replace(/\\n$/, ''))); return RoNote.serialize(); }", got)
            self.assertEqual(again, want)

    def test_symbols_typed_as_text_stay_text_after_reopening(self):
        page = self.open()
        for text in ("- x", "12. 25", "# x", "2 * 3 * 4", "**a**", "`a` ~~b~~ _c_", "<br>", "a\\*b", "---", "[ ] x"):
            md = page.evaluate("""t => { const b = document.querySelector('#noteEditor .nb'); b.textContent = t; return RoNote.serialize(); }""", text)
            got = page.evaluate("t => RoNote.parse(t.replace(/\\n$/, '')).map(b => b.dataset.t + ':' + b.textContent + ':' + b.children.length)", md)
            self.assertEqual(got, ["p:%s:0" % text], md)

    def test_tab_on_several_selected_items_moves_them_together(self):
        self.rt.notes_api({"op": "set", "text": "- a\n- b\n- c\n"})
        page = self.open()
        page.keyboard.press("Shift+ArrowUp"); page.keyboard.press("Tab")
        self.assertEqual(self.outline(page), ["0li:a", "1li:b", "1li:c"])
        page.keyboard.press("Shift+Tab")
        self.assertEqual(self.outline(page), ["0li:a", "0li:b", "0li:c"])

    def test_reopening_shows_the_saved_note_and_hints_dim_once_written(self):
        self.rt.notes_api({"op": "set", "text": "# Plan\n- [x] done\n"})
        page = self.open()
        self.assertEqual(page.evaluate("[...document.querySelectorAll('#noteEditor .nb')].map(b => b.dataset.t)"), ["h1", "todo"])
        self.assertEqual(page.evaluate("getSelection().anchorNode.textContent + getSelection().anchorOffset"), "done4")   # 커서는 글 끝에
        self.assertTrue(page.evaluate("document.querySelector('#noteEditor .nb[data-t=todo]').hasAttribute('data-done')"))
        self.assertFalse(page.is_visible("#notePh"))
        self.assertEqual(page.evaluate("getComputedStyle(document.getElementById('noteHints')).opacity"), "0.5")

    def test_look_and_wardrobe_open_from_icons_and_the_window_keeps_its_height(self):
        page = self.open()
        h = page.evaluate("bubble.getBoundingClientRect().height")
        page.keyboard.type("x" * 3000)   # 길어도 창은 자라지 않고 메모 안에서 스크롤한다
        self.assertAlmostEqual(page.evaluate("bubble.getBoundingClientRect().height"), h, delta=0.5)
        page.click("#lookBtn")
        self.assertEqual(page.evaluate("bubble.dataset.page"), "look")
        self.assertTrue(page.is_visible("#lookTitle"))
        self.assertFalse(page.is_visible("#lookBtn"))
        self.assertAlmostEqual(page.evaluate("bubble.getBoundingClientRect().height"), h, delta=0.5)
        page.click("#pageBack")
        self.assertEqual(page.evaluate("bubble.dataset.page"), "notes")
        page.evaluate("setBubbleOpen(false); setBubbleOpen(true)")
        self.assertEqual(page.evaluate("bubble.dataset.page"), "notes")   # 다시 열면 언제나 메모부터

    def test_edit_shortcuts_reach_the_note_on_a_korean_keyboard(self):
        swift = (Path(pet.__file__).parent / "pet_mac.swift").read_text(encoding="utf-8")
        self.assertIn("[event.characters, event.charactersIgnoringModifiers].compactMap", swift)   # 한글 자판의 ⌘V는 "ㅍ"로도 온다
        self.assertIn('e.code === "KeyB"', (UI / "pet.js").read_text(encoding="utf-8"))

    def test_typed_words_are_never_translated(self):
        js = (UI / "i18n.js").read_text(encoding="utf-8")
        self.assertIn(".note-editor", js[js.index("const RAW"):][:200])
        self.assertIn("n.parentElement.closest(RAW)", js)


if __name__ == "__main__":
    unittest.main()
