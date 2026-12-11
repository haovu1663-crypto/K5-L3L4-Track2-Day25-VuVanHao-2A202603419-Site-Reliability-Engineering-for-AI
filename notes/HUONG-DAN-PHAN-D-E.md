# Hướng dẫn viết Phần D và Phần E của REPORT

Số liệu chính thức lấy từ lần chạy `py lab.py all` cuối (commit `383910f`, harness gốc).
Một số số liệu ở Phần E được tính thêm bằng cách phát lại đúng dòng thời gian 30 ngày của lab (`lab.synth_timeline()`, cùng `seed`). Mình ghi rõ chỗ nào là số tính thêm.

Tài liệu chỉ có **dữ liệu và câu hỏi**. Nhận định, lựa chọn, runbook và postmortem bạn tự viết.
Công thức mỗi mục: khẳng định → số liệu (kèm đường dẫn) → cơ chế → đánh đổi hoặc giới hạn.

---

# PHẦN D: Capacity, đầu gối, Little's law

## Bối cảnh

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| Các bước tải | 4, 8, 12, 16, 20, 24, 28 req/s; mỗi bước 6 s | [lab.py:236](../lab.py#L236) |
| Tải chia cho | 3 tenant `shop`, `bank`, `batch`, mỗi tenant 1/3, mỗi tenant một key | [lab.py:245](../lab.py#L245) |
| Định nghĩa goodput | `good_rate × requests ÷ 6` (request đạt SLO mỗi giây) | [lab.py:250](../lab.py#L250) |
| Định nghĩa đầu gối | bước **đầu tiên** có `good_rate` < 0,99 (`first_step_below_slo_rps`) | [lab.py:260](../lab.py#L260) |
| Tải open-loop | thời điểm gửi được lên lịch trước bằng `expovariate`, không chờ response | [lab.py:95-102](../lab.py#L95-L102) |
| Slot decode | `main-large` 6, `fallback-small` 12 | [vlab/provider.py:32-33](../vlab/provider.py#L32-L33) |
| TPOT danh nghĩa; số token ra | 8 ms; 32 token, tức 31 khoảng giữa các token | `vlab/provider.py:32`, `results/baseline.requests.jsonl` |
| W khi không xếp hàng | `total_ms` trung bình ≈ 396 ms | `results/baseline.requests.jsonl` |
| Mục tiêu tự kiểm | goodput ở 28 req/s ≥ 80% `max_goodput_rps` | [CHECKPOINTS.md](../CHECKPOINTS.md) |

## D1. Đầu gối trước và sau, goodput theo offered

### Dữ liệu

| offered | **starter**: goodput / p50 / p95 TTFT / success / good | **bản nộp**: goodput / p50 / p95 TTFT / success / good |
|---|---|---|
| 4 | 3,5 / 110 / 157 / 1,0 / 1,0 | 3,5 / 110 / 157 / 1,0 / 1,0 |
| 8 | 6,33 / 125 / 203 / 1,0 / 1,0 | 6,33 / 125 / 172 / 1,0 / 1,0 |
| 12 | 11,83 / 157 / 422 / 1,0 / 1,0 | 11,83 / 156 / 375 / 1,0 / 1,0 |
| 16 | 16,0 / 578 / 828 / 1,0 / 0,914 | 17,33 / 515 / 750 / 1,0 / 0,991 |
| 20 | 7,17 / 953 / 1703 / 1,0 / 0,371 | 14,33 / 547 / 844 / 0,853 / 0,741 |
| 24 | 6,83 / 1141 / 3172 / 1,0 / 0,283 | 16,0 / 297 / 828 / 0,703 / 0,662 |
| 28 | **3,0** / 2766 / 5328 / **1,0** / 0,102 | **16,5** / 328 / 813 / 0,605 / 0,559 |

Nguồn: `results/before/ramp.csv`, `results/ramp.csv`.

| | starter | bản nộp |
|---|---|---|
| `first_step_below_slo_rps` | 16 | **20**; các lần chạy trước của cùng cấu hình là 16 |
| `max_goodput_rps` | 16,0 | 17,33 |
| goodput ở 28 ÷ max | 3,0 ÷ 16,0 | 16,5 ÷ 17,33 |

Nguồn: `results/before/ramp_meta.json`, `results/ramp_meta.json`.

Dữ liệu từ các lần chạy trước của cùng cấu hình (đo khi `lab.py` bị sửa, chỉ dùng cho xu hướng): bước 16 req/s có lúc good 0,905 và p95 843 ms (`results/exp-tune4-1/ramp.csv`), có lúc good 0,610 và p95 1125 ms (lần chạy `lab.py all` trước).

### Câu hỏi

1. Đầu gối trước và sau là bao nhiêu? Vì sao bản nộp lần này ra **20** nhưng các lần chạy trước ra 16? Bước 16 có good 0,9905, sát ngưỡng 0,99 đến mức nào? Có nên báo cáo đầu gối như **một vùng** thay vì một con số không?
2. Sau đầu gối, goodput của starter **sụp** (16 → 7,17 → 6,83 → 3,0), còn của bản nộp **phẳng** quanh 14–17. Mô tả cơ chế của từng đường.
3. Starter có `success_rate` = **1,0 ở mọi bước**, kể cả 28 req/s, mà goodput vẫn sụp. Vì sao? Liên hệ với C2: "thành công" so với "đạt SLO".
4. Ở bản nộp, success giảm (0,853 → 0,703 → 0,605) nhưng p95 giữ quanh 800 ms. Phần request bị từ chối đi đâu: 429 của token bucket hay 503 của shed? Gợi ý: ở bước 28, mỗi tenant gửi khoảng 9,3 req/s, so với `tenant_rate_per_s` = 10 và bất đẳng thức burst ở C1.
5. p50 TTFT của bản nộp ở bước 24–28 (297–328 ms) **thấp hơn** ở bước 16–20 (515–547 ms). Vì sao tải cao hơn mà request được nhận lại nhanh hơn?
6. Bạn đạt mục tiêu tự kiểm không? Tính tỉ lệ goodput ở 28 so với `max_goodput_rps` cho cả hai bản.
7. Nếu vẽ goodput theo offered (đường y = x là lý tưởng), bạn mong thấy hình gì? Bạn có thể vẽ bảng ASCII hoặc chỉ mô tả.

## D2. Kiểm Little's law

### Dữ liệu

Little's law: **L = λ × W**. Gợi ý ước lượng W cho request thành công: W ≈ TTFT p50 + 31 × 8,58 ms ≈ TTFT p50 + 266 ms.

| offered | λ = goodput (bản nộp) | TTFT p50 (ms) | W ước lượng (ms) | L = λ × W |
|---|---|---|---|---|
| 4 | 3,5 | 110 | ? | ? |
| 8 | 6,33 | 125 | ? | ? |
| 12 | 11,83 | 156 | ? | ? |
| 16 | 17,33 | 515 | ? | ? |
| 20 | 14,33 | 547 | ? | ? |
| 24 | 16,0 | 297 | ? | ? |
| 28 | 16,5 | 328 | ? | ? |

Các mốc để so: 6 slot `main-large`; `max_inflight` = 18; capacity 6 ÷ 0,396 ≈ 15 req/s; mỗi request vượt số slot làm request mới chờ thêm khoảng W ÷ 6 ≈ 66 ms.

### Câu hỏi

1. Điền hai cột còn thiếu. Ở bước nào L vượt 6? Khi đó phần dư đi đâu? So với sự thay đổi của TTFT p50 ở cùng bước.
2. Đi theo chiều ngược lại: 6 slot, W ≈ 0,396 s thì λ tối đa bao nhiêu? Có khớp với đầu gối đo được (16–20) và "capacity ~15" lab in ra không?
3. Vì sao `max_goodput_rps` (17,33) lại **nhỉnh hơn** 15? Gợi ý: `fallback-small` có 12 slot nhưng chỉ dùng khi model chính lỗi hoặc breaker mở; ngoài ra có dao động của tải Poisson trong 6 s và độ phân giải đồng hồ (Phần A).
4. L ở bước 16 so với `max_inflight` = 18 thì sao? Trần có đang chặn không?
5. Little's law chỉ đúng khi hệ thống ở **trạng thái ổn định**. Mỗi bước chỉ dài 6 s. Điều đó làm ước lượng sai lệch theo hướng nào?
6. Bạn đang ước lượng W từ p50. Dùng trung bình thì khác thế nào? Lab không ghi `total_ms` cho ramp, nên đây là giới hạn của dữ liệu. Hãy ghi nhận điều đó.

## D3. Số replica cho 60 req/s và giả định

### Dữ liệu

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| `max_goodput_rps` của 1 replica | 17,33; starter 16,0 | `results/ramp_meta.json` |
| goodput ổn định sau đầu gối | 14,33 – 16,5 | `results/ramp.csv` |
| capacity theo Little | ≈ 15 req/s (6 slot `main-large`) | D2 |
| ITPM mỗi key | ≈ 13,9 req/s với prompt 72 token | `vlab/provider.py:35` |
| Token bucket theo process | N replica → tenant được N × rate | C3 |

### Câu hỏi

1. Một replica phục vụ được bao nhiêu req/s **trong SLO**? Bạn dùng `max_goodput_rps`, mức goodput ổn định, hay một mức thấp hơn để có biên? Vì sao?
2. 60 chia cho con số đó là bao nhiêu? Làm tròn lên, rồi có cộng N+1 (để chịu được một replica chết hoặc đang deploy) không?
3. **Thêm replica gateway có tăng capacity không?** Nút thắt thật nằm ở gateway hay ở **provider**: 6 slot của `main-large` là của gateway hay của provider? Nếu N gateway cùng gọi một provider thì sao? Câu trả lời này thay đổi phép chia ở câu 2 thế nào?
4. ITPM tính theo **key**. 60 req/s chia cho mấy tenant? Mỗi key có vượt 13,9 req/s không?
5. Liệt kê các giả định, rồi nêu giả định nào dễ sai nhất trong thực tế:
   - tải chia đều giữa các replica;
   - prompt cùng độ dài 72 token;
   - không có chaos;
   - token bucket toàn cục (C3);
   - provider mở rộng tuyến tính.

---

# PHẦN E: Cảnh báo, runbook, postmortem

## Bối cảnh

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| Budget | 1 − 0,99 = 0,01 | `submission/slo.json` |
| Burn rate trong cửa sổ w | (lỗi ÷ request trong w phút) ÷ 0,01 | [lab.py:316-319](../lab.py#L316-L319) |
| Luật **bắn** ở phút m | burn(cửa sổ dài) > ngưỡng **và** burn(cửa sổ ngắn) > ngưỡng | [lab.py:325](../lab.py#L325) |
| **Bắt được** sự cố | luật bắn trong khoảng [bắt đầu, kết thúc + 60 phút), đúng mức độ page hoặc ticket | [lab.py:347](../lab.py#L347) |
| **Page nhiễu** | mỗi đợt bắn của luật `page` nằm ngoài mọi khoảng sự cố | [lab.py:357-362](../lab.py#L357-L362) |
| Lưu lượng | ngày (8h–22h) ≈ 300 req/phút, đêm ≈ 80 req/phút | [lab.py:297](../lab.py#L297) |
| Nhiễu | 6 spike 1 phút ở 5% lỗi; nền 0,1% | [lab.py:275-276](../lab.py#L275-L276) |
| 30 ngày | 43 200 phút = 720 giờ | |

## E1. Ngưỡng và % budget mỗi luật

### Dữ liệu: luật của bạn (`submission/alerts.json`)

| Luật | severity | dài / ngắn (phút) | burn | % budget "cho phép" trước khi bắn = burn × dài ÷ 43 200 |
|---|---|---|---|---|
| fast-burn | page | 60 / 5 | 14,4 | ? |
| slow-burn | page | 360 / 30 | 6 | ? |
| chronic | ticket | 4320 / 360 | 1 | ? |

### Dữ liệu: sự cố và kết quả (`results/alerts.json`, [lab.py:267-276](../lab.py#L267-L276))

| Sự cố | Bắt đầu (phút) | Thời lượng | Tỉ lệ lỗi | Burn = tỉ lệ ÷ 0,01 | Budget đã tiêu | Cần | Kết quả |
|---|---|---|---|---|---|---|---|
| fast_burn | 7800 | 60 phút | 25% | ? | 4,66% | page | page sau **34** phút |
| slow_burn | 17 400 | 360 phút | 8% | ? | 2,40% | page | page sau **273** phút |
| blip | 29 700 | 3 phút | 30% | ? | 0,29% | không gì | không bắn ✓ |
| chronic | 36 000 | 4320 phút | 2% | ? | 19,13% | ticket | ticket sau **2200** phút, không page ✓ |
| 6 spike | — | 1 phút | 5% | ? | — | không gì | `noise_pages` = 0 ✓ |

### Dữ liệu tính thêm: burn đỉnh theo từng cửa sổ, trong khoảng sự cố + 60 phút

Phát lại `lab.synth_timeline()`:

| Sự cố | đỉnh 5 phút | đỉnh 60 phút | đỉnh 360 phút | đỉnh 4320 phút |
|---|---|---|---|---|
| fast_burn | 26,6 | 25,0 | 6,6 | 0,6 |
| slow_burn | 12,3 | 8,7 | 8,0 | 0,4 |
| blip | 18,7 | **1,6** | 0,4 | 0,1 |
| chronic | 4,1 | 2,6 | 2,1 | 2,0 |

### Dữ liệu tính thêm: các đợt bắn, có và không có cửa sổ ngắn

| Luật | Đợt bắn thật (dài **và** ngắn), phút | Nếu chỉ dùng cửa sổ dài, phút |
|---|---|---|
| fast-burn | 7834 → 7861 | 7834 → **7883** |
| slow-burn | 7853 → 7881 *(trong `fast_burn`)*; 17 673 → 17 761 | 7853 → 7888; 17 673 → **17 787** |
| chronic | 38 200 → 40 575 | 38 200 → **42 746** |

Toàn bộ 30 ngày: 9 378 150 request, 35 843 lỗi, nên burn trung bình 30 ngày ≈ **0,38**.

### Câu hỏi

1. Điền cột burn và cột % budget. Luật nào được thiết kế để bắt sự cố nào? Vì sao luật `fast-burn` lấy đúng **14,4**? Liên hệ với A3: 2% budget mỗi giờ.
2. `blip` có burn 30, **cao hơn** `fast_burn` (25). Cơ chế nào giúp luật bỏ qua nó? Dùng bảng burn đỉnh: 1,6 ở cửa sổ 60 phút so với ngưỡng 14,4. Tính tay: 30 × 3 ÷ 60 = ?
3. Spike 5% trong 1 phút: burn đỉnh ở cửa sổ 5 phút xấp xỉ bao nhiêu? Vì sao không luật nào bắn?
4. **Độ trễ page** giải thích bằng tỉ số ngưỡng ÷ burn:
   - `fast_burn`: 14,4 ÷ 25 ≈ ? của cửa sổ 60 phút ≈ ? phút. So với 34 phút đo được.
   - `slow_burn`: 6 ÷ 8 = ? của 360 phút ≈ ? phút. So với 273 phút. Page đến khi sự cố đã đi được bao nhiêu % thời lượng? Page đó còn hữu ích không?
   - Muốn page `slow_burn` sớm hơn thì đổi gì: hạ ngưỡng, rút ngắn cửa sổ dài? Rủi ro với `blip`, spike và nền là gì?
5. **Vai trò cửa sổ ngắn:** so cột "đợt bắn thật" với cột "chỉ dùng cửa sổ dài". Sự cố `fast_burn` kết thúc ở phút 7860. Không có cửa sổ ngắn thì page kéo dài thêm bao lâu? Với `chronic` thì sao? Vì sao đó là điều xấu với người trực?
6. Luật `slow-burn` **cũng bắn trong `fast_burn`** (7853 → 7881). Đây là nhiễu hay hành vi đúng? Một người trực nhận 2 page cho cùng một sự cố thì cần cơ chế gì, ví dụ gộp hoặc ức chế cảnh báo?
7. Vì sao `chronic` nên là **ticket** chứ không phải page, dù tiêu tới 19% budget? Ticket đến sau 2200 phút (≈ 37 giờ) có chấp nhận được không?
8. Burn trung bình 30 ngày ≈ 0,38, tức tháng này dùng khoảng bao nhiêu % budget? Tính tổng 4 sự cố đã tiêu (4,66 + 2,40 + 0,29 + 19,13). Phần còn lại là nền.
9. Bộ luật của bạn khác bộ luật mẫu trong Google SRE Workbook ở đâu? Workbook dùng 3 mức: 14,4 / 6 / 1 với cửa sổ 1 giờ / 6 giờ / 3 ngày. Bạn có lý do nào để chỉnh, hay giữ nguyên vì đã đạt?

## E2. Runbook cho cảnh báo page nhanh (`fast-burn`)

### Dữ liệu: tín hiệu có sẵn trong hệ thống của bạn

| Tín hiệu | Ở đâu | Ý nghĩa |
|---|---|---|
| `reason` của từng request | `*.requests.jsonl` | `provider_503` (provider lỗi), `provider_429` (chạm ITPM), `provider_504` (timeout), `breaker_open`, `tenant_rate_limit`, `shed`, `bad_api_key` |
| `status`, `attempts`, `fallback`, `model` | `*.requests.jsonl` | retry nhiều không? đang chạy trên model dự phòng không? |
| `fallback_share`, `mean_attempts`, `amplification` | `results/*.json` | tỉ lệ dùng fallback, khuếch đại tải lên provider |
| Span `gen_ai.request.model`, `gen_ai.response.model`, `gen_ai.usage.input_tokens`, `http.response.status_code`, `app.tenant`, `app.attempts` | `*.spans.jsonl` | lọc theo model, tenant, status |
| Đòn bẩy trong `policy.py` | `CONFIG` | `fallback_model`, `max_attempts`, `breaker_*`, `tenant_rate_per_s`, `tenant_burst`, `max_inflight`, `SHED_P95_TTFT_MS` |
| Lệnh có sẵn | `make serve` | gateway `:8025`, provider `:9100` để thử bằng `curl` |

Mẫu hình đã đo ở các phần trước, dùng làm "chữ ký" chẩn đoán:

| Nguyên nhân | Chữ ký | Phần |
|---|---|---|
| Provider lỗi 5xx ngẫu nhiên | `provider_503`, `attempts` tăng, amp ≈ 1,3 | B, `errors` |
| Model chính sập | `fallback_share` ≈ 1, `breaker_open`, p95 thấp nhưng câu trả lời từ model nhỏ | B, `outage` |
| Chạm ITPM | `provider_429`, `breaker_open`, p95 > 1 s, fallback không cứu | B, `ratelimit` |
| Một tenant quá tải | `tenant_rate_limit` dồn vào một `app.tenant`, có thể kèm `shed` | C |

### Khung gợi ý (tự viết nội dung)

*Triệu chứng → Xác nhận (5 phút đầu) → Chẩn đoán theo nhánh → Giảm thiểu → Leo thang → Xác nhận hồi phục và đóng.*

### Câu hỏi

1. Người trực nhận page lúc 3 giờ sáng. Việc **đầu tiên** là gì để biết sự cố còn đang diễn ra hay đã qua? Gợi ý: burn của cửa sổ ngắn.
2. Lọc gì, theo trường nào, để phân biệt nhanh 4 nguyên nhân trong bảng chữ ký? Viết thành các bước kiểm tra cụ thể.
3. Với mỗi nguyên nhân, đòn bẩy giảm thiểu nào có sẵn, và cái giá của nó là gì? Ví dụ: bật hoặc chuyển fallback (chất lượng thấp hơn), hạ `tenant_rate_per_s` (chặn khách hàng thật), hạ `max_inflight` (từ chối nhiều hơn).
4. Khi nào leo thang: lên provider (nếu 5xx kéo dài hoặc ITPM), lên trưởng nhóm, lên khách hàng? Sau bao nhiêu phút?
5. Tiêu chí đóng sự cố là gì: burn cửa sổ ngắn dưới ngưỡng trong X phút, `good_rate` hồi về mức nào?
6. Runbook phải dùng được bởi người **không viết ra hệ thống**. Mỗi bước có lệnh hoặc truy vấn cụ thể chưa?

## E3. Postmortem sự cố `fast_burn` (≤ 1 trang)

### Dữ liệu

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| Bắt đầu | phút 7800 = ngày 6 (đếm từ ngày 1), 10:00 | `results/alerts.json`; 7800 = 5 × 1440 + 600 |
| Kết thúc | phút 7860 = ngày 6, 11:00 | |
| Tỉ lệ lỗi | 25% | [lab.py:270](../lab.py#L270) |
| Request / lỗi trong 60 phút | 17 546 / 4 385 (tính thêm từ `synth_timeline`) | |
| Budget đã tiêu | 4,66% | `results/alerts.json` |
| Page đầu tiên | phút 7834 = 10:34 (trễ 34 phút) | `results/alerts.json`, bảng đợt bắn |
| Page `fast-burn` tắt | phút 7861 = 11:01 | bảng đợt bắn |
| Luật `slow-burn` cũng bắn | 7853 → 7881 (10:53 → 11:21) | bảng đợt bắn |
| Nguyên nhân gốc | **không có trong dữ liệu**: sự cố được mô phỏng | |

### Khung gợi ý

*Tóm tắt · Tác động (số liệu) · Dòng thời gian · Nguyên nhân gốc · Điều gì đã tốt / chưa tốt · Hành động khắc phục (người phụ trách, hạn, cách đo).*

### Câu hỏi

1. Tác động: bao nhiêu request lỗi, bao nhiêu phần trăm người dùng trong giờ đó, bao nhiêu % budget tháng? Vì sao 4,66% lại cao hơn công thức theo thời gian 60 × 25% ÷ 432 ≈ 3,5%? (Bạn đã trả lời ở A3.)
2. Trong 34 phút trước khi page, đã mất khoảng bao nhiêu request lỗi và bao nhiêu % budget? Có hành động khắc phục nào cho **độ trễ phát hiện** không?
3. Dòng thời gian: phần nào là dữ liệu (bắt đầu, page, kết thúc) và phần nào là giả định (người trực nhận page, chẩn đoán, giảm thiểu)? Ghi rõ "giả định" cho phần không có dữ liệu.
4. Nguyên nhân gốc không có sẵn. Bạn viết phần này thế nào cho trung thực? Ví dụ: nêu giả thuyết khớp với chữ ký nào trong bảng E2, và dữ liệu nào cần thu thêm để xác nhận.
5. "Blameless": viết về hệ thống và quy trình ("cảnh báo đến sau 34 phút vì…"), không viết về người ("người trực phản ứng chậm"). Rà lại từng câu.
6. Hành động khắc phục phải **cụ thể và đo được**, liên hệ được với một hook trong `policy.py`, một luật trong `alerts.json`, hoặc một hạn chế đã phát hiện:
   - retry đi vòng qua breaker (B);
   - 429 làm mở breaker (B3);
   - shed không biết tenant (C2);
   - token bucket theo process (C3).
7. Sự cố này có làm luật `slow-burn` bắn trùng không? Có cần thêm hành động về gộp cảnh báo không?

---

## Kiểm tra trước khi nộp

- [ ] D1 có bảng hoặc mô tả goodput trước/sau, đầu gối hai bản, giải thích sụp so với phẳng, và nhận xét đầu gối dao động 16–20.
- [ ] D2 có ít nhất một phép tính L = λ × W đầy đủ và so với 6 slot.
- [ ] D3 có phép chia ra số replica, dự phòng N+1, và giả định "nút thắt ở provider".
- [ ] E1 có % budget cho từng luật, burn từng sự cố, và giải thích độ trễ page bằng tỉ số ngưỡng ÷ burn.
- [ ] E2 dùng được bởi người không viết hệ thống: có bước, có trường dữ liệu cụ thể, có tiêu chí đóng.
- [ ] E3 ≤ 1 trang, blameless, ghi rõ phần nào là giả định, hành động khắc phục đo được.
- [ ] Không còn ô `_(điền)_`; chạy `py -m labkit`.
