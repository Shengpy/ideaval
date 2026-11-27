"""CLI: python -m ideaval <command> ..."""

from __future__ import annotations

import argparse
import json
import os
import sys

from . import llm, pipeline
from .pipeline import Project


def main(argv: list[str] | None = None) -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8")
        except AttributeError:
            pass

    ap = argparse.ArgumentParser(prog="ideaval", description="Pipeline thẩm định ý tưởng: thị trường → spec MVP → landing page → phản hồi thật.")
    ap.add_argument("--mock", action="store_true", help="chạy thử offline bằng dữ liệu mẫu, không gọi API")
    sub = ap.add_subparsers(dest="cmd", required=True)

    n = sub.add_parser("new", help="chạy cả pipeline cho một ý tưởng mới")
    n.add_argument("idea", help="mô tả ý tưởng (càng cụ thể về khách hàng & vấn đề càng tốt)")
    n.add_argument("--goal", choices=["product", "income", "both"], default="both",
                   help="product = xây sản phẩm, income = kiếm thêm thu nhập, both (mặc định)")
    n.add_argument("--market", default="Việt Nam", help="thị trường ưu tiên (mặc định: Việt Nam; '' = toàn cầu)")
    n.add_argument("--lang", default="tiếng Việt", help="ngôn ngữ đầu ra")
    n.add_argument("--name", help="tên ngắn cho project (mặc định lấy từ ý tưởng)")
    n.add_argument("--weeks", type=int, default=2, help="số tuần để xây MVP")
    n.add_argument("--searches", type=int, default=15, help="số lượt web search tối đa")
    n.add_argument("--endpoint", default="", help="URL server nhận dữ liệu nếu host landing page ở nơi khác")
    n.add_argument("--contact", default="", help="email liên hệ hiện trên landing page để khách xin xoá dữ liệu")
    n.add_argument("--evidence", nargs="+", default=[], metavar="FILE",
                   help="file văn bản bằng chứng tự thu thập (bình luận, phỏng vấn...)")
    n.add_argument("--force", action="store_true", help="vẫn chạy tiếp dù verdict là KILL")

    for name, help_ in [("market", "chạy lại bước phân tích thị trường"),
                        ("spec", "chạy lại bước viết spec MVP"),
                        ("landing", "dựng lại landing page")]:
        s = sub.add_parser(name, help=help_)
        s.add_argument("slug")
        if name == "market":
            s.add_argument("--searches", type=int, default=15)
            s.add_argument("--evidence", nargs="+", default=[], metavar="FILE",
                           help="nạp thêm file bằng chứng (các file đã nạp trước vẫn được dùng)")
        if name == "spec":
            s.add_argument("--weeks", type=int, default=2)
        if name == "landing":
            s.add_argument("--endpoint", default="")
            s.add_argument("--contact", help="email liên hệ cho mục quyền riêng tư")

    s = sub.add_parser("iterate", help="kết thúc vòng hiện tại, rút kinh nghiệm và dựng landing page vòng mới")
    s.add_argument("slug")
    s.add_argument("--force", action="store_true", help="vẫn chạy dù vòng hiện tại còn ít khách")
    s.add_argument("--endpoint", default="")

    s = sub.add_parser("score", help="tính lại điểm từ weights.json (không gọi API)")
    s.add_argument("slug")

    s = sub.add_parser("forget", help="xoá toàn bộ dữ liệu của một email (khi khách yêu cầu)")
    s.add_argument("slug")
    s.add_argument("email")

    s = sub.add_parser("serve", help="chạy landing page và ghi nhận phản hồi")
    s.add_argument("slug")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)

    r = sub.add_parser("report", help="tổng hợp phản hồi thật và ra quyết định")
    r.add_argument("slug")
    r.add_argument("--analyze", action="store_true", help="nhờ Claude diễn giải số liệu")

    sub.add_parser("list", help="liệt kê các project")

    a = ap.parse_args(argv)
    if a.mock:
        os.environ["IDEAVAL_MOCK"] = "1"
    elif a.cmd in {"new", "market", "spec", "landing", "iterate"} or (a.cmd == "report" and a.analyze):
        if not (os.environ.get("ANTHROPIC_API_KEY") or os.environ.get("ANTHROPIC_AUTH_TOKEN")):
            print("Cảnh báo: chưa thấy ANTHROPIC_API_KEY. Nếu chưa đăng nhập bằng `ant auth login`, lệnh sẽ lỗi.\n")

    try:
        run(a)
    except llm.LLMError as e:
        sys.exit(f"\nLỗi: {e}")


def run(a: argparse.Namespace) -> None:
    if a.cmd == "new":
        p = Project.create(a.idea, a.goal, a.market, a.lang, a.name, a.contact)
        print(f"Project: {p.slug}  ({p.dir})\n")
        if a.evidence:
            p.add_evidence(a.evidence)
        card = pipeline.stage_market(p, a.searches)
        if card["verdict"] == "kill" and not a.force:
            print(f"Dừng ở đây vì verdict là KILL. Xem báo cáo, chỉnh weights.json rồi `score {p.slug}`, "
                  "hoặc chạy lại với --force.")
            return
        if card["verdict"] == "unclear":
            print("Vẫn dựng landing page: khi thiếu bằng chứng, phản hồi thật là cách rẻ nhất để có thêm dữ liệu.\n")
        pipeline.stage_spec(p, a.weeks)
        pipeline.stage_landing(p, a.endpoint)
        print(f"\nXong. Bước tiếp theo:\n  python -m ideaval serve {p.slug}\n"
              f"  → gửi link kèm ?utm_source=<kênh> tới đúng nhóm khách hàng, rồi\n"
              f"  python -m ideaval report {p.slug} --analyze")
    elif a.cmd == "market":
        p = Project.load(a.slug)
        if a.evidence:
            p.add_evidence(a.evidence)
        pipeline.stage_market(p, a.searches)
    elif a.cmd == "spec":
        pipeline.stage_spec(Project.load(a.slug), a.weeks)
    elif a.cmd == "landing":
        p = Project.load(a.slug)
        if a.contact is not None:
            p.update_meta(contact=a.contact)
        pipeline.stage_landing(p, a.endpoint)
    elif a.cmd == "iterate":
        pipeline.stage_iterate(Project.load(a.slug), a.force, a.endpoint)
    elif a.cmd == "score":
        pipeline.rescore(Project.load(a.slug))
    elif a.cmd == "forget":
        from .server import forget

        n = forget(Project.load(a.slug).dir, a.email)
        print(f"Đã xoá {n} bản ghi của {a.email}." if n else f"Không có dữ liệu nào của {a.email}.")
    elif a.cmd == "serve":
        from .server import serve

        serve(Project.load(a.slug).dir, a.host, a.port)
    elif a.cmd == "report":
        pipeline.stage_report(Project.load(a.slug), a.analyze)
    elif a.cmd == "list":
        if not pipeline.ROOT.exists():
            print("Chưa có project nào.")
            return
        for d in sorted(pipeline.ROOT.iterdir()):
            card = d / pipeline.F_SCORE
            info = ""
            if card.exists():
                c = json.loads(card.read_text(encoding="utf-8"))
                info = f"{c['demand_score']:>3}/100 {c['verdict'].upper():<7}"
            stage = "landing" if (d / "landing/index.html").exists() else "spec" if (d / pipeline.F_SPEC).exists() else "market"
            if stage == "landing":
                meta = json.loads((d / pipeline.F_IDEA).read_text(encoding="utf-8"))
                stage += f" (vòng {meta.get('round', 1)})"
            print(f"  {d.name:<50} {info:<14} đã tới: {stage}")


if __name__ == "__main__":
    main()
