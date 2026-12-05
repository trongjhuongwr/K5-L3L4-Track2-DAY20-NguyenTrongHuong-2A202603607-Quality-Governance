# Báo cáo công bố orders

Trả lời năm câu R7 bằng kết quả của chính lần chạy đã nộp. Mỗi câu 3–6 câu văn, toàn báo cáo tối đa 2 trang. Nêu số đo hoặc ID, đường dẫn và cơ chế tạo kết quả.

Giữ các tiêu đề và viết câu trả lời ngay dưới dòng nguồn số liệu.

## R1 · Chất lượng và đối soát

Trên dữ liệu tích hợp, từng chiều có bao nhiêu đơn vị lỗi và action nào được áp dụng? Rule nào dùng `WARN` thay cho `HOLD`, và điều gì xảy ra nếu đổi mức? Vì sao Gold so theo nhóm? Dẫn chênh lệch O-1042.

Nguồn số liệu: `results/quality.json` (khóa `integration`), `results/integration.json`, `results/gate.json` (`hold.order_diffs`).

Trên dữ liệu tích hợp (`results/integration.json`, `results/quality.json`), sáu chiều đo ghi nhận `Q01` có 32/4054 đơn vị lỗi (`HOLD`), `Q02` có 8/2000 lỗi (`HOLD`), `Q03` có 9/4252 lỗi (`QUARANTINE`), `Q04` có 27/4252 lỗi (`QUARANTINE`), `Q05` có 162/4090 lỗi (`WARN`) và `Q06` có 60/4252 lỗi đạt 98,59 % ≥ 95 % (`PASS`, kèm `late_receipt_notice = "WARN"`). Hai rule `Q05` (trùng khóa nguồn) và `Q06` (đến muộn) dùng `WARN` thay vì `HOLD` vì Silver đã khử trùng phát lại và một tỷ lệ nhỏ sự kiện trễ không làm sai số tiền đã đối soát; nếu đổi `Q05` hoặc `Q06` sang `HOLD`, mọi batch có bản ghi phát lại lặp hoặc trễ (như 162 khóa ở `Q05`) sẽ chặn công bố Gold một cách không cần thiết. Ở tầng Gold, `reconcile` so từng nhóm `(cutoff_utc, order_date_utc, region, currency)` qua `compare_groups` nhằm tránh hiện tượng cộng gộp toàn lô làm triệt tiêu các sai lệch trái dấu giữa các nhóm. Trong `results/gate.json` (`hold.order_diffs`), ứng viên ngây thơ cộng lặp hai lần nhận của `O-1042` thành `candidate_vnd = 480000` (tổng ứng viên `700000` VND, 3 hàng), lệch so với Silver `silver_vnd = 240000` (tổng `460000` VND, 2 hàng), nên bị `HOLD` (`GROUP_MISMATCH`) và giữ nguyên con trỏ tại `gold-prev`.

## R2 · Nguồn đối chứng

Chỉ ra một đơn cụ thể bị Q01 bắt nhưng qua Q04. Vì sao validity chưa đủ để bảo đảm accuracy và hệ thật cần nguồn đối chứng gì?

Nguồn số liệu: `results/quarantine.jsonl` (dòng `rule_id` = `Q01`), `data/integration/order_events.jsonl` (đọc dòng theo `raw_ref`), `data/integration/payments_ledger.csv`.

Trong `results/quarantine.jsonl`, bản ghi có `rule_id = "Q01"`, `code = "ACCURACY_MISMATCH"`, `ingest_id = "orders:0:816"` tại `raw_ref = "order_events.jsonl#L817"` tương ứng đơn `O-00141` (`source_seq = 2`, `status = "paid"`, `amount_vnd = 261500` trong `data/integration/order_events.jsonl`). Đơn này vượt qua `Q04` vì `amount_vnd = 261500` là số nguyên không âm và `status = "paid"` thuộc miền hợp lệ, nhưng bị `Q01` chặn do đối chiếu cùng khóa `(O-00141, 2)` tại dòng 291 của `data/integration/payments_ledger.csv` chỉ ghi `261000` VND. Ví dụ này chứng minh validity chỉ kiểm tra tính hợp lệ về kiểu và miền giá trị cục bộ của bản tin, hoàn toàn không phát hiện được sai lệch ngữ nghĩa hoặc sai số tiền thực thu. Trong hệ thống thật, ngoài luật validity, pipeline phải đối chứng với nguồn sự thật độc lập (system of record) như sổ cái thanh toán (`payments_ledger`), đối soát sao kê ngân hàng/cổng thanh toán và snapshot trạng thái nghiệp vụ chốt cùng mốc `cutoff_utc`.

## R3 · Hợp đồng và RACI

Giải thích ba kết quả bằng reason trong JUnit. Đề xuất version, thời gian giữ song song hai cột và người duyệt khi đổi `status` sang `order_status`. Ghi một dòng RACI từ ownership, có đúng một A. Nếu làm S2, đối chiếu với datacontract-cli.

Nguồn số liệu: `results/ci/results.xml`, `results/ci/summary.json`, `contracts/ownership.yaml`.

Trong `results/ci/results.xml` và `results/ci/summary.json`, `minor_rename` bị `BLOCK` với reason `BREAKING_REQUIRES_MAJOR` (vì đổi `status` thành `order_status` sinh hai thay đổi breaking `REMOVE` và `ADD` nhưng chỉ tăng lên `1.5.0`), `major_unapproved` bị `BLOCK` với `MISSING_CONSUMER_APPROVAL` (đã lên `2.0.0` nhưng thiếu phê duyệt gắn đúng `candidate_sha256`), còn `major_approved` đạt `PASS` (`MIGRATION_VERIFIED`, `fixture_check = "PASS"`). Khi đổi `status` sang `order_status`, cần nâng hợp đồng lên major `2.0.0`, giữ song song hai cột trong một cửa sổ chuyển tiếp (ví dụ 2–4 tuần hoặc hết chu kỳ nâng cấp của các consumer) kèm tệp migration, và yêu cầu phê duyệt từ cả ba consumer bắt buộc (`revenue_dashboard`, `cancel_training_set`, `orders_agent`) cùng `orders_owner`/`orders_steward`. Một dòng RACI đầy đủ từ `contracts/ownership.yaml` có đúng một `A`: `orders_owner: A`, `orders_steward: R`, `platform_custodian: R`, `privacy_officer: C`, ba consumer bắt buộc giữ vai trò `C`. Đối chiếu S2 trong `results/stretch/dcc_parity.json` cho thấy `datacontract-cli` (`breaking_exit = 1` ở cả ba ca do lệch cột và `ci_exit = 0` trên bảng DuckDB tương thích `v1.4.0`) chỉ kiểm cấu trúc schema và dữ liệu server, không kiểm tra registry `approvals.json` hay digest SHA-256 như cổng core.

## R4 · Lineage và độ phủ

Nêu run ID thật của `normalize_orders` và đường tới `serving.orders_agent/order_status`. Coverage 2/3 cho phép kết luận gì về view và cần sự kiện nào để xác nhận?

Nguồn số liệu: `results/lineage/deck/events.jsonl`, `results/lineage/deck/impact.json`, `results/lineage/full/impact.json`.

Trong `results/lineage/deck/events.jsonl`, lần chạy `normalize_orders` mang `runId = "7924f02e-8cad-5692-bb04-7b3993fccb16"` (khớp `_ol_run_id` trên Silver và ghi facet `datasetVersion = "delta:14"` ở input `bronze.order_events`). Đường lineage cấp cột tới view trong `results/lineage/deck/impact.json` đi qua `source.orders/status` → `bronze.order_events/after.status` → `silver.orders/status` → `serving.orders_agent/order_status`. Với độ phủ `coverage = "2/3"` ở ca `deck`, ta chỉ xác nhận được tác động từ `bronze.order_events/after.status` tới view (`CONFIRMED_IMPACT`), còn từ `source.orders/status` chỉ kết luận được `POSSIBLE_IMPACT` vì vẫn phải suy qua cạnh kỳ vọng chưa quan sát. Để xác nhận hoàn toàn đường đi thành `CONFIRMED_IMPACT` (`coverage = "3/3"` như ở `results/lineage/full/impact.json`), hệ thống cần bổ sung cặp sự kiện `START`/`COMPLETE` của job `ingest_orders` có facet `columnLineage` nối `source.orders/status` sang `bronze.order_events/after.status`.

## R5 · Quyền đọc và lưu giữ

Đối chiếu một allow và một deny theo request ID. Nêu một ca detector báo nhầm hoặc bỏ sót, hoặc ghi rõ kết quả quan sát nếu không có lỗi. Nhãn hợp đồng bảo vệ gì khi detector bỏ sót? Dựa trên Luật 91/2025/QH15 và Nghị định 356/2025/NĐ-CP, trường nào cần bảo vệ, view đáp ứng đến đâu và đề xuất giữ quarantine bao lâu? Dẫn điều khoản theo [LEGAL_NOTES](../docs/LEGAL_NOTES.md).

Nguồn số liệu: `results/audit.jsonl`, `results/access.json`, `results/pii.json` (`errors`), `docs/LEGAL_NOTES.md`.

Đối chiếu từ `results/audit.jsonl` và `results/access.json`, yêu cầu `req-01` (`agent_north` đọc `orders_agent` vùng `NORTH`) được `ALLOW` (`reason = "ALLOW_REGION"`, `sql_calls = 1`, trả 1 hàng đã che `n***@orders.invalid` và `[PHONE]`), trong khi `req-03` (`agent_north` đòi đọc vùng `SOUTH`) bị `DENY` (`reason = "REGION_DENIED"`, `sql_calls = 0`, `row_count = 0`). Trên bộ kiểm `results/pii.json`, detector đạt `precision = 1.0`, `recall = 1.0` (`tp = 78`, `fp = 0`, `fn = 0`, `errors = []`) nên không có lỗi nhầm hay bỏ sót; khi detector bỏ sót giá trị không theo mẫu như họ tên, nhãn `restricted` trong `contracts/customers.odcs.yaml` cùng projection thu hẹp của view `serving.orders_agent` và cơ chế lọc vùng của PEP vẫn ngăn agent truy cập bảng gốc. Căn cứ Luật 91/2025/QH15 (Điều 2 khoản 1, Điều 3 khoản 2–4, Điều 14) và Nghị định 356/2025/NĐ-CP (Điều 3 khoản 1, 7, 11; Điều 9 khoản 2), cần bảo vệ `full_name`, `email`, `phone`, `national_id` (`restricted`) và `customer_id` (`internal`, có thể liên kết cá nhân); view đã loại bỏ các trường định danh trực tiếp và che email/ghi chú, nhưng `order_id` và `masked_email` vẫn cho phép liên kết gián tiếp nên chưa phải khử nhận dạng hoàn toàn. Đề xuất giữ `quarantine` tối đa 30 ngày cho đối soát/phát lại rồi xóa an toàn khi hết mục đích (Luật 91 Điều 14, Nghị định 356 Điều 9), riêng hồ sơ vi phạm giữ tối thiểu 5 năm sau ngày khắc phục (Nghị định 356 Điều 29 khoản 1) trừ khi có `legal_hold`.
