#!/usr/bin/env python3
"""ro.bot 실시간 비즈니스 허브 CLI 리포트 & 로컬 미리보기 도구.

사용 예:
  python3 scripts/hub_report.py --demo --format md
  python3 scripts/hub_report.py --demo --render-html /tmp/ro-hub-preview.html
  RO_HUB_TOKEN=... python3 scripts/hub_report.py --url https://license.getropet.com --days 14
"""
from __future__ import annotations

import argparse
import json
import os
import shutil
import ssl
import subprocess
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
HUB_UI = ROOT / "issuer" / "hub_ui.js"


def make_demo_summary(days: int = 14) -> dict:
    """실제 배포 전 UI·지표 구조 확인용 샘플 요약(실데이터와 절대 섞지 않음)."""
    today = datetime(2026, 12, 21, 6, 30, tzinfo=timezone.utc)
    daily = []
    landings = [34, 42, 39, 55, 68, 84, 79, 92, 118, 134, 126, 149, 162, 178]
    dmgs = [4, 6, 5, 8, 11, 15, 13, 17, 23, 27, 24, 31, 35, 41]
    buys = [0, 1, 0, 1, 2, 2, 1, 3, 4, 5, 3, 5, 6, 7]
    paids = [0, 0, 0, 1, 1, 1, 0, 2, 2, 3, 2, 3, 3, 4]
    surveys = [1, 2, 2, 3, 4, 5, 4, 6, 7, 8, 6, 9, 10, 11]

    span = min(days if days > 0 else 14, len(landings))
    start = len(landings) - span
    for idx in range(start, len(landings)):
        day_str = (today - timedelta(days=len(landings) - 1 - idx)).strftime("%Y-%m-%d")
        daily.append({
            "day": day_str,
            "landing_view": landings[idx],
            "dmg_click": dmgs[idx],
            "buy_click": buys[idx],
            "order_paid": paids[idx],
            "order_refunded": 1 if idx == len(landings) - 5 else 0,
            "subscription_canceled": 0,
            "survey_responses": surveys[idx],
        })

    total_land = sum(d["landing_view"] for d in daily)
    total_dmg = sum(d["dmg_click"] for d in daily)
    total_buy = sum(d["buy_click"] for d in daily)
    total_paid = sum(d["order_paid"] for d in daily)
    total_refund = sum(d["order_refunded"] for d in daily)
    gross_cents = total_paid * 499
    refund_cents = total_refund * 499

    return {
        "generated_at": today.isoformat().replace("+00:00", "Z"),
        "period_days": days,
        "cutoff_day": daily[0]["day"],
        "storage": "d1:ro-hub + d1:ro-survey",
        "privacy": {"pii_stored": 0, "cookies": 0, "local_first": True},
        "kpis": {
            "landing_view": total_land,
            "dmg_click": total_dmg,
            "dmg_rate": round(total_dmg / total_land * 100, 1) if total_land else 0.0,
            "pet_interactions": 0,
            "buy_clicks": total_buy,
            "orders_paid": total_paid,
            "checkout_rate": round(total_paid / total_buy * 100, 1) if total_buy else 0.0,
            "net_cents": max(0, gross_cents - refund_cents),
            "currency": "USD",
            "survey_answered": 78,
            "survey_completion_rate": 64.5,
        },
        "lang": {
            "en": {"landing_view": int(total_land * 0.65), "dmg_click": int(total_dmg * 0.62)},
            "ko": {"landing_view": total_land - int(total_land * 0.65), "dmg_click": total_dmg - int(total_dmg * 0.62)},
        },
        "hooks": [
            {"hook": "tact", "landing_view": 410, "dmg_click": 106, "interactions": 0, "dmg_rate": 25.9},
            {"hook": "form", "landing_view": 325, "dmg_click": 61, "interactions": 0, "dmg_rate": 18.8},
            {"hook": "motion", "landing_view": 248, "dmg_click": 38, "interactions": 0, "dmg_rate": 15.3},
            {"hook": "face", "landing_view": 189, "dmg_click": 26, "interactions": 0, "dmg_rate": 13.8},
            {"hook": "none", "landing_view": 188, "dmg_click": 29, "interactions": 0, "dmg_rate": 15.4},
        ],
        "top_hook": {"hook": "tact", "dmg_rate": 25.9, "dmg_click": 106, "landing_view": 410},
        "study": {
            "total_judgments": 0,
            "mac_share": 0.0,
            "avg_reaction_ms": 0,
            "axes": {
                "form": {"wins": 0, "total": 0, "win_rate": 0.0},
                "motion": {"wins": 0, "total": 0, "win_rate": 0.0},
                "tact": {"wins": 0, "total": 0, "win_rate": 0.0},
                "face": {"wins": 0, "total": 0, "win_rate": 0.0},
            },
            "top_axis": None,
        },
        "commerce": {
            "buy_clicks": total_buy,
            "buy_by_plan": {"winter": total_buy},
            "orders_paid": total_paid,
            "paid_by_plan": {"winter": total_paid},
            "gross_cents": gross_cents,
            "refunds": total_refund,
            "refund_cents": refund_cents,
            "net_cents": max(0, gross_cents - refund_cents),
            "cancellations": 0,
            "costume_fetches": 42,
            "currency": "USD",
            "checkout_conversion_rate": round(total_paid / total_buy * 100, 1) if total_buy else 0.0,
        },
        "survey": {
            "answered": 78,
            "dismissed": 43,
            "avg_latency_ms": 2380,
            "by_question": {
                "Q01": {"question_id": "Q01", "answered": 26, "dismissed": 8, "choices": {"keep_tact": 13, "keep_form": 7, "keep_motion": 4, "keep_face": 2}},
                "Q02": {"question_id": "Q02", "answered": 20, "dismissed": 6, "choices": {"tact_delight": 15, "tact_neutral": 4, "tact_annoy": 1}},
                "Q11": {"question_id": "Q11", "answered": 18, "dismissed": 7, "choices": {"next_reactions": 9, "next_cosmetic": 5, "next_motions": 3, "next_perch": 1}},
                "Q19": {"question_id": "Q19", "answered": 14, "dismissed": 4, "choices": {"d7_grow": 9, "d7_fade": 4, "d7_churn": 1}},
            },
            "quotes": [
                {"day": daily[-1]["day"], "question_id": "Q06", "display_mode": "desktop", "days_since_install": 6, "quote": "비밀번호 칠 때 눈 꼭 감는 거 보고 피식함"},
                {"day": daily[-2]["day"], "question_id": "Q13", "display_mode": "menubar", "days_since_install": 7, "quote": "눈치 빠른 책상 위 돌멩이"},
            ],
        },
        "daily": daily,
    }


def _ssl_context() -> ssl.SSLContext:
    paths = ssl.get_default_verify_paths()
    if paths.cafile or paths.capath:
        return ssl.create_default_context()
    for candidate in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt"):
        if Path(candidate).is_file():
            return ssl.create_default_context(cafile=candidate)
    return ssl.create_default_context()


def fetch_live_summary(base_url: str, token: str, days: str) -> dict:
    url = f"{base_url.rstrip('/')}/hub/api/summary?days={days}"
    req = urllib.request.Request(
        url,
        headers={
            "Authorization": f"Bearer {token}",
            "Accept": "application/json",
            "User-Agent": "ro-hub-cli/1.0",
        },
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=15, context=_ssl_context()) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        raise SystemExit(f"허브 조회 실패 (HTTP {e.code}): {e.read().decode('utf-8', 'replace')}") from e
    except urllib.error.URLError as e:
        raise SystemExit(f"허브 연결 실패: {e.reason}") from e


def render_markdown(summary: dict) -> str:
    k = summary["kpis"]
    c = summary["commerce"]
    sv = summary["survey"]
    lang = summary.get("lang") or {}
    en_v = (lang.get("en") or {}).get("landing_view", 0)
    ko_v = (lang.get("ko") or {}).get("landing_view", 0)
    top_h = summary.get("top_hook")
    net_usd = f"${k['net_cents'] / 100:,.2f}"
    lines = [
        f"# ro.bot 비즈니스 허브 요약 ({summary['cutoff_day']}~ / {summary['storage']})",
        "",
        "## 1. 핵심 KPI",
        f"- 랜딩 방문: **{k['landing_view']:,}** (EN {en_v:,} · KO {ko_v:,})",
        f"- DMG 다운로드 클릭: **{k['dmg_click']:,}** (**{k['dmg_rate']}%**)",
        f"- 옷장 결제창 → 완료: **{k['orders_paid']:,} / {k['buy_clicks']:,}** (**{k['checkout_rate']}%**) · 순매출 **{net_usd}** (환불 {c['refunds']})",
        f"- 인앱 말풍선 설문: **{sv['answered']:,}건** (완료율 **{k['survey_completion_rate']}%**)",
        "",
        "## 2. 유입 훅별 전환 퍼널",
        f"- 1위 훅: **{top_h['hook']} ({top_h['dmg_rate']}%)**" if top_h else "- 1위 훅: 데이터 대기 중",
        "| 훅 | 방문 | DMG 클릭 | 전환율 |",
        "|---|---:|---:|---:|",
    ]
    for h in sorted(summary["hooks"], key=lambda x: (-x["dmg_rate"], -x["landing_view"])):
        lines.append(f"| {h['hook']} | {h['landing_view']:,} | {h['dmg_click']:,} | {h['dmg_rate']}% |")
    if sv.get("quotes"):
        lines += ["", "## 3. 최근 고객 원문 (마스킹 적용)"]
        for q in sv["quotes"][:5]:
            lines.append(f"- `{q['question_id']}` (Day {q['days_since_install']}, {q.get('display_mode', 'desktop')}): \"{q['quote']}\"")
    return "\n".join(lines) + "\n"


def render_html_file(summary: dict, output_path: Path) -> None:
    if not shutil.which("node"):
        raise SystemExit("HTML 미리보기 생성에는 node가 필요합니다.")
    script = (
        "const { renderHubHtml } = await import(process.argv[1]);"
        "const data = JSON.parse(process.argv[2]);"
        "process.stdout.write(renderHubHtml(data, { mode: 'preview' }));"
    )
    res = subprocess.run(
        ["node", "--input-type=module", "-e", script, HUB_UI.as_uri(), json.dumps(summary, ensure_ascii=False)],
        capture_output=True,
        text=True,
        timeout=15,
    )
    if res.returncode != 0:
        raise SystemExit(f"HTML 렌더링 실패: {res.stderr}")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(res.stdout, encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description="ro.bot 실시간 비즈니스 허브 리포트/미리보기")
    parser.add_argument("--demo", action="store_true", help="샘플 데이터로 리포트/미리보기 생성")
    parser.add_argument("--url", default="", help="실제 Worker 주소 (예: https://license.getropet.com)")
    parser.add_argument("--token-env", default="RO_HUB_TOKEN", help="Bearer 토큰이 들어있는 환경변수 이름")
    parser.add_argument("--days", default="14", help="조회 기간 (7|14|30|all)")
    parser.add_argument("--format", choices=["md", "json"], default="md", help="표준출력 형식")
    parser.add_argument("--render-html", default="", help="단일 HTML 파일로 저장할 경로")
    args = parser.parse_args()

    if args.demo:
        days_int = 0 if args.days == "all" else int(args.days)
        summary = make_demo_summary(days_int)
    elif args.url:
        token = os.environ.get(args.token_env, "").strip()
        if not token:
            raise SystemExit(f"환경변수 {args.token_env}에 HUB_ADMIN_TOKEN을 설정해 주세요.")
        summary = fetch_live_summary(args.url, token, args.days)
    else:
        parser.error("--demo 또는 --url 중 하나를 지정해 주세요.")

    if args.render_html:
        out = Path(args.render_html)
        render_html_file(summary, out)
        print(f"HTML 저장 완료: {out}")
        return 0

    if args.format == "json":
        print(json.dumps(summary, ensure_ascii=False, indent=2))
    else:
        print(render_markdown(summary))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
