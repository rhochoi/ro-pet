"""PR 1 (claude/feat-find-v3) 합격 지표(F1~F4, E3) 및 무료 에디션 찾기 UX v3 회귀 테스트.

검증 지표 (docs/PIVOT-FREE.md 5절·6절):
- F1: 실제 다유형 질문 상위 3 정답률 >= 85% (비밀·범위 밖 위반 0건)
- F2: 같은 질문 Spotlight(mdfind/이름 매칭) 대조군 대비 +15%p 이상
- F3: 검색 세션 중 검색어 3번 이상 고친 비율 측정(session_metrics <= 25%) + 0글자·동반 열람 단서 제공
- F4: 파일명에 단서가 없는 라벨 이미지 묶음 내용 질문 상위 5 정답률 >= 70% + 비슷한 사진 특징점 묶음
- E3: 때 찾기 엔진 켬/끔 A/B MRR +0.05 이상, 미달 시 순위 신호 자동 끄기 게이트 작동
"""
from __future__ import annotations

import json
import os
import plistlib
import shutil
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock
from urllib.error import HTTPError
from urllib.request import Request, urlopen

os.environ.setdefault("RO_LANG", "source")

from ro import config, find, findeval, findsignals, findui, moment, ocr, pet, profile


def _set_where_froms(path: Path, urls: list[str]) -> bool:
    setxattr = getattr(os, "setxattr", None)
    if setxattr is None:
        return False
    try:
        setxattr(str(path), "com.apple.metadata:kMDItemWhereFroms", plistlib.dumps(urls, fmt=plistlib.FMT_BINARY))
        return True
    except OSError:
        return False


def _render_labeled_images(dest_dir: Path) -> bool:
    """macOS AppKit으로 파일명에 단서가 없는 라벨 테스트 이미지 세트를 생성한다."""
    if not shutil.which("swift"):
        return False
    script = r"""
import AppKit
import Foundation

let outDir = URL(fileURLWithPath: CommandLine.arguments[1])
func save(_ name: String, width: Int = 320, height: Int = 240, draw: (CGContext, CGFloat, CGFloat) -> Void) throws {
    let rep = NSBitmapImageRep(
        bitmapDataPlanes: nil, pixelsWide: width, pixelsHigh: height,
        bitsPerSample: 8, samplesPerPixel: 4, hasAlpha: true, isPlanar: false,
        colorSpaceName: .deviceRGB, bytesPerRow: 0, bitsPerPixel: 0
    )!
    NSGraphicsContext.saveGraphicsState()
    let nsCtx = NSGraphicsContext(bitmapImageRep: rep)!
    NSGraphicsContext.current = nsCtx
    let ctx = nsCtx.cgContext
    draw(ctx, CGFloat(width), CGFloat(height))
    NSGraphicsContext.restoreGraphicsState()
    let data = rep.representation(using: .png, properties: [:])!
    try data.write(to: outDir.appendingPathComponent(name))
}

func drawLabel(_ text: String, rect: CGRect, size: CGFloat, color: NSColor) {
    let style = NSMutableParagraphStyle()
    style.alignment = .left
    let attrs: [NSAttributedString.Key: Any] = [
        .font: NSFont.boldSystemFont(ofSize: size),
        .foregroundColor: color,
        .paragraphStyle: style,
    ]
    (text as NSString).draw(in: rect, withAttributes: attrs)
}

// 1. IMG_9001.png & IMG_9002.png: 맑은 파란 하늘 + 구름(비슷한 사진 쌍)
for (idx, cloudShift) in [(1, CGFloat(0)), (2, CGFloat(6))] {
    try save("IMG_900\(idx).png") { ctx, w, h in
        let cs = CGColorSpaceCreateDeviceRGB()
        let grad = CGGradient(colorsSpace: cs, colors: [
            NSColor(calibratedRed: 0.14, green: 0.48, blue: 0.92, alpha: 1).cgColor,
            NSColor(calibratedRed: 0.62, green: 0.84, blue: 0.99, alpha: 1).cgColor,
        ] as CFArray, locations: [0, 1])!
        ctx.drawLinearGradient(grad, start: CGPoint(x: 0, y: h), end: CGPoint(x: 0, y: 0), options: [])
        ctx.setFillColor(NSColor(calibratedWhite: 0.98, alpha: 0.92).cgColor)
        ctx.fillEllipse(in: CGRect(x: 50 + cloudShift, y: 150, width: 95, height: 38))
        ctx.fillEllipse(in: CGRect(x: 90 + cloudShift, y: 162, width: 85, height: 42))
    }
}

// 2. IMG_9003.png: 카페 영수증 이미지 (영수증 문서 + 글자)
try save("IMG_9003.png", width: 320, height: 400) { ctx, w, h in
    ctx.setFillColor(NSColor(calibratedWhite: 0.97, alpha: 1).cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    drawLabel("RECEIPT 영수증\n성수 로스터리 카페\n아메리카노 4,500원\n합계 4,500원", rect: CGRect(x: 24, y: 40, width: 272, height: 300), size: 22, color: .black)
}

// 3. IMG_9004.png: 분기 매출 차트·그래프 이미지
try save("IMG_9004.png") { ctx, w, h in
    ctx.setFillColor(NSColor.white.cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.setStrokeColor(NSColor.darkGray.cgColor)
    ctx.setLineWidth(2)
    ctx.move(to: CGPoint(x: 36, y: 36)); ctx.addLine(to: CGPoint(x: 36, y: 200))
    ctx.move(to: CGPoint(x: 36, y: 36)); ctx.addLine(to: CGPoint(x: 290, y: 36))
    ctx.strokePath()
    let bars: [(CGFloat, CGFloat, NSColor)] = [
        (56, 70, .systemBlue), (112, 115, .systemTeal), (168, 95, .systemIndigo), (224, 150, .systemOrange)
    ]
    for (bx, bh, col) in bars {
        ctx.setFillColor(col.cgColor)
        ctx.fill(CGRect(x: bx, y: 38, width: 36, height: bh))
    }
    drawLabel("Q4 Revenue Chart", rect: CGRect(x: 50, y: 204, width: 240, height: 28), size: 16, color: .black)
}

// 4. IMG_9005.png: 터미널/코드 스크린샷 이미지
try save("IMG_9005.png") { ctx, w, h in
    ctx.setFillColor(NSColor(calibratedRed: 0.11, green: 0.12, blue: 0.15, alpha: 1).cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    drawLabel("$ git status\nOn branch main\nAll tests passed", rect: CGRect(x: 20, y: 40, width: 280, height: 160), size: 18, color: .white)
}

// 5. IMG_9006.png: 산과 초록 숲 자연 풍경 이미지
try save("IMG_9006.png") { ctx, w, h in
    ctx.setFillColor(NSColor(calibratedRed: 0.55, green: 0.78, blue: 0.96, alpha: 1).cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    ctx.setFillColor(NSColor(calibratedRed: 0.22, green: 0.45, blue: 0.28, alpha: 1).cgColor)
    ctx.beginPath()
    ctx.move(to: CGPoint(x: 0, y: 60))
    ctx.addLine(to: CGPoint(x: 110, y: 185))
    ctx.addLine(to: CGPoint(x: 210, y: 95))
    ctx.addLine(to: CGPoint(x: 270, y: 170))
    ctx.addLine(to: CGPoint(x: w, y: 60))
    ctx.closePath()
    ctx.fillPath()
    ctx.setFillColor(NSColor(calibratedRed: 0.16, green: 0.36, blue: 0.18, alpha: 1).cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: 65))
}

// 6. IMG_9007.png: 회의 화이트보드 기획 메모 이미지
try save("IMG_9007.png") { ctx, w, h in
    ctx.setFillColor(NSColor(calibratedRed: 0.98, green: 0.98, blue: 0.96, alpha: 1).cgColor)
    ctx.fill(CGRect(x: 0, y: 0, width: w, height: h))
    drawLabel("런칭 체크리스트\n1. 디자인 검수\n2. 배포 일정 확정", rect: CGRect(x: 24, y: 36, width: 272, height: 170), size: 20, color: .systemBlue)
}
"""
    r = subprocess.run(["swift", "-e", script, str(dest_dir)], capture_output=True, text=True, timeout=45)
    return r.returncode == 0


class FindV3MetricsAndEngineTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.base = Path(self.tmp.name).resolve()
        self.home_patch = mock.patch("pathlib.Path.home", return_value=self.base)
        self.env_patch = mock.patch.dict(os.environ, {"HOME": str(self.base)})
        self.home_patch.start()
        self.env_patch.start()

        self.ro = self.base / ".ro"
        self.dl = self.base / "Downloads"
        self.docs = self.base / "Documents"
        self.desk = self.base / "Desktop"
        for d in (self.dl, self.docs, self.desk):
            d.mkdir(parents=True)

    def tearDown(self) -> None:
        self.env_patch.stop()
        self.home_patch.stop()
        self.tmp.cleanup()

    def test_metrics_F1_and_F2_top3_accuracy_and_margin_over_spotlight(self) -> None:
        """F1(상위 3 정답률 >= 85%) & F2(Spotlight 이름 대조군 대비 +15%p 이상) & 안전 위반 0건."""
        tax = self.docs / "세금"
        proj = self.docs / "프로젝트"
        tax.mkdir()
        proj.mkdir()

        now = 1_800_000_000.0
        created_iso = "2027-01-15T12:00:00+09:00"
        # 비밀 파일(절대 노출 금지)
        (self.dl / ".env").write_text("SECRET_KEY=sk-1234567890abcdefghijklmnop", encoding="utf-8")
        (self.dl / "비밀번호_목록.txt").write_text("pw=hunter2", encoding="utf-8")

        files = {
            "q1": (proj / "견적서_최종.pdf", "법인세 신고 및 연간 계약 금액 1,200만원", now - 3600),
            "q2": (proj / "계약서_2027.txt", "갑과 을의 소프트웨어 공급 계약 조건", now - 7200),
            "q3": (self.dl / "invoice_march.txt", "March cloud hosting billing statement", now - 10000),
            "q4": (proj / "MTA_협약서.txt", "물질 이전 협약 표준 조항", now - 20000),
            "q5": (tax / "부가세_정산표.csv", "공급가액,세액,합계\n100000,10000,110000", now - 1800),
            "q6": (self.desk / "회의록_주간점검.md", "출시 일정 확정 및 QA 체크리스트", now - 500),
            "q7": (self.dl / "vendor_quote_2027.txt", "디자인 시스템 컴포넌트 납품 내역", now - 4000),
            "q8": (tax / "tax_statement_2027.txt", "연말정산 의료비 세액공제 내역서", now - 8000),
            "q9": (proj / "architecture_spec.md", "분산 큐 처리량 벤치마크 결과", now - 9000),
            "q10": (self.desk / "wireframe_v2.txt", "온보딩 화면 플로우 시안 메모", now - 2500),
        }
        for _, (p, content, mtime) in files.items():
            p.write_text(content, encoding="utf-8")
            os.utime(p, (mtime, mtime))

        # 다운로드 출처 메타데이터(kMDItemWhereFroms) 기록
        has_xattr = (
            _set_where_froms(files["q7"][0], ["https://files.slack.com/files-pri/T1/vendor_quote_2027.txt?token=xoxb-secret"])
            and _set_where_froms(files["q8"][0], ["https://www.hometax.go.kr/websquare/download"])
            and _set_where_froms(files["q9"][0], ["https://github.com/org/repo/releases/download/v1/spec.md"])
            and _set_where_froms(files["q10"][0], ["https://www.figma.com/file/abc/wireframe"])
        )

        # 20개 실제 회상 질문 세트 (초성·오타·외래어 발음·약어·기간+종류·본문 구절·다운로드 출처·복합 조건)
        raw_questions = [
            ("ㄱㅈㅅ", [files["q1"][0]], "name_choseong"),
            ("계악서", [files["q2"][0]], "name_typo"),
            ("인보이스", [files["q3"][0]], "real"),
            ("엠티에이", [files["q4"][0]], "real"),
            ("오늘 엑셀", [files["q5"][0]], "kind_time"),
            ("오늘 회의록", [files["q6"][0]], "combo"),
            ('"법인세 신고" 들어간 문서', [files["q1"][0]], "content_phrase"),
            ('"세액공제" 포함 문서', [files["q8"][0]], "content_phrase"),
            ('"분산 큐" 문서', [files["q9"][0]], "content_phrase"),
            ('"출시 일정 확정"', [files["q6"][0]], "content_phrase"),
            ("부가세", [files["q5"][0]], "name_part"),
            ("주간점검", [files["q6"][0]], "name_part"),
            ("협약서", [files["q4"][0]], "name_part"),
            ("최근 계약서", [files["q2"][0]], "real"),
            ("디자인 시스템 납품 들어간 파일", [files["q7"][0]], "content_words"),
            ("물질 이전 협약 들어간 문서", [files["q4"][0]], "content_words"),
        ]
        if has_xattr:
            raw_questions.extend([
                ("슬랙 견적", [files["q7"][0]], "real"),
                ("홈택스", [files["q8"][0]], "real"),
                ("깃허브", [files["q9"][0]], "real"),
                ("피그마", [files["q10"][0]], "real"),
            ])
        else:
            raw_questions.extend([
                ("vendor quote", [files["q7"][0]], "name_part"),
                ("statement", [files["q8"][0]], "name_part"),
                ("architecture", [files["q9"][0]], "name_part"),
                ("wireframe", [files["q10"][0]], "name_part"),
            ])

        roots = [self.dl, self.docs, self.desk]
        config.update(str(self.ro), find_roots=[str(r) for r in roots])
        questions = [
            {"id": f"q{i:04d}", "type": qtype, "query": qtext,
             "answers": [str(a) for a in ans], "target": str(ans[0]), "created": created_iso}
            for i, (qtext, ans, qtype) in enumerate(raw_questions, 1)
        ]

        # created 시각 고정 평가용 searcher
        def ro_search(query: str, now=None):
            res = find.search(query, roots=roots, now=1_800_000_000.0, limit=10, spotlight=False, home=str(self.ro))
            return [item["path"] for row in res["results"] for item in (row, *row.get("siblings", []))]
        ro_search.dated = True

        # Spotlight 이름 검색 대조군(mdfind가 임시 폴더 색인 전일 때도 동일하게 이름 매칭 대조군과 비교)
        def baseline_search(query: str):
            md = [p for p in findeval.mdfind_name(query) if any(p.resolve().is_relative_to(r) for r in roots)]
            return md or findeval.scan_name(query, roots)

        ro_eval = findeval.run(ro_search, questions, k=3, roots=roots)
        base_eval = findeval.run(baseline_search, questions, k=3, roots=roots)

        f1_hit3 = ro_eval["total"]["hit_rate"]
        base_hit3 = base_eval["total"]["hit_rate"]
        f2_margin = f1_hit3 - base_hit3
        print(f"\n[PR1 Metrics] F1 hit@3={f1_hit3:.1%} | Spotlight={base_hit3:.1%} | F2 margin=+{f2_margin*100:.1f}%p")

        self.assertEqual(ro_eval["total"]["unsafe_results"], 0)
        self.assertGreaterEqual(f1_hit3, 0.85, f"F1 failed: hit@3={f1_hit3:.1%} < 85%")
        self.assertGreaterEqual(f2_margin, 0.15, f"F2 failed: ro({f1_hit3:.1%}) - spotlight({base_hit3:.1%}) = {f2_margin:.1%} < +15%p")

    def test_metric_E3_moment_engine_ab_mrr_gain_and_auto_disable_gate(self) -> None:
        """E3: 엔진 켬/끔 A/B MRR +0.05 이상, 기준 미달 시 순위 신호 자동 차단."""
        work = self.docs / "클라이언트_정산"
        archive = self.docs / "옛날보관"
        scratch = self.dl / "임시"
        for d in (work, archive, scratch):
            d.mkdir(parents=True)

        # 같은 이름 계열 후보가 여러 폴더에 흩어져 있고, 옛날보관/임시 폴더 파일의 수정일이 살짝 더 최신인 혼잡 상황
        topics = ["견적서", "정산내역", "계약안", "발주서", "검수보고서"]
        questions = []
        for idx, topic in enumerate(topics, 1):
            w_file = work / f"{topic}_2027.txt"
            a_file = archive / f"{topic}_백업.txt"
            s_file = scratch / f"{topic}_임시.txt"
            for p, mtime in ((w_file, 1_790_000_000 + idx), (a_file, 1_790_000_500 + idx), (s_file, 1_790_001_000 + idx)):
                p.write_text(f"{topic} 본문", encoding="utf-8")
                os.utime(p, (mtime, mtime))
            questions.append({
                "id": f"q{idx:04d}", "type": "ambiguous", "query": topic,
                "answers": [str(w_file)], "target": str(w_file), "created": "2027-01-15T12:00:00+09:00",
            })

        roots = [self.dl, self.docs, self.desk]
        config.update(str(self.ro), find_roots=[str(r) for r in roots])

        # 때 찾기 엔진 동의 + 사용자가 평소에 `클라이언트_정산` 폴더를 반복 선택·저장한 기록(3일 이상 에피소드 승격)
        moment.answer(True, str(self.ro), str(self.base / "logs"))
        for day in range(4):
            ts = 1_795_000_000 + day * 86400
            profile.observe("ext_home", ".txt", work, home=str(self.ro), now=ts)
            profile.observe("pick_folder", ".txt", work, home=str(self.ro), now=ts)

        ab = findeval.ab_engine(questions, roots=roots, home=str(self.ro), k=3, spotlight=False)
        print(f"\n[PR1 Metrics] E3 MRR_on={ab['mrr_on']:.3f} | MRR_off={ab['mrr_off']:.3f} | delta=+{ab['delta_mrr']:.3f}")
        self.assertGreaterEqual(
            ab["delta_mrr"], 0.05,
            f"E3 failed: MRR on={ab['mrr_on']:.3f}, off={ab['mrr_off']:.3f}, delta={ab['delta_mrr']:.3f} < +0.05",
        )
        self.assertTrue(ab["keep_engine"])

        # 만약 A/B 이득이 +0.05 미만이면 게이트가 엔진 순위 신호를 자동으로 끈다
        self.assertFalse(find.apply_engine_gate(0.02, home=str(self.ro)))
        res_gated = find.search("견적서", roots=roots, spotlight=False, home=str(self.ro))
        self.assertNotIn("자주 쓰는 폴더", res_gated["results"][0]["reasons"])

    @unittest.skipUnless(
        sys.platform == "darwin" and shutil.which("swift") and shutil.which("swiftc"), "macOS Swift/Vision 필요"
    )
    def test_metric_F4_image_content_top5_and_similar_image_pairing(self) -> None:
        """F4: 라벨 이미지 묶음 내용 질문 상위 5 정답률 >= 70% + 비슷한 이미지 특징점 묶기."""
        photos = self.docs / "Photos"
        photos.mkdir()
        self.assertTrue(_render_labeled_images(photos))
        self.assertTrue(ocr.available(home=str(self.ro)))

        roots = [photos]
        config.update(str(self.ro), find_roots=[str(photos)])

        # 파일명(IMG_9001~9007.png)에는 아무 단서가 없는 상태에서 내용만으로 검색
        image_queries = [
            ("하늘 사진", {str(photos / "IMG_9001.png"), str(photos / "IMG_9002.png")}),
            ("영수증 사진", {str(photos / "IMG_9003.png")}),
            ("아메리카노 사진", {str(photos / "IMG_9003.png")}),
            ("차트 이미지", {str(photos / "IMG_9004.png")}),
            ("Revenue 이미지", {str(photos / "IMG_9004.png")}),
            ("git status 스크린샷", {str(photos / "IMG_9005.png")}),
            ("산 풍경 사진", {str(photos / "IMG_9006.png")}),
            ("런칭 체크리스트 사진", {str(photos / "IMG_9007.png")}),
        ]
        hits = 0
        sky_result = None
        for q, expected in image_queries:
            res = find.search(q, roots=roots, limit=5, spotlight=False, home=str(self.ro))
            if q == "하늘 사진":
                sky_result = res
            returned = {
                str(Path(item["path"]).resolve())
                for row in res["results"][:5]
                for item in (row, *row.get("siblings", []))
            }
            if returned & {str(Path(p).resolve()) for p in expected}:
                hits += 1

        f4_rate = hits / len(image_queries)
        print(f"\n[PR1 Metrics] F4 image hit@5={f4_rate:.1%} ({hits}/{len(image_queries)})")
        self.assertGreaterEqual(f4_rate, 0.70, f"F4 failed: top-5 image hit rate {f4_rate:.1%} < 70%")

        # 비슷한 사진(IMG_9001 ↔ IMG_9002)이 특징점 유사도로 siblings에 함께 묶이는지 확인
        self.assertIsNotNone(sky_result)
        self.assertTrue(sky_result["results"])
        top_sky = sky_result["results"][0]
        sib_names = {Path(s["path"]).name for s in top_sky.get("siblings", [])}
        pair = {"IMG_9001.png", "IMG_9002.png"}
        self.assertIn(Path(top_sky["path"]).name, pair)
        self.assertEqual({Path(top_sky["path"]).name} | (sib_names & pair), pair)

    def test_metric_F3_session_reformulation_tracking_and_coviewed_context(self) -> None:
        """F3: 세션 내 검색어 재수정 비율(<=25%) 계측 + 하위 폴더 0글자 후보·이때 같이 본 파일 묶기."""
        sub = self.docs / "기획안"
        sub.mkdir()
        a = sub / "제품로드맵.md"
        b = sub / "예산시트.csv"
        c = self.dl / "참고논문.pdf"
        t_pair = time.time() - 120
        a.write_text("1분기 목표", encoding="utf-8")
        b.write_text("항목,예산\n서버,500", encoding="utf-8")
        c.write_text("오래전 단독 파일", encoding="utf-8")
        os.utime(a, (t_pair, t_pair))
        os.utime(b, (t_pair + 45, t_pair + 45))  # 45초 차이: 이때 같이 본 파일
        os.utime(c, (t_pair - 86400 * 5, t_pair - 86400 * 5))

        roots = [self.dl, self.docs]
        config.update(str(self.ro), find_roots=[str(r) for r in roots])
        moment.answer(True, str(self.ro), str(self.base / "logs"))

        sess = findui.FindSession(home=str(self.ro), spotlight=False, opener=lambda args: True)
        # 1) 0글자 recent_files가 하위 폴더(Documents/기획안) 안의 최근 파일도 찾고 절대 경로는 숨긴다
        rec = sess.recent_files(3)
        rec_names = [it["name"] for it in rec]
        self.assertIn("예산시트.csv", rec_names)
        self.assertIn("제품로드맵.md", rec_names)
        self.assertNotIn(str(self.base), json.dumps(rec, ensure_ascii=False))

        # 2) '제품로드맵 파일 찾아줘' 검색 시 같은 시간대에 함께 본 '예산시트.csv'가 siblings('이때 같이 본 파일')로 붙는다
        res = sess.search("제품로드맵 파일 찾아줘", wide=True)
        self.assertTrue(res["ok"])
        sibs = res["items"][0].get("siblings", [])
        self.assertIn("예산시트.csv", [s["name"] for s in sibs])
        self.assertTrue(sess.open(1)["ok"])  # 1번 검색 만에 바로 열기 성공(고쳐 친 횟수 0)

        # 세션 지표 확인 (질문 문장 원문·파일 본문 미저장, 3회 이상 재수정 비율 <= 25%)
        metrics = findsignals.session_metrics(str(self.ro))
        self.assertGreaterEqual(metrics["sessions"], 1)
        self.assertEqual(metrics["retyped_3plus"], 0)
        self.assertLessEqual(metrics["retyped_3plus_rate"], 0.25)
        self.assertTrue(metrics["pass_F3"])
        events_raw = (self.ro / "find-signals" / "events.json").read_text(encoding="utf-8")
        self.assertNotIn("제품로드맵 파일 찾아줘", events_raw)
        self.assertNotIn("1분기 목표", events_raw)

    def test_free_mini_edition_opens_ux_v3_find_and_memo_safely(self) -> None:
        """무료(mini) 에디션에서도 UX v3 찾기·메모·마스킹 복사가 열리고 비밀 파일은 제외된다."""
        (self.docs / "회의메모.txt").write_text("안건 요약 · 토큰 sk-1234567890abcdefghijklmnop", encoding="utf-8")
        (self.docs / "id_rsa").write_text("PRIVATE KEY", encoding="utf-8")
        config.update(str(self.ro), find_roots=[str(self.docs)])

        rt = pet.PetRuntime(home=str(self.ro), log_dir=str(self.ro / "logs"), map_path=str(self.ro / "map.json"), edition="mini")
        rt.finder.spotlight = False
        srv = pet.start_server(rt)
        self.addCleanup(srv.server_close)
        self.addCleanup(srv.shutdown)
        base_url = f"http://127.0.0.1:{srv.server_address[1]}"

        def post(path: str, body: dict):
            req = Request(
                f"{base_url}{path}",
                data=json.dumps(body).encode("utf-8"),
                headers={"X-Ro-Token": rt.token, "Content-Type": "application/json"},
                method="POST",
            )
            return json.loads(urlopen(req, timeout=5).read())

        found = post("/api/find", {"question": "회의메모", "wide": True})
        self.assertTrue(found["ok"])
        names = [it["name"] for it in found["items"]]
        self.assertEqual(names, ["회의메모.txt"])
        self.assertNotIn("id_rsa", names)

        copied = post("/api/find/copy", {"ranks": [1], "notes": ["메모 ghp_1234567890abcdefghijklmnopqrstuv"]})
        self.assertTrue(copied["ok"])
        self.assertNotIn("ghp_1234567890", copied["text"])

        cap = post("/api/capture", {"kind": "text", "name": "메모", "text": "우유 사기", "size": 5})
        self.assertTrue(cap["ok"])
        self.assertTrue(post("/api/capture_undo", {"id": cap["id"]})["ok"])

        # Pro 전용 엔드포인트(/api/stage)는 무료 에디션에서 닫혀 있다
        req_pro = Request(
            f"{base_url}/api/stage",
            data=b"{}",
            headers={"X-Ro-Token": rt.token, "Content-Type": "application/json"},
            method="POST",
        )
        with self.assertRaises(HTTPError) as ctx:
            urlopen(req_pro, timeout=3)
        self.assertEqual(ctx.exception.code, 403)


if __name__ == "__main__":
    unittest.main()
