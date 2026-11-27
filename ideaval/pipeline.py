"""The four stages: market -> spec -> landing -> report. Each reads/writes files
in projects/<slug>/ so any stage can be re-run or hand-edited in between."""

from __future__ import annotations

import csv
import json
import re
import unicodedata
from collections import Counter
from datetime import datetime
from pathlib import Path

from . import landing, llm, prompts, scoring, stats

ROOT = Path(__file__).resolve().parent.parent / "projects"

F_IDEA = "idea.json"
F_REPORT = "01_market_report.md"
F_SCORE = "01_scorecard.json"
F_SPEC = "02_mvp_spec.md"
F_COPY = "03_landing_copy.json"
F_RESULT = "04_feedback_report.md"
F_WEIGHTS = "weights.json"
D_EVIDENCE = "00_evidence"
MAX_EVIDENCE_CHARS = 200_000


def slugify(text: str) -> str:
    text = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    text = text.encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:48] or "idea"


class Project:
    def __init__(self, slug: str):
        self.slug = slug
        self.dir = ROOT / slug

    @classmethod
    def create(cls, idea: str, goal: str, market: str, lang: str, name: str | None,
               contact: str = "") -> "Project":
        p = cls(slugify(name or idea))
        p.dir.mkdir(parents=True, exist_ok=True)
        p.write_json(F_IDEA, {"idea": idea, "goal": goal, "market": market, "lang": lang, "contact": contact,
                              "created": datetime.now().isoformat(timespec="seconds")})
        if not p.path(F_WEIGHTS).exists():
            p.write_json(F_WEIGHTS, scoring.DEFAULT_WEIGHTS[goal])
        return p

    @classmethod
    def load(cls, slug: str) -> "Project":
        p = cls(slug)
        if not (p.dir / F_IDEA).exists():
            raise SystemExit(f"Không tìm thấy project '{slug}'. Xem danh sách: python -m ideaval list")
        return p

    def path(self, name: str) -> Path:
        return self.dir / name

    def read(self, name: str) -> str:
        path = self.path(name)
        if not path.exists():
            raise SystemExit(f"Thiếu {name}. Hãy chạy bước trước đó.")
        return path.read_text(encoding="utf-8")

    def read_json(self, name: str) -> dict:
        return json.loads(self.read(name))

    def write(self, name: str, text: str) -> Path:
        path = self.path(name)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
        return path

    def write_json(self, name: str, data: dict) -> Path:
        return self.write(name, json.dumps(data, ensure_ascii=False, indent=2))

    @property
    def meta(self) -> dict:
        return self.read_json(F_IDEA)

    @property
    def round(self) -> int:
        return int(self.meta.get("round", 1))

    def update_meta(self, **kw) -> None:
        self.write_json(F_IDEA, {**self.meta, **kw})

    def weights(self) -> dict:
        if self.path(F_WEIGHTS).exists():
            return self.read_json(F_WEIGHTS)
        return scoring.DEFAULT_WEIGHTS[self.meta["goal"]]

    def add_evidence(self, files: list[str]) -> None:
        d = self.path(D_EVIDENCE)
        d.mkdir(exist_ok=True)
        for f in files:
            src = Path(f)
            if not src.is_file():
                raise SystemExit(f"Không tìm thấy file bằng chứng: {f}")
            try:
                text = src.read_text(encoding="utf-8")
            except UnicodeDecodeError:
                raise SystemExit(f"{f}: chỉ hỗ trợ file văn bản UTF-8 (.txt, .md, .csv).")
            (d / src.name).write_text(text, encoding="utf-8")
            print(f"  + bằng chứng: {src.name} ({len(text):,} ký tự)")

    def evidence_docs(self) -> str:
        d = self.path(D_EVIDENCE)
        if not d.exists():
            return ""
        docs = [f'<document name="{f.name}">\n{f.read_text(encoding="utf-8")}\n</document>'
                for f in sorted(d.iterdir()) if f.is_file()]
        text = "\n\n".join(docs)
        if len(text) > MAX_EVIDENCE_CHARS:
            raise SystemExit(f"Bằng chứng nạp vào quá dài ({len(text):,} > {MAX_EVIDENCE_CHARS:,} ký tự). "
                             f"Hãy lọc bớt hoặc tóm tắt các file trong {d}.")
        return text

    def system(self) -> str:
        m = self.meta
        return prompts.system(m["goal"], m["lang"])


def _done(label: str, path: Path, usage: llm.Usage | None = None) -> None:
    print(f"  ✓ {label}: {path}")
    if usage and not llm.is_mock():
        print(f"    ({usage})")


# ---------------------------------------------------------------- stage 1

def stage_market(p: Project, searches: int = 15) -> dict:
    m = p.meta
    print("[1/3] Phân tích thị trường (web search, có thể mất vài phút)...")
    market_line = f"\nThị trường ưu tiên: {m['market']}\n" if m["market"] else "\n"
    docs = p.evidence_docs()
    if docs:
        print(f"      kèm {sum(1 for f in p.path(D_EVIDENCE).iterdir() if f.is_file())} file bằng chứng bạn nạp vào")
    evidence_block = prompts.EVIDENCE_BLOCK.format(docs=docs) if docs else ""
    res = llm.call(
        p.system(),
        prompts.RESEARCH_PROMPT.format(idea=m["idea"], market_line=market_line, evidence_block=evidence_block),
        web_search=searches, effort="high", mock_key="research",
    )
    report = res.text
    if res.sources:
        report += "\n\n## Nguồn đã tham khảo\n" + "\n".join(
            f"- [{s['title']}]({s['url']})" for s in res.sources)
    _done("Báo cáo thị trường", p.write(F_REPORT, report), res.usage)

    print("      Chấm điểm nhu cầu...")
    score = llm.call(
        p.system(),
        prompts.SCORECARD_PROMPT.format(idea=m["idea"], report=report),
        schema=prompts.SCORECARD_SCHEMA, effort="high", max_tokens=16000, mock_key="scorecard",
    )
    card = score.json()
    card.update(scoring.compute(card["criteria"], p.weights()))
    _done("Scorecard", p.write_json(F_SCORE, card), score.usage)
    print_scorecard(card)
    return card


def print_scorecard(card: dict) -> None:
    print("\n" + scoring.table(card))
    print(f"\n  Điểm nhu cầu: {card['demand_score']}/100 · độ tin cậy {card['confidence']:.0%}"
          f" → {scoring.VERDICT_LABEL[card['verdict']]}")
    print(f"  {card['verdict_reason']}")
    print(f"  {card['one_line_summary']}")
    if card["verdict"] in ("pivot", "kill") and card.get("pivot_suggestion"):
        print(f"  Gợi ý pivot: {card['pivot_suggestion']}")
    print()


def rescore(p: Project) -> dict:
    """Recompute score/verdict from the saved ratings + weights.json (no API call)."""
    card = p.read_json(F_SCORE)
    card.update(scoring.compute(card["criteria"], p.weights()))
    p.write_json(F_SCORE, card)
    print_scorecard(card)
    return card


# ---------------------------------------------------------------- stage 2

def stage_spec(p: Project, weeks: int = 2) -> None:
    print("[2/3] Viết spec MVP...")
    res = llm.call(
        p.system(),
        prompts.SPEC_PROMPT.format(
            idea=p.meta["idea"], scorecard=p.read(F_SCORE), report=p.read(F_REPORT), weeks=weeks),
        effort="high", mock_key="spec",
    )
    _done("Spec MVP", p.write(F_SPEC, res.text), res.usage)


# ---------------------------------------------------------------- stage 3

def stage_landing(p: Project, endpoint: str = "") -> None:
    print("[3/3] Dựng landing page...")
    contact = p.meta.get("contact", "")
    if not contact:
        print(f"    ⚠ Chưa có email liên hệ cho mục quyền riêng tư. Thêm bằng: landing {p.slug} --contact ban@email.com")
    if p.path(F_COPY).exists():
        copy = p.read_json(F_COPY)  # keep hand edits; delete the file to regenerate
        print(f"    dùng lại {F_COPY} có sẵn (xoá file này nếu muốn viết lại nội dung)")
        usage = None
    else:
        res = llm.call(
            p.system(),
            prompts.LANDING_PROMPT.format(spec=p.read(F_SPEC), scorecard=p.read(F_SCORE), lang=p.meta["lang"]),
            schema=prompts.LANDING_SCHEMA, effort="medium", max_tokens=16000, mock_key="landing",
        )
        copy = res.json()
        p.write_json(F_COPY, copy)
        usage = res.usage
    html = landing.render(copy, p.slug, endpoint, contact)
    _done("Landing page", p.write("landing/index.html", html), usage)


# ---------------------------------------------------------------- stage 4

METRIC_LABELS = {
    "signup_rate_pct": "Tỉ lệ để lại email",
    "pricing_click_rate_pct": "Tỉ lệ bấm chọn gói giá",
    "paid_intent_rate_pct": "Tỉ lệ giữ chỗ gói trả phí",
    "scroll_rate_pct": "Tỉ lệ đọc tới 75% trang",
}
JUDGE_LABELS = {"pass": "✅ Đạt", "fail": "✕ Không đạt", "unclear": "? Chưa rõ", "no_data": "– Chưa có dữ liệu"}
MIN_VISITORS = 30


def _read_jsonl(path: Path) -> list[dict]:
    rows = []
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                pass
    return rows


def metrics_for(data_dir: Path) -> dict:
    """All landing-page numbers for one round, from the files the server wrote."""
    events = _read_jsonl(data_dir / "events.jsonl")
    signups = []
    if (data_dir / "signups.csv").exists():
        with open(data_dir / "signups.csv", encoding="utf-8") as f:
            signups = list(csv.DictReader(f))

    # First page view per visitor fixes their source and headline variant.
    first_view: dict[str, dict] = {}
    for e in events:
        if e.get("event") == "page_view" and e.get("vid"):
            first_view.setdefault(e["vid"], e)
    n = len(first_view)

    first_signup: dict[str, dict] = {}
    for s in signups:
        first_signup.setdefault(s["email"], s)
    paid = [s for s in first_signup.values() if s.get("tier")]
    pricing_vids = {e.get("vid") for e in events if e.get("event") == "pricing_click"}
    scroll_vids = {e.get("vid") for e in events if e.get("event") == "scroll_75"}

    def pct(a, b):
        return round(100 * a / b, 1) if b else 0.0

    counts = {
        "signup_rate_pct": len(first_signup),
        "pricing_click_rate_pct": len(pricing_vids),
        "paid_intent_rate_pct": len(paid),
        "scroll_rate_pct": len(scroll_vids),
    }

    def group_key(row: dict, field: str) -> str:
        if row.get(field):
            return row[field]
        return (first_view.get(row.get("vid") or "") or {}).get(field) or ("direct" if field == "source" else "?")

    def breakdown(field: str) -> dict:
        vis = Counter(group_key(v, field) for v in first_view.values())
        sig = Counter(group_key(s, field) for s in first_signup.values())
        pri = Counter(group_key({"vid": v}, field) for v in pricing_vids if v in first_view)
        return {g: {"visitors": vis[g], "signups": sig.get(g, 0), "rate_pct": pct(sig.get(g, 0), vis[g]),
                    "ci95": stats.wilson(sig.get(g, 0), vis[g]),
                    "pricing_clickers": pri.get(g, 0), "pricing_rate_pct": pct(pri.get(g, 0), vis[g])}
                for g in sorted(vis, key=lambda g: (-vis[g], g))}

    variants = breakdown("variant")
    ab = None
    if len([v for v in variants.values() if v["visitors"]]) >= 2:
        ranked = sorted(variants.items(), key=lambda kv: -kv[1]["rate_pct"])
        (best, b), (second, s2) = ranked[0], ranked[1]
        ab = {"leader": best, "runner_up": second,
              "p_value": stats.two_proportion_p(b["signups"], b["visitors"], s2["signups"], s2["visitors"])}

    rejected = Counter(r.get("reason", "?") for r in _read_jsonl(data_dir / "rejected.jsonl"))
    return {
        "unique_visitors": n,
        "page_views": sum(1 for e in events if e.get("event") == "page_view"),
        "counts": counts,
        **{k: pct(v, n) for k, v in counts.items()},
        "ci95": {k: stats.wilson(v, n) for k, v in counts.items()},
        "unique_signups": len(first_signup),
        "pricing_clicks_by_tier": dict(Counter(e.get("tier") for e in events if e.get("event") == "pricing_click")),
        "paid_intent_signups_by_tier": dict(Counter(s["tier"] for s in paid)),
        "by_source": breakdown("source"),
        "by_variant": variants,
        "ab_test": ab,
        "survey_answers": dict(Counter(e.get("answer") for e in events if e.get("event") == "survey_answer")),
        "filtered_out": dict(rejected),
    }


def metrics(p: Project) -> dict:
    return metrics_for(p.path("data"))


def check_assumptions(card: dict, m: dict) -> list[dict]:
    """Judge each scorecard assumption against its target, honest about sample size."""
    out = []
    for a in card.get("key_assumptions", []):
        metric = a.get("metric")
        if metric not in m["counts"]:
            continue  # scorecard from an older version: free-text threshold, not checkable
        k, n = m["counts"][metric], m["unique_visitors"]
        out.append({**a, "observed_pct": m[metric], "ci95": m["ci95"][metric],
                    "result": stats.judge(k, n, float(a["target_pct"]))})
    return out


def rule_verdict(m: dict, checks: list[dict] | None = None) -> str:
    n = m["unique_visitors"]
    if n < MIN_VISITORS:
        return f"CHƯA ĐỦ DỮ LIỆU ({n}/{MIN_VISITORS} khách). Kéo thêm traffic đúng đối tượng trước khi kết luận."
    if checks:
        res = Counter(c["result"] for c in checks)
        if res["pass"] == len(checks):
            return "TÍN HIỆU MẠNH: mọi giả định đều đạt ngưỡng, kể cả khi tính sai số. Bắt đầu bán trước / xây MVP."
        if res["fail"] and not res["pass"]:
            return "TÍN HIỆU YẾU: giả định không đạt ngưỡng. Đổi thông điệp/phân khúc (`iterate`) hoặc dừng."
        if res["pass"] or res["fail"]:
            return "TÍN HIỆU TRỘN LẪN: một số giả định đạt, một số không. Xem bảng bên dưới để biết sửa chỗ nào."
        return "CHƯA RÕ: số liệu nằm gần ngưỡng, sai số còn lớn. Cần thêm khách trước khi kết luận."
    rate = m["signup_rate_pct"]
    if rate >= 10 and m["pricing_click_rate_pct"] >= 5:
        return "TÍN HIỆU MẠNH: tỉ lệ đăng ký ≥10% và có người bấm chọn gói trả tiền."
    if rate >= 5:
        return "TÍN HIỆU VỪA: có quan tâm nhưng chưa rõ ý định trả tiền. Phỏng vấn 5-10 người đã đăng ký."
    return "TÍN HIỆU YẾU: <5% đăng ký. Đổi headline/phân khúc rồi thử lại, hoặc dừng."


def round_history(p: Project) -> list[dict]:
    rows = []
    d = p.path("rounds")
    if not d.exists():
        return rows
    for r in sorted(d.iterdir(), key=lambda x: int(x.name.split("-")[-1]) if x.name.split("-")[-1].isdigit() else 0):
        copy_path = r / F_COPY
        copy = json.loads(copy_path.read_text(encoding="utf-8")) if copy_path.exists() else {}
        m = metrics_for(r / "data")
        rows.append({"round": r.name.split("-")[-1], "headline": copy.get("headline", ""),
                     "visitors": m["unique_visitors"], "signup_rate_pct": m["signup_rate_pct"],
                     "pricing_click_rate_pct": m["pricing_click_rate_pct"],
                     "paid_intent_rate_pct": m["paid_intent_rate_pct"]})
    return rows


def _ci(ci) -> str:
    return f"{ci[0]}–{ci[1]}%"


def build_report(p: Project) -> tuple[str, dict]:
    m = metrics(p)
    card = p.read_json(F_SCORE) if p.path(F_SCORE).exists() else {}
    checks = check_assumptions(card, m)
    lines = [
        f"# Phản hồi thật – {p.slug} (vòng {p.round})",
        f"_Cập nhật {datetime.now():%Y-%m-%d %H:%M}. Khoảng trong ngoặc là khoảng tin cậy 95%: "
        f"giá trị thật nhiều khả năng nằm trong khoảng này._\n",
        f"**Đánh giá:** {rule_verdict(m, checks)}\n",
        "| Chỉ số | Giá trị | Khoảng tin cậy 95% |", "|---|---|---|",
        f"| Khách duy nhất | {m['unique_visitors']} | |",
    ]
    lines += [f"| {METRIC_LABELS[k]} | {m['counts'][k]} ({m[k]}%) | {_ci(m['ci95'][k])} |" for k in METRIC_LABELS]

    if checks:
        lines += ["\n## Kiểm chứng giả định", "| Giả định | Chỉ số | Mục tiêu | Thực tế | Kết quả |", "|---|---|---|---|---|"]
        lines += [f"| {c['assumption'].replace('|', '/')} | {METRIC_LABELS[c['metric']]} | ≥{c['target_pct']}% | "
                  f"{c['observed_pct']}% ({_ci(c['ci95'])}) | {JUDGE_LABELS[c['result']]} |" for c in checks]
        lines += ["\n_Đạt = cả khoảng tin cậy nằm trên mục tiêu; Không đạt = cả khoảng nằm dưới; "
                  "Chưa rõ = mục tiêu nằm trong khoảng, cần thêm khách._"]

    if len(m["by_variant"]) > 1:
        angles = dict(zip("ABCDEFGH", _variant_angles(p)))
        lines += ["\n## A/B headline", "| Phương án | Góc tiếp cận | Khách | Đăng ký | Bấm giá |", "|---|---|---|---|---|"]
        for v, d in m["by_variant"].items():
            angle = angles.get(v, "")
            lines.append(f"| {v} | {angle} | {d['visitors']} | {d['signups']} ({d['rate_pct']}%, {_ci(d['ci95'])}) "
                         f"| {d['pricing_rate_pct']}% |")
        ab = m["ab_test"]
        if ab:
            if ab["p_value"] < 0.05:
                lines.append(f"\n**{ab['leader']} thắng rõ** so với {ab['runner_up']} (p = {ab['p_value']}).")
            else:
                lines.append(f"\n{ab['leader']} đang dẫn nhưng **chưa đủ chắc** (p = {ab['p_value']}, cần < 0.05). "
                             "Chờ thêm khách trước khi chọn.")

    if m["paid_intent_signups_by_tier"]:
        lines += ["\n**Giữ chỗ theo gói:** " + ", ".join(f"{k}: {v}" for k, v in m["paid_intent_signups_by_tier"].items())]
    if m["by_source"]:
        lines += ["\n## Theo kênh", "| Nguồn | Khách | Đăng ký | Tỉ lệ |", "|---|---|---|---|"]
        lines += [f"| {s} | {d['visitors']} | {d['signups']} | {d['rate_pct']}% ({_ci(d['ci95'])}) |"
                  for s, d in m["by_source"].items()]
    if m["survey_answers"]:
        lines += ["\n**Trả lời khảo sát:**"] + [f"- {k}: {v}" for k, v in m["survey_answers"].items()]
    if m["filtered_out"]:
        labels = {"honeypot": "bẫy bot", "too_fast": "gửi form quá nhanh", "bot_user_agent": "user-agent bot"}
        lines += ["\n**Đã lọc bỏ (không tính vào số liệu):** " +
                  ", ".join(f"{labels.get(k, k)}: {v}" for k, v in m["filtered_out"].items())]

    history = round_history(p)
    if history:
        lines += ["\n## Các vòng trước", "| Vòng | Headline | Khách | Đăng ký | Bấm giá | Giữ chỗ trả phí |",
                  "|---|---|---|---|---|---|"]
        lines += [f"| {h['round']} | {h['headline'].replace('|', '/')} | {h['visitors']} | {h['signup_rate_pct']}% "
                  f"| {h['pricing_click_rate_pct']}% | {h['paid_intent_rate_pct']}% |" for h in history]
    m["assumption_checks"] = checks
    return "\n".join(lines), m


def _variant_angles(p: Project) -> list[str]:
    if not p.path(F_COPY).exists():
        return []
    c = p.read_json(F_COPY)
    return [c.get("headline_angle", "")] + [v.get("angle", "") for v in c.get("headline_variants") or []]


def stage_report(p: Project, analyze: bool = False) -> None:
    report, m = build_report(p)
    print(report)
    if analyze:
        print("\nĐang nhờ Claude diễn giải số liệu...")
        res = llm.call(
            p.system(),
            prompts.ANALYZE_PROMPT.format(scorecard=p.read(F_SCORE), metrics=json.dumps(m, ensure_ascii=False, indent=2)),
            effort="high", max_tokens=16000, mock_key="analyze",
        )
        report += "\n\n---\n\n" + res.text
        print("\n" + res.text)
    print()
    _done("Báo cáo phản hồi", p.write(F_RESULT, report))


# ---------------------------------------------------------------- stage 5: iterate

def stage_iterate(p: Project, force: bool = False, endpoint: str = "") -> None:
    """Close the current round (archive page + data), learn from it, and launch the next round's page."""
    report, m = build_report(p)
    n = m["unique_visitors"]
    if n < MIN_VISITORS and not force:
        raise SystemExit(f"Vòng {p.round} mới có {n} khách (< {MIN_VISITORS}). Kéo thêm traffic trước, "
                         "hoặc chạy lại với --force nếu bạn vẫn muốn đổi trang.")
    cur, nxt = p.round, p.round + 1
    print(f"[iterate] Rút kinh nghiệm vòng {cur}, viết landing page cho vòng {nxt}...")
    history = round_history(p)
    res = llm.call(
        p.system(),
        prompts.ITERATE_PROMPT.format(
            round=cur, next_round=nxt, spec=p.read(F_SPEC), scorecard=p.read(F_SCORE), copy=p.read(F_COPY),
            metrics=json.dumps(m, ensure_ascii=False, indent=2),
            history=json.dumps(history, ensure_ascii=False, indent=2) if history else "(chưa có)",
            lang=p.meta["lang"]),
        schema=prompts.iterate_schema(prompts.LANDING_SCHEMA), effort="high", max_tokens=32000, mock_key="iterate",
    )
    out = res.json()

    # Archive only after the new copy exists, so a failed call leaves the round untouched.
    arch = p.path(f"rounds/round-{cur}")
    arch.mkdir(parents=True, exist_ok=False)
    p.write(f"rounds/round-{cur}/04_feedback_report.md", report)
    for name in (F_COPY, "landing/index.html"):
        if p.path(name).exists():
            (arch / Path(name).name).write_bytes(p.path(name).read_bytes())
    if p.path("data").exists():
        p.path("data").rename(arch / "data")
    if p.path(F_RESULT).exists():
        p.path(F_RESULT).unlink()  # belongs to the closed round; the archived copy above is current

    plan = (f"# Vòng {nxt}: kế hoạch\n\n{out['learnings']}\n\n## Thay đổi so với vòng {cur}\n"
            + "\n".join(f"- {c}" for c in out["changes"]))
    _done(f"Kế hoạch vòng {nxt}", p.write(f"05_round_{nxt}_plan.md", plan), res.usage)
    p.write_json(F_COPY, out["copy"])
    p.update_meta(round=nxt)
    print(f"  ✓ Đã lưu trữ vòng {cur}: {arch}")
    html = landing.render(out["copy"], p.slug, endpoint, p.meta.get("contact", ""))
    _done(f"Landing page vòng {nxt}", p.write("landing/index.html", html))
    print("\n  Thay đổi:\n" + "\n".join(f"  - {c}" for c in out["changes"]))
    print(f"\n  Chạy lại `serve {p.slug}`; số liệu vòng {nxt} được đếm từ đầu.")
