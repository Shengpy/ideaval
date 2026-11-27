"""Turn Claude's per-criterion ratings into a demand score and verdict.

Claude only rates each criterion 0-5 and says how strong its evidence is.
The total, the confidence and the GO/PIVOT/KILL call are computed here, from
weights the user can edit in projects/<slug>/weights.json."""

from __future__ import annotations

CRITERIA = {
    "pain": "Mức độ đau của vấn đề",
    "willingness_to_pay": "Bằng chứng sẵn sàng trả tiền",
    "competition_gap": "Khoảng trống so với đối thủ",
    "reachability": "Dễ tiếp cận khách hàng",
    "market_size": "Quy mô thị trường",
    "speed_to_revenue": "Tốc độ ra doanh thu",
}

DEFAULT_WEIGHTS = {
    "product": {"pain": 3, "willingness_to_pay": 3, "competition_gap": 2, "reachability": 2,
                "market_size": 3, "speed_to_revenue": 1},
    "income": {"pain": 3, "willingness_to_pay": 3, "competition_gap": 1, "reachability": 3,
               "market_size": 1, "speed_to_revenue": 3},
    "both": {"pain": 3, "willingness_to_pay": 3, "competition_gap": 2, "reachability": 2,
             "market_size": 2, "speed_to_revenue": 2},
}

# How much a rating counts toward confidence, by evidence strength.
EVIDENCE_WEIGHT = {"strong": 1.0, "weak": 0.5, "none": 0.0}

GO_AT, PIVOT_AT = 60, 40
MIN_CONFIDENCE = 0.5
VERDICT_LABEL = {"go": "GO ✅", "pivot": "PIVOT ↺", "kill": "KILL ✕", "unclear": "CHƯA RÕ ?"}


def compute(criteria: dict, weights: dict) -> dict:
    """criteria: {key: {"score": 0-5, "evidence_status": strong|weak|none, ...}}"""
    total_w = sum(weights.get(k, 0) for k in CRITERIA) or 1
    known_w = scored = conf = 0.0
    unknown = []
    for key in CRITERIA:
        w = weights.get(key, 0)
        c = criteria.get(key) or {}
        status = c.get("evidence_status", "none")
        if status == "none" or w == 0:
            if w:
                unknown.append(key)
            continue
        score = max(0, min(5, int(c.get("score", 0))))
        known_w += w
        scored += w * score / 5
        conf += w * EVIDENCE_WEIGHT.get(status, 0)

    demand = round(100 * scored / known_w) if known_w else 0
    confidence = round(conf / total_w, 2)

    pain = criteria.get("pain") or {}
    if pain.get("evidence_status") in ("strong", "weak") and int(pain.get("score", 0)) <= 1:
        verdict, reason = "kill", "Có bằng chứng cho thấy vấn đề không đủ đau."
    elif confidence < MIN_CONFIDENCE:
        verdict, reason = "unclear", (f"Độ tin cậy {confidence:.0%} < {MIN_CONFIDENCE:.0%}: thiếu bằng chứng. "
                                      "Landing page là cách thu thêm dữ liệu; nên bổ sung --evidence.")
    elif demand >= GO_AT:
        verdict, reason = "go", f"Điểm {demand} ≥ {GO_AT}."
    elif demand >= PIVOT_AT:
        verdict, reason = "pivot", f"Điểm {demand} trong khoảng {PIVOT_AT}-{GO_AT - 1}."
    else:
        verdict, reason = "kill", f"Điểm {demand} < {PIVOT_AT}."

    return {"demand_score": demand, "confidence": confidence, "verdict": verdict,
            "verdict_reason": reason, "unknown_criteria": unknown, "weights": weights}


def table(card: dict) -> str:
    """Markdown table of the per-criterion ratings, for the console and the report."""
    w = card.get("weights", {})
    rows = ["| Tiêu chí | Trọng số | Điểm | Bằng chứng | Lý do |", "|---|---|---|---|---|"]
    for key, label in CRITERIA.items():
        c = card["criteria"].get(key, {})
        status = c.get("evidence_status", "none")
        score = "chưa rõ" if status == "none" else f"{c.get('score', 0)}/5"
        rows.append(f"| {label} | {w.get(key, 0)} | {score} | {status} | {c.get('rationale', '').replace('|', '/')} |")
    return "\n".join(rows)
