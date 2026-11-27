# ideaval: pipeline thẩm định ý tưởng

Từ một câu mô tả ý tưởng đến dữ liệu phản hồi thật từ khách hàng, qua 4 bước:

```
ý tưởng ─► 1. Thị trường ─► 2. Spec MVP ─► 3. Landing page ─► 4. Phản hồi thật ─┐
           (web search +    (giai đoạn 0     (A/B headline,     (đo từng giả      │
            bằng chứng bạn   bán trước,       bảng giá "fake     định, có khoảng  │
            nạp, chấm điểm)  ≤5 tính năng)    door", khảo sát)   tin cậy)         │
                                                    ▲                             │
                                                    └──── 5. iterate (vòng mới) ◄─┘
```

Mọi kết quả được lưu thành file trong `projects/<tên>/`. Bạn có thể sửa tay file bất kỳ rồi chạy lại riêng bước sau.

## Cài đặt

```powershell
python -m venv .venv
.venv\Scripts\pip install -r requirements.txt
$env:ANTHROPIC_API_KEY = "sk-ant-..."
```

Chạy thử không cần API key (dùng dữ liệu mẫu): thêm `--mock` ngay sau `python -m ideaval`.

## Dùng

```powershell
# 1-3: chạy cả pipeline
.venv\Scripts\python -m ideaval new "Dịch vụ viết mô tả sản phẩm cho shop Shopee bằng AI, 5k/sản phẩm" `
    --goal income --contact ban@email.com --evidence binh-luan-group.txt phong-van.md

# 4: mở landing page và thu phản hồi
.venv\Scripts\python -m ideaval serve <slug>
.venv\Scripts\python -m ideaval report <slug> --analyze
```

| Lệnh | Việc làm |
|---|---|
| `new "<ý tưởng>"` | Chạy bước 1→3. Dừng nếu verdict là KILL (thêm `--force` để chạy tiếp) |
| `market <slug> [--evidence FILE...]` | Chạy lại bước nghiên cứu thị trường, có thể nạp thêm bằng chứng |
| `score <slug>` | Tính lại điểm sau khi sửa `weights.json`. Lệnh này không gọi API |
| `spec <slug>` / `landing <slug> [--contact EMAIL]` | Chạy lại một bước |
| `serve <slug>` | Phục vụ landing page và ghi nhận phản hồi vào `data/` |
| `report <slug> [--analyze]` | Tổng hợp số liệu; `--analyze` nhờ Claude diễn giải và gợi ý việc cần làm trong 7 ngày tới |
| `iterate <slug> [--force]` | Kết thúc vòng hiện tại: lưu trữ trang và số liệu, nhờ Claude rút kinh nghiệm, rồi dựng landing page cho vòng mới. Cần ít nhất 30 khách, trừ khi dùng `--force` |
| `forget <slug> <email>` | Xoá toàn bộ dữ liệu của một email khi khách yêu cầu |
| `list` | Liệt kê các project, điểm số và bước đã chạy tới |

Các tuỳ chọn của `new`:
- `--goal product|income|both`: đổi trọng tâm phân tích và trọng số chấm điểm. `income` ưu tiên tốc độ ra tiền và khả năng tiếp cận khách; `product` ưu tiên quy mô thị trường. Mặc định là `both`.
- `--evidence FILE...`: nạp file văn bản bằng chứng bạn tự thu thập, ví dụ bình luận trong group Facebook hoặc Zalo, ghi chú phỏng vấn, kết quả khảo sát. Web search không vào được những nơi này, nên đây thường là bằng chứng giá trị nhất. Các file được lưu vào `00_evidence/` và tự động dùng lại mỗi khi chạy lại `market`.
- `--contact EMAIL`: email hiện ở mục quyền riêng tư trên landing page.
- `--market "Việt Nam"`: thị trường ưu tiên. Truyền `''` để nghiên cứu toàn cầu.
- `--lang "English"`: ngôn ngữ đầu ra, áp dụng cho cả mọi nhãn trên landing page.
- `--weeks 2`: thời gian xây MVP.
- `--searches 15`: số lượt tìm kiếm web tối đa.

## Cách chấm điểm ở bước 1

Claude **không** đưa ra điểm tổng. Claude chỉ chấm 6 tiêu chí, mỗi tiêu chí 0–5 điểm, và ghi rõ bằng chứng cho từng tiêu chí:

| Tiêu chí | Ý nghĩa |
|---|---|
| `pain` | Vấn đề đau đến mức nào, xảy ra thường xuyên không |
| `willingness_to_pay` | Có bằng chứng người ta đang trả tiền cho giải pháp không (kể cả thuê người, làm tay) |
| `competition_gap` | Khoảng trống so với đối thủ |
| `reachability` | Tiếp cận khách mục tiêu dễ và rẻ đến đâu |
| `market_size` | Quy mô thị trường |
| `speed_to_revenue` | Bao lâu có đồng doanh thu đầu tiên |

Mỗi tiêu chí được gắn một mức bằng chứng:
- `strong`: từ 2 nguồn độc lập trở lên, hoặc dữ liệu trực tiếp.
- `weak`: chỉ 1 nguồn, hoặc suy luận gián tiếp.
- `none`: không có bằng chứng. Tiêu chí này bị **loại khỏi điểm**, không bị đoán.

Phần còn lại do code tính (xem `ideaval/scoring.py`):
- **Điểm nhu cầu**: trung bình có trọng số của các tiêu chí có bằng chứng. Trọng số nằm trong `projects/<slug>/weights.json`; bạn có thể sửa file này rồi chạy `score <slug>` để tính lại.
- **Độ tin cậy**: tỉ lệ trọng số có bằng chứng. Mỗi tiêu chí `strong` tính đủ, `weak` tính một nửa.
- **Kết luận**:
  - Có bằng chứng rằng vấn đề không đau (`pain` ≤ 1) → KILL.
  - Độ tin cậy dưới 50% → CHƯA RÕ. Pipeline vẫn dựng landing page, vì đó là cách rẻ nhất để có thêm dữ liệu.
  - Điểm từ 60 trở lên → GO; từ 40 đến 59 → PIVOT; dưới 40 → KILL.

## Các file của một project

| File | Nội dung |
|---|---|
| `00_evidence/` | Bằng chứng bạn nạp vào |
| `01_market_report.md` | Bằng chứng nỗi đau, đối thủ & giá, tín hiệu trả tiền, kênh tiếp cận, nguồn trích dẫn |
| `01_scorecard.json` | Điểm và bằng chứng của từng tiêu chí, điểm tổng, độ tin cậy, kết luận, giả định cần kiểm chứng |
| `weights.json` | Trọng số chấm điểm, có thể sửa |
| `02_mvp_spec.md` | Spec MVP, gồm "Giai đoạn 0" để bán trước khi viết code |
| `03_landing_copy.json` | Nội dung landing page, kể cả nhãn giao diện trong mục `ui`. Sửa tay rồi chạy `landing <slug>` để dựng lại trang; xoá file này nếu muốn Claude viết lại |
| `landing/index.html` | Trang tĩnh độc lập, có giao diện mobile và dark mode |
| `data/events.jsonl`, `data/signups.csv` | Dữ liệu thật: lượt xem, cuộn trang, bấm gói giá, email, câu trả lời khảo sát |
| `data/rejected.jsonl` | Lượt truy cập bị lọc bỏ, kèm lý do |
| `04_feedback_report.md` | Báo cáo kết quả của vòng hiện tại |
| `05_round_N_plan.md` | Bài học từ vòng trước và lý do thay đổi ở vòng N |
| `rounds/round-N/` | Trang, nội dung, số liệu và báo cáo của các vòng đã kết thúc |

## Thu phản hồi thật

1. Chạy `serve`. Để người ngoài truy cập được, mở tunnel, ví dụ `cloudflared tunnel --url http://localhost:8000`.
2. **Mở `<link>/?me=1` một lần trên trình duyệt của bạn.** Từ đó, lượt xem của chính bạn không bị tính vào số liệu. Mở `?me=0` để tắt chế độ này.
3. Gửi link cho **đúng nhóm khách hàng mục tiêu**. Mỗi kênh dùng một link có tham số `?utm_source=` riêng, ví dụ `?utm_source=fb-group-shopee`, để báo cáo tách được tỉ lệ chuyển đổi theo từng kênh.
4. Nút ở bảng giá là "fake door": khi khách bấm, trang ghi nhận gói họ chọn rồi xin email để giữ chỗ. Đây là tín hiệu ý định trả tiền mạnh hơn nhiều so với một lượt đăng ký waitlist thông thường.

**Lọc dữ liệu rác.** Server tự bỏ qua các lượt sau và ghi lý do vào `rejected.jsonl` (báo cáo có hiển thị số lượt bị lọc):
- Bot điền vào trường ẩn (honeypot).
- Form được gửi chưa tới 1,5 giây sau khi mở trang.
- Request có User-Agent của bot hoặc crawler, ví dụ crawler tạo bản xem trước link của Facebook.

**Dữ liệu cá nhân.** Form bắt buộc khách tick ô đồng ý nhận email. Chân trang ghi rõ mục đích dùng email và email liên hệ để xin xoá dữ liệu; nhớ truyền `--contact` khi tạo project. Khi có người yêu cầu xoá, chạy `forget <slug> <email>`. Thư mục `data/` không được đưa vào git.

Nếu muốn đặt trang tĩnh ở chỗ khác (Netlify, GitHub Pages) và chỉ chạy server để nhận dữ liệu, dùng `landing <slug> --endpoint https://server-cua-ban`. Server đã bật CORS cho trường hợp này.

## Đọc báo cáo

**Kiểm chứng giả định.** Ở bước 1, mỗi giả định quan trọng được gắn với một chỉ số đo được trên landing page và một mục tiêu cụ thể, ví dụ "≥3% khách giữ chỗ gói trả phí". Bạn có thể sửa mục tiêu trong `01_scorecard.json`. Có 4 chỉ số:
- Tỉ lệ để lại email.
- Tỉ lệ bấm chọn gói giá.
- Tỉ lệ giữ chỗ gói trả phí: khách bấm gói giá rồi để lại email. Đây là tín hiệu mạnh nhất.
- Tỉ lệ đọc tới 75% trang.

Với vài chục khách, một tỉ lệ như 15% có thể lệch rất nhiều so với tỉ lệ thật. Vì vậy báo cáo luôn kèm **khoảng tin cậy 95%**, và chấm mỗi giả định như sau:
- **Đạt**: cả khoảng tin cậy nằm trên mục tiêu.
- **Không đạt**: cả khoảng nằm dưới mục tiêu.
- **Chưa rõ**: mục tiêu nằm trong khoảng, cần thêm khách.

Đánh giá tổng hợp dựa trên các giả định này: mạnh, yếu, trộn lẫn, hoặc chưa rõ. Dưới 30 khách thì báo cáo không kết luận.

**A/B headline.** Ở bước 3, Claude viết 1–2 phương án headline khác góc tiếp cận với headline chính, ví dụ tiết kiệm thời gian so với tiết kiệm tiền.
- Mỗi khách luôn thấy cùng một phương án.
- Báo cáo so sánh tỉ lệ đăng ký giữa các phương án và chỉ tuyên bố phương án thắng khi p-value < 0.05.
- Xem trước từng phương án bằng `?v=1`, `?v=2`.
- Muốn bỏ A/B thì xoá mục `headline_variants` trong `03_landing_copy.json` rồi chạy `landing <slug>`.

**Vòng lặp.** Khi một vòng đã đủ dữ liệu, chạy `iterate`:
1. Claude đọc số liệu, câu trả lời khảo sát và lịch sử các vòng trước.
2. Claude giữ lại những gì có tín hiệu tốt và thay 1–3 điều có chủ đích, để vòng sau còn biết thay đổi nào có tác dụng.
3. Claude viết phương án headline mới để thử giả thuyết quan trọng nhất còn chưa rõ.

Vòng cũ được lưu vào `rounds/`; vòng mới đếm số liệu từ đầu. Báo cáo của các vòng sau có bảng so sánh với các vòng trước.

## Test

```powershell
.venv\Scripts\python -m unittest discover -s tests -t .
```

Bộ test chạy offline, không gọi API. Phạm vi kiểm tra:
- Phần chấm điểm và thống kê (khoảng tin cậy, p-value).
- Phần render landing page: escape HTML, ngôn ngữ, quyền riêng tư, các phương án A/B.
- Server: ô đồng ý, lọc bot, lệnh `forget`.
- Phần tính số liệu: theo kênh, theo phương án, kiểm chứng giả định.
- Toàn bộ pipeline ở chế độ mock, kể cả `iterate`.

## Chi phí và model

Tool dùng `claude-opus-5-5` với adaptive thinking. Sau mỗi bước, tool in số token đã dùng và ước tính chi phí token; phí web search tính riêng theo bảng giá của Anthropic. Có thể đổi model qua biến môi trường `IDEAVAL_MODEL`. Nếu model từ chối một yêu cầu vì bộ lọc an toàn, API tự động chạy lại trên model dự phòng (cấu hình `fallbacks: "default"`).
