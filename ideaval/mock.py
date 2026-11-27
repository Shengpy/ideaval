"""Canned responses for --mock, so the whole pipeline can be tried offline."""

import json

from .llm import Result

_DATA = {
    "research": """## Tóm tắt
(DỮ LIỆU MẪU, không phải nghiên cứu thật.) Có tín hiệu nhu cầu vừa phải: người dùng than phiền nhiều về vấn đề, đối thủ chủ yếu là công cụ nước ngoài giá cao, chưa bản địa hoá.

## Bằng chứng về nỗi đau
- "Mất cả buổi tối chỉ để ..." – bài đăng mẫu trên group Facebook.

## Đối thủ
| Tên | Giá | Mô hình | Điểm yếu |
|---|---|---|---|
| Đối thủ A | $19/tháng | SaaS | Không hỗ trợ tiếng Việt |

## Tín hiệu sẵn sàng trả tiền
Người dùng đang thuê freelancer 300-500k/lần.

## Quy mô & xu hướng
Chưa tìm thấy bằng chứng (dữ liệu mẫu).

## Kênh tiếp cận khách hàng
Group Facebook ngách, TikTok.

## Rủi ro & điều chưa rõ
Mức giá chấp nhận được chưa rõ.""",
    "scorecard": {
        "criteria": {
            "pain": {"score": 4, "evidence_status": "strong", "rationale": "(Mẫu) Nhiều lời than phiền",
                     "evidence": [{"claim": "Mất cả buổi tối để làm thủ công", "source": "người dùng cung cấp"}]},
            "willingness_to_pay": {"score": 3, "evidence_status": "weak", "rationale": "(Mẫu) Đang thuê freelancer",
                                   "evidence": [{"claim": "Trả 300-500k/lần", "source": ""}]},
            "competition_gap": {"score": 3, "evidence_status": "strong", "rationale": "(Mẫu) Đối thủ chưa có tiếng Việt",
                                "evidence": [{"claim": "Đối thủ A $19/tháng, không tiếng Việt", "source": ""}]},
            "reachability": {"score": 4, "evidence_status": "weak", "rationale": "(Mẫu) Có group Facebook ngách",
                             "evidence": []},
            "market_size": {"score": 0, "evidence_status": "none", "rationale": "Chưa tìm thấy số liệu",
                            "evidence": []},
            "speed_to_revenue": {"score": 4, "evidence_status": "weak", "rationale": "(Mẫu) Làm tay bán được ngay",
                                 "evidence": []},
        },
        "one_line_summary": "(Mẫu) Có nỗi đau rõ, cần kiểm chứng mức giá.",
        "target_segment": "Chủ shop online nhỏ 1-3 người",
        "top_pains": ["Mất nhiều thời gian làm thủ công", "Công cụ nước ngoài khó dùng"],
        "competitors": [{"name": "Đối thủ A", "price": "$19/tháng", "weakness": "Không có tiếng Việt"}],
        "key_assumptions": [
            {"assumption": "Chủ shop thấy vấn đề đủ đau để để lại email", "metric": "signup_rate_pct",
             "target_pct": 10, "why_this_target": "(Mẫu) Traffic từ group ngách thường đạt 10-15%"},
            {"assumption": "Khách sẵn sàng trả 99k/tháng", "metric": "paid_intent_rate_pct",
             "target_pct": 3, "why_this_target": "(Mẫu) Giữ chỗ gói trả phí là tín hiệu mạnh, 3% là khá"},
        ],
        "quick_money_paths": ["Làm dịch vụ thủ công 199k/lần cho 10 khách đầu"],
        "risks": ["Đối thủ lớn bản địa hoá"], "pivot_suggestion": "",
    },
    "spec": """## Vấn đề & người dùng mục tiêu
(Mẫu) Chủ shop online nhỏ mất nhiều giờ mỗi tuần cho việc lặp lại.

## Giá trị cốt lõi
Tiết kiệm 5 giờ/tuần.

## Giai đoạn 0: bán trước không cần code
Nhận làm thủ công qua Google Form + Zalo, thu 199k/lần.

## Tính năng bắt buộc
1. ...

## Chỉ số thành công & ngưỡng quyết định
- GO: ≥10% đăng ký, ≥5 người giữ chỗ gói trả phí.""",
    "landing": {
        "product_name": "ShopNhanh",
        "headline": "Xong việc cả tuần của shop trong 15 phút",
        "subheadline": "(Dữ liệu mẫu) Công cụ tự động hoá việc lặp lại cho shop online nhỏ, bằng tiếng Việt.",
        "headline_angle": "Tiết kiệm thời gian",
        "headline_variants": [{
            "headline": "Thôi trả 500k mỗi lần thuê người đăng bài",
            "subheadline": "(Dữ liệu mẫu) Tự động hoá với giá bằng một ly cà phê mỗi tuần.",
            "angle": "Tiết kiệm tiền",
        }],
        "cta_text": "Nhận quyền dùng sớm",
        "pains": ["Mất cả buổi tối để làm việc lặp lại", "Công cụ nước ngoài vừa đắt vừa khó dùng",
                  "Thuê ngoài thì tốn 300-500k mỗi lần"],
        "benefits": [{"title": "Nhanh", "description": "Làm trong vài phút thay vì vài giờ."},
                     {"title": "Tiếng Việt", "description": "Giao diện và hỗ trợ hoàn toàn tiếng Việt."},
                     {"title": "Rẻ", "description": "Rẻ hơn thuê ngoài ngay từ tháng đầu."}],
        "steps": ["Kết nối shop của bạn", "Chọn việc muốn tự động", "Nhận kết quả mỗi sáng"],
        "pricing": [{"name": "Cơ bản", "price": "99k", "period": "/tháng", "features": ["1 shop", "Hỗ trợ qua Zalo"], "highlighted": False},
                    {"name": "Pro", "price": "249k", "period": "/tháng", "features": ["3 shop", "Ưu tiên hỗ trợ", "Báo cáo tuần"], "highlighted": True}],
        "faq": [{"q": "Khi nào ra mắt?", "a": "Dự kiến trong 4-6 tuần. Người đăng ký sớm được dùng trước."}],
        "survey_question": "Hiện tại bạn giải quyết việc này thế nào?",
        "survey_options": ["Tự làm tay", "Thuê người", "Dùng công cụ khác", "Chưa giải quyết"],
        "thank_you": "Bạn đã có tên trong danh sách. Chúng tôi sẽ liên hệ sớm.",
        "accent_color": "#2f5bea",
        "lang_code": "vi",
        "ui": {},  # empty -> landing.DEFAULT_UI fills every label
        "meta_description": "Tự động hoá việc lặp lại cho shop online nhỏ.",
    },
    "analyze": "## Kết luận: (mẫu) CHƯA ĐỦ DỮ LIỆU\nĐây là phản hồi mẫu ở chế độ --mock.",
}
_DATA["iterate"] = {
    "learnings": "## Điều đã học được\n(Mẫu) Góc tiết kiệm tiền đang dẫn.\n\n## Điều còn chưa rõ\nMức giá.\n\n"
                 "## Vòng 2 thử gì và vì sao\nThử giá 149k cho gói Pro.",
    "changes": ["(Mẫu) Dùng góc tiết kiệm tiền làm headline chính", "Hạ giá gói Pro xuống 149k"],
    "copy": {**_DATA["landing"],
             "headline": "Thôi trả 500k mỗi lần thuê người đăng bài",
             "headline_angle": "Tiết kiệm tiền",
             "headline_variants": [{"headline": "Rẻ hơn thuê người 10 lần", "subheadline": "(Mẫu vòng 2)",
                                    "angle": "So sánh giá trực tiếp"}]},
}


def respond(key: str) -> Result:
    v = _DATA[key]
    return Result(text=v if isinstance(v, str) else json.dumps(v, ensure_ascii=False))
