# Báo cáo Day 25: SRE cho dịch vụ LLM

Họ tên: Vũ Văn Hảo · MSSV: 2A202603419 · Máy đo (CPU, số lõi, OS, Python): 13th Gen Intel Core i7-13700H, 14 lõi vật lý / 20 luồng, Windows 11 Home, Python 3.12.10

Lab chạy bằng Python **3.12.10**, theo `meta.python` trong mọi tệp `results/*.json` (ví dụ `results/baseline.json`). `py --version` báo 3.13.15 vì đó là bản mặc định của trình khởi chạy `py`; nhưng `lab.py` dòng 1 có shebang `#!/usr/bin/env python3` nên `py` chọn bản 3.12 (máy có 3.13 và 3.12, `py -0p`), còn `check_setup.py` không có shebang nên chạy bằng 3.13. Phiên bản này quyết định độ phân giải đồng hồ đo (xem A1 và A2).

Mọi số liệu dẫn kèm đường dẫn tệp trong `results/`.

---

## Phần A: SLI, SLO và baseline

**A1.** SLI đã chọn và lý do tách TTFT/TPOT.

SLI chính thức là 2, khớp với `slo.json`. SLI 1, availability: tỉ lệ request có `status == 200` trên tổng request (`success_rate`), mục tiêu ≥ 0,99. SLI 2, độ trễ: p95 của TTFT trên request thành công, mục tiêu ≤ 800 ms. `good_rate` (thành công **và** TTFT ≤ 800 ms) không phải SLI thứ ba mà là chỉ số kiểm tra chéo, không có mục tiêu hay error budget riêng. Mình giữ nó vì p95 chỉ tính trên request thành công nên một request lỗi không làm p95 xấu đi, và `success_rate` đơn lẻ không thấy request chậm; `good_rate` gộp cả hai theo từng request nên bắt được kiểu hỏng mà hai SLI trên bỏ sót (ví dụ fairness starter: success 1,0 nhưng good 0,11). SLO là mục tiêu nội bộ, SLA là cam kết có hậu quả hợp đồng. **Quyết định: giữ nguyên `slo.json`** (`ttft_p95_ms` = 800, `availability` = 0,99, cửa sổ 30 ngày), vì đây là mức đã ký trong đề bài (`README.md` dòng 12, 18) và kỹ sư không tự ý đổi; nếu đổi thì phải chạy lại `py lab.py all` do mọi kết quả chấm theo tệp này (`lab.py` → `slo_cfg`). 800 ms là hợp lý: baseline p95 = 172 ms, còn dư ≈ 4,6 lần (800 ÷ 172), và chỗ sát ngưỡng nằm ở tải chứ không phải ở ngưỡng quá lỏng (bước 16 req/s có p95 = 750 ms, `results/ramp.csv`). Muốn có biên an toàn thì đặt mục tiêu **nội bộ** chặt hơn SLA, ví dụ p95 ≤ 600 ms (75% của 800 ms), dùng để cảnh báo sớm thay vì sửa `slo.json`. Cái giá: ở 16 req/s p95 đã là 750 ms > 600 ms nên phải thêm replica hoặc shed sớm hơn, tốn chi phí và từ chối thêm request.

TTFT đo từ lúc gateway nhận request (`t0`, `vlab/gateway.py:114`) đến token đầu tiên (`rec["ttft_ms"]`, dòng 159), nên gồm hàng đợi slot, retry, backoff và prefill. TPOT là thời gian trung bình giữa hai token liên tiếp sau token đầu: `tpot_ms = (last − first) × 1000 ÷ (n_out − 1)` (`vlab/gateway.py:161`). Mẫu số là `n_out − 1` vì `n_out` token chỉ có `n_out − 1` khoảng cách từ token đầu đến token cuối (token đầu đã tính vào TTFT), nên TPOT chỉ có khi `n_out > 1`. Người dùng chatbot cảm nhận TTFT là "nó có phản hồi chưa", còn TPOT là "chữ chảy ra nhanh hay chậm", và hai chỉ số có nguyên nhân khác nhau: TTFT tăng do xếp hàng, retry, backoff; TPOT tăng do model/provider chậm. Chỉ đo `total_ms` thì không biết tăng do hàng đợi hay do câu trả lời dài (20 token so với 500 token không so sánh công bằng được). Trong baseline TPOT p50 ≈ 8,55 ms và p95 ≈ 8,58 ms gần như bằng nhau, còn TTFT p50 = 125 ms và p95 = 172 ms chênh 37,6% (≈ 1,38 lần). TTFT biến động vì hàng đợi và tải Poisson; mock đặt TPOT hằng số 0,008 s mỗi token (`vlab/provider.py:32`) nên không có lý do để tốc độ sinh token biến động. Nhưng con số TPOT đo được bị **đồng hồ đo** quyết định nhiều hơn tốc độ sinh token: cả 136 request chỉ cho ra **3 giá trị TPOT** (8,06 ms ở 32 request, 8,55 ms ở 46, 8,58 ms ở 58; `results/baseline.requests.jsonl`), tức (last − first) ≈ 250, 265 và 266 ms cho 31 khoảng giữa các token. Gateway đo bằng `time.monotonic()` (`vlab/gateway.py:99, 114`); trên Python 3.12.10 ở Windows đồng hồ này là `GetTickCount64()` với độ phân giải **15,625 ms** (`time.get_clock_info('monotonic')`; Python 3.13 dùng `QueryPerformanceCounter`, 1e-7 s), nên 250 ms = 16 bước còn 265–266 ms = 17 bước. Thời gian thật của 31 token vì vậy nằm giữa 16 và 17 bước, tức 250–266 ms, hay ≈ 8,06–8,57 ms mỗi token. So với 8 ms danh nghĩa, chi phí thêm thật (`time.sleep` ngủ không ít hơn yêu cầu, độ trễ lập lịch, ghi và đọc một dòng SSE) nằm trong khoảng ≈ 0,06–0,57 ms mỗi token (≤ 7%); dụng cụ này không thu hẹp thêm được. Vì thế kết luận "p50 ≈ p95" chỉ đứng vững ở mức yếu hơn: TPOT không dao động quá **một bước đồng hồ** (≈ 0,5 ms mỗi token), khớp với việc mock đặt hằng số. Chênh 0,03 ms giữa 8,55 và 8,58 nhỏ hơn nhiều so với một bước nên không mang thông tin về hệ thống. TTFT cũng chỉ có 15 giá trị khác nhau vì cùng nguyên nhân (A2).

**A2.** p95 TTFT tự tính so với `results/baseline.json`.

Lệnh `py scripts/p95.py results/baseline.requests.jsonl` cho p95 = **172,0 ms** (136 request thành công trên tổng 137; nearest-rank và nội suy đều ra 172,0 ms), trùng hoàn toàn với `baseline.json` → `ttft_ms.p95` = **172,0 ms** (chênh 0,0 ms). Cách tính là **nearest-rank**, không nội suy: sắp xếp tăng dần rồi lấy phần tử ở chỉ số `min(len − 1, int(q × len))` (`vlab/gateway.py:41-45`). Hai cách tính chỉ lệch nhiều khi có ít mẫu hoặc khi hai giá trị liền kề cách xa nhau; ở đây chúng khớp vì các giá trị sắp xếp quanh chỉ số 129 **bằng hệt nhau** (… 171, 172, 172, 172, 172, 172, 219, 219, 234, 235, 281; năm giá trị 172 nằm ở chỉ số 126–130), chứ không phải vì dữ liệu mịn. Cả 136 giá trị TTFT chỉ có 15 giá trị khác nhau, cách nhau khoảng 15–16 ms (125, 141, 156, 172, 188…), khớp với độ phân giải của đồng hồ `time.monotonic()` của Python 3.12 trên Windows (`GetTickCount64`, 15,625 ms; `py -3.12 -c "import time; print(time.get_clock_info('monotonic'))"` cho `resolution=0.015625`). Hệ quả là p95 chỉ nhận một số ít giá trị rời rạc, độ chính xác thực tế khoảng ±16 ms, và chênh lệch dưới một bước (ví dụ 172 so với 175 ms) không đáng tin; p95 chỉ nhảy từ 172 lên 219 ms (một bước 47 ms) khi số request ≥ 219 ms tăng từ 5 lên 7, tức phải có thêm **2** request chậm trong 136 thì phần tử ở chỉ số 129 mới thành 219; một request lẻ chưa đủ.

Lab chỉ tính TTFT trên request `status == 200`, nên request 429 duy nhất của baseline không vào p95. Khi lỗi nhiều, p95 có thể đẹp giả vì chỉ còn request thành công; `success_rate` và `good_rate` bù cho điểm mù này. Với n = 136 request thành công, p95 là phần tử ở chỉ số 129, tức request chậm thứ 7 từ trên xuống (136 × 0,05 = 6,8), còn p99 chỉ xấp xỉ request chậm thứ 1–2 (136 × 0,01 ≈ 1,4), nên p99 rất nhạy với một điểm ngoại lai. Lab dùng tải open-loop. Nếu đo closed-loop (client chờ xong mới gửi tiếp) thì khi hệ thống chậm, client tự gửi ít đi, nên p95 bị làm đẹp (coordinated omission): những request lẽ ra phải chờ lâu thì **không bao giờ được gửi, nên không được đo**.

**A3.** Error budget 30 ngày.

SLO availability 0,99 cho budget = 1% × 30 ngày × 1440 phút = **432 phút** (7,2 giờ). Ở 300 req/phút, đó là 432 × 300 = 129 600 request lỗi được phép (nếu lưu lượng luôn 300 req/phút). Mỗi ngày được 14,4 phút; con số 14,4 xuất hiện lại ở Phần E: burn rate 14,4× ăn 14,4 × 1 giờ ÷ 720 giờ = **2% budget mỗi giờ**.

SLI của lab đếm theo request (`success_rate`), không theo phút. Theo `lab.py` (300 req/phút ban ngày 8h–22h, 80 req/phút ban đêm), tổng lưu lượng 30 ngày ≈ 313 200 × 30 = 9 396 000 request, nên budget thực là ≈ 93 960 request lỗi. Một sự cố 10 phút lỗi 100% lúc 14h tốn 3 000 / 93 960 ≈ 3,2% budget, còn lúc 3h sáng chỉ 800 / 93 960 ≈ 0,85%: cùng độ dài nhưng tiêu budget chênh gần 4 lần. Đây là lý do `budget_consumed` trong `results/alerts.json` lệch so với công thức theo thời gian: với `fast_burn`, công thức theo thời gian cho 60 × 25% ÷ 432 ≈ 3,5%, còn `alerts.json` ghi 4,66% vì sự cố rơi vào 10h, giờ cao điểm. Baseline chạy 15 giây chỉ chứng minh hệ thống đạt SLO ở tải 8 req/s trong khoảng ngắn đó, với 1/137 request bị 429 (`success_rate` 0,9927, vẫn ≥ 0,99). Nó không chứng minh được SLO 30 ngày (cần tải thay đổi, sự cố, và hàng triệu request).

---

## Phần B: Resilience dưới chaos

**B1.** Bảng trước/sau theo từng hook. Mục tiêu: success ≥ 0,97 và amp ≤ 1,6.

| Thay đổi | errors: success / p95 (ms) / amp | outage: success / p95 (ms) / amp | ratelimit: success / good / p95 (ms) / amp |
|---|---|---|---|
| starter (`results/before/chaos.json`) | 0,768 / 172 / 1,0 | 0,0 / — / 1,0 | 0,852 / 0,852 / 188 / 1,0 |
| + fallback (`results/exp-fallback/chaos.json`) | 0,913 / 172 / 1,188 | 1,0 / 79 / 2,0 | 0,852 / 0,852 / 187 / 1,148 |
| + retry/backoff/breaker (`results/exp-policy-v1/chaos.json`) | 1,0 / 250 / 1,29 | 1,0 / 266 / 1,304 | 0,926 / 0,815 / 2172 / 1,469 |
| bản cuối (`results/chaos.json`) | 1,0 / 281 / 1,29 | 1,0 / 250 / 1,304 | 0,926 / 0,815 / 2125 / 1,457 |

Bản cuối đạt mục tiêu ở `errors` và `outage`. Dòng "+ retry/backoff/breaker" đổi **cùng lúc nhiều hook**, nên bảng này không tách được đóng góp riêng của từng hook trong ba hook đó. Giữa dòng đó và bản cuối, các hook Phần B không đổi; cái đổi là tham số Phần C và `request_timeout_s` (4,0 → 1,5 s), nên hai dòng gần giống nhau.

**`errors`.** Ở dòng "+ fallback", success tăng 0,768 → 0,913 vì request hỏng ở `main-large` có thêm một lần thử ở model dự phòng. Ở bản cuối, retry trên `main-large` thay vai trò này: fallback dùng 0/69 lần; 54 request thử 1 lần, 10 thử 2 lần, 5 thử 3 lần, tổng 89 lời gọi (amp 89 ÷ 69 = 1,29; `results/chaos-errors.requests.jsonl`). p95 tăng 172 → 281 ms vì request phải retry cộng thêm thời gian của lần hỏng và thời gian ngủ `backoff_delay` vào TTFT; vẫn còn cách ngưỡng 800 ms là 519 ms. Chênh lệch 250 so với 281 ms giữa hai dòng cuối chỉ khoảng hai bước timer (xem A2), mình không coi là khác biệt có ý nghĩa.

**`outage`.** Fallback-only có amp 2,0 vì request nào cũng gọi `main-large` (hỏng) rồi mới gọi dự phòng. Breaker đưa amp xuống 1,304: 62 request đi thẳng sang fallback (1 lần thử), 7 request thử 4 lần (3 lần `main-large` + 1 lần fallback), tổng 90 lời gọi (`results/chaos-outage.requests.jsonl`).

- Sàn lý thuyết: 69 lời gọi fallback + 5 lần lỗi để mở breaker + khoảng 4 probe half-open (mỗi `breaker_reset_s` = 2 s trong 10 s), mỗi probe một lời gọi: 78 ÷ 69 ≈ **1,13**.
- Số đo cao hơn: có 21 lời gọi `main-large` (90 − 69) thay vì 9. Đối chiếu theo thứ tự request (`correlation_id`), 7 request thử 4 lần là #1, #2, #3, #20, #34, #51, #62 (`results/chaos-outage.requests.jsonl`):
  - **#1–#3** vào khi breaker còn đóng. Breaker cần 5 lần lỗi liên tiếp mới mở, nhưng cả ba đã được cho qua, nên mỗi request gọi đủ 3 lần: 9 lời gọi thay vì 5.
  - **#20, #34, #51, #62** là 4 probe half-open, đúng bằng số probe dự tính. Chúng cách nhau 14, 17 và 11 request, trung bình 14, tức khoảng 2,0 s ở tốc độ trung bình 69 request / 10 s, khớp với `breaker_reset_s` = 2 s. Số request chỉ ước lượng được thời gian vì tải đến ngẫu nhiên.
  - **Mỗi probe gọi đủ 3 lần** vì gateway chỉ hỏi `allow()` một lần trước vòng retry (`vlab/gateway.py:143-166`). Lần đầu hỏng làm breaker mở lại, nhưng hai lần retry sau vẫn được gửi: 12 lời gọi thay vì 4.
  - Tổng 9 + 12 = 21, khớp với số đo.
- p95 tăng từ 79 ms lên 250–266 ms do chính 7 request này: chúng chiếm 10% số request, nhiều hơn 5% ở đuôi, và phải chờ backoff trước khi sang fallback. Phần lớn request còn lại đi thẳng sang model dự phòng. Cái giá của 100% success là toàn bộ câu trả lời đến từ model dự phòng nhỏ hơn.

**Hạn chế thiết kế: retry đi vòng qua breaker.** Breaker chỉ chặn request mới, không chặn các lần retry của request đã được cho qua. Trong `outage`, 12 trong 21 lời gọi `main-large` là phần dư so với sàn 9 lời gọi. Nên gọi `allow()` trước **mỗi** lần thử, hoặc ít nhất chỉ cho probe half-open thử một lần.

**`ratelimit`.** So với starter, success tăng 0,852 → 0,926 nhưng good giảm 0,852 → 0,815 và p95 tăng 188 → 2125 ms. `good_rate` = 66/81, đúng bằng số request thành công ngay lần đầu; cả 9 request phải retry đều có TTFT > 800 ms (`results/chaos-ratelimit.requests.jsonl`). Retry ở kịch bản này cứu được câu trả lời nhưng không cứu được SLO độ trễ (xem B3).

**B2.** Status được retry và lý do.

Danh sách retry: **408, 429, 500, 502, 503, 504** (`submission/policy.py` → `is_retryable`), `max_attempts` = 3, `request_timeout_s` = 1,5 s.

| Nhóm | Status | Lý do |
|---|---|---|
| Lần sau có thể khác | 408, 429, 500, 502, 503, 504 | Lỗi tạm thời phía provider, mạng hoặc hạn mức |
| Lần sau vẫn như cũ | 400, 401, 404 | Lỗi nằm ở request, khoá hoặc đường dẫn; retry chỉ tăng `amplification` và tải |

Trong lab, timeout hoặc lỗi mạng được quy thành 504, stream rỗng thành 502 (`vlab/gateway.py:104-109`). Chaos thực tế chỉ sinh ra 503 và 429 (`results/before/chaos.json` → `status_codes`), nên việc retry 500, 502, 504 **chưa được đo**. 408 cũng chưa được đo (`vlab/provider.py` không trả mã này); mình giữ nó vì theo ngữ nghĩa HTTP, request timeout là lỗi client được phép gửi lại.

- **429 và 503:** 429 kèm `retry-after` (`vlab/provider.py:162`), tức provider nói rõ nên chờ bao lâu. Khi không có thông tin đó (như với 503), client tự backoff có jitter.
- **504:** một lần timeout cộng một lần retry cho TTFT ít nhất 1500 ms + backoff + khoảng 125 ms, tức hơn 1,6 s, gấp đôi SLO 800 ms. Retry được thêm success, mất SLO độ trễ và tốn thêm tải.
- **Idempotency:** chat completion không đổi trạng thái dữ liệu nên gửi lại không gây hại nghiệp vụ, dù vẫn tốn thêm token và có thể ra câu trả lời khác. Nếu đã stream một phần cho người dùng rồi mới lỗi thì không nên tự retry, vì câu trả lời sẽ bị lặp hoặc chắp vá. "Tạo đơn hoàn tiền" không idempotent: retry có thể tạo hai đơn, cần idempotency key.
- **Vì sao 3 lần:** `max_attempts` tính riêng cho từng model, sau model chính gateway còn thử `fallback-small` (`ratelimit` có 1 request tới 6 lần). Nếu cả hai model lỗi 20% độc lập thì k = 2 cho **4 cơ hội**, xác suất thất bại 0,2^4 = 0,16% (kỳ vọng 0,11/69 request). Vậy khi fallback còn dùng được, **k = 2 cũng đủ** cho mục tiêu 0,97. Giả định độc lập có thể lạc quan: bản fallback-only (k = 1) đo 0,913, thấp hơn mức 0,96 theo lý thuyết (mẫu chỉ 69 request).

  Mình vẫn giữ k = 3 vì hai lý do. Thứ nhất, khi fallback không dùng được (breaker của nó cũng mở), chỉ còn model chính: k = 2 thất bại 4% (success khoảng 0,96, dưới mục tiêu), k = 3 thất bại 0,8%. Thứ hai, ở `errors`, lần thử thứ 3 vẫn nằm trên model chính, nên 5 request cần đến lần này nhận câu trả lời của `main-large` thay vì model nhỏ. Cái giá nằm ở `outage`: request lúc đầu và mỗi probe gọi `main-large` 3 lần thay vì 2 (xem B1), làm tăng amp và thời gian chờ trước khi sang fallback. k = 2 **chưa được đo**; amp đo được với k = 3 ở `errors` là 1,29, trong ngưỡng 1,6.

**B3.** Đánh đổi `retry-after` với TTFT ở `ratelimit`.

**Không retry nào vừa tôn trọng `retry-after` vừa kịp SLO.** `retry-after` nhỏ nhất là 1 s (`max(1, round(wait))`, `vlab/provider.py:162`), còn khoảng dư TTFT chỉ là 800 − 125 = 675 ms (`results/baseline.json`), và thời gian ngủ được tính vào TTFT. `backoff_delay` hiện chờ `max(jitter, min(retry_after, 1,0))`, tức luôn ≥ 1 s. Mặt trái của cap 1 s: nếu provider yêu cầu lâu hơn thì gateway gọi lại sớm và dễ nhận 429 lần nữa.

| Lựa chọn | success / good | amp và tải lên provider | Số liệu |
|---|---|---|---|
| (a) chờ `retry-after`, cap 1 s | 0,926 / 0,815 | 1,457 (118 lời gọi) | đã đo, `results/chaos.json` |
| (b) không retry 429 | dự kiến khoảng 0,85 / 0,85 | dự kiến thấp hơn (a) | chưa đo; tham chiếu gần nhất là `results/exp-fallback/chaos.json`: 0,852 / 0,852, amp 1,148 (chỉ gần đúng: bản đó có `max_attempts` = 1 và không có breaker) |
| (c) bỏ cuộc nếu `retry-after` > khoảng dư | như (b) | như (b) | chưa đo; vì 1 s > 675 ms nên trong lab (c) luôn bỏ cuộc |

**Lựa chọn của bản nộp: (a).** Với chatbot, mình coi một câu trả lời đến sau 1–2 giây vẫn tốt hơn một thông báo lỗi: success tăng 0,074, tức thêm 6/81 người dùng nhận được câu trả lời. Cái giá phải chấp nhận:

- good thấp hơn starter 0,037 (3 request);
- p95 2125 ms vi phạm SLO độ trễ, trong khi starter (188 ms) đạt;
- amp 1,457, sát ngưỡng 1,6;
- availability 0,926 vẫn dưới SLO 0,99.

Xét riêng theo SLO thì retry ở kịch bản này **không giải quyết được vấn đề**: nó đổi SLO độ trễ lấy availability mà availability vẫn không đạt (0,926 < 0,99). Mình giữ (a) vì lợi ích cho người dùng, không phải vì nó giúp đạt SLO; cách sửa gốc là không chạm ITPM (đoạn cuối mục này). Nếu ưu tiên SLO độ trễ hoặc giảm tải provider thì (c) hợp lý hơn.

**Breaker và 429.** Gateway ghi mọi status khác 200 là lỗi (`br.record(last_status == 200)`, `vlab/gateway.py:155`), nên chuỗi 429 liên tiếp có thể mở breaker `main-large` dù model không hỏng. Trong 6 request thất bại có 3 `provider_429` và 3 `breaker_open`. Fallback gần như không cứu được (`fallback_share` = 0,013) vì rate limit tính theo key, không theo model (`vlab/provider.py:158`). Đây là hạn chế của thiết kế: nên để breaker chỉ đếm lỗi sức khoẻ (5xx, timeout), còn 429 xử lý bằng điều tiết theo key.

**Tránh chạm ITPM.** Hạn mức là 15 000 token/phút ÷ 72 token mỗi request ≈ 3,5 req/s mỗi key, trong khi `shop` gửi 8 req/s (`lab.py:194`). Ở production, gateway nên giới hạn theo token cho từng key trước khi gửi (xem C3). Việc này giảm lời gọi 429 vô ích nhưng không tạo thêm capacity: muốn phục vụ hết 8 req/s phải giảm token mỗi request hoặc tăng hạn mức.

---

## Phần C: Công bằng giữa tenant và load shedding

Số chính thức lấy từ lần chạy `py lab.py all` cuối (commit `383910f`): `results/fairness.json`, `results/fairness.requests.jsonl`, `results/before/fairness.*`. Các thư mục `results/exp-c-v1/` và `results/exp-tune*/` là các lần thử tham số, **đo khi `lab.py` đang bị sửa ngoài ý muốn**, nên mình chỉ dùng chúng để nói về xu hướng.

**C1.** Cách chọn `tenant_rate_per_s`, `tenant_burst`.

**Bản nộp: `tenant_rate_per_s` = 10, `tenant_burst` = 10, `max_inflight` = 18, `SHED_P95_TTFT_MS` = 800.** Một bộ tham số dùng cho mọi tenant (`submission/policy.py` → `CONFIG`), nên nó phải thoả đồng thời tải của mọi kịch bản. Capacity ≈ 6 slot ÷ 0,396 s ≈ 15 req/s.

*Ba ràng buộc*

| Ràng buộc | Bất đẳng thức | Thay số bản nộp | Kết quả |
|---|---|---|---|
| (a) Không chặn `shop` ở baseline/chaos (8 req/s) | `burst + rate × w ≥ N_max(w)` với **mọi** w | xem bảng dưới | đạt gần hết, sát ở đuôi p99 |
| (b) Tải nhận vào ở fairness ≤ capacity | `rate + 5 ≤ 15` (ổn định); `[burst + rate × 10 + 36] ÷ 10 ≤ 15` (cả 10 s) | 10 + 5 = 15; 146 ÷ 10 = 14,6 | đạt, nhưng không còn dư |
| (c) Ramp bước 28 (≈ 9,3 req/s mỗi tenant) | `rate ≥ 28 ÷ 3` | 10 ≥ 9,3 | đạt về trung bình, không đạt ở cụm dồn |

`N_max(w)` là số request đến nhiều nhất trong một cửa sổ trượt w giây (p95 / p99, mô phỏng 2000 lần với cùng mô hình `expovariate` của lab):

| Cửa sổ w | `burst + rate × w` | baseline (8 req/s, 15 s) | chaos (8 req/s, 10 s) | fairness `shop` (5 req/s) | ramp 28, một tenant |
|---|---|---|---|---|---|
| 0,5 s | 15 | 13 / 14 | 12 / 14 | 9 / 10 | 13 / 14 |
| 1 s | 20 | 19 / 20 | 18 / 20 | 13 / 15 | 19 / 21 |
| 2 s | 30 | 29 / 32 | 29 / 31 | 20 / 22 | 31 / 34 |

*Vì sao trung bình 8 req/s là không đủ.* Request đến theo Poisson nên dồn cục. Lần thử 1 (rate 9, burst 8) có rate cao hơn trung bình, nhưng trong 1 s chỉ cấp được 8 + 9 × 1 = **17** token, trong khi p95 số request đến là **19**. Hai cửa sổ còn lại cũng thiếu (12,5 < 13 và 26 < 29). Kết quả là 6/137 request bị 429 ở baseline (`results/exp-c-v1/`).

*Chỗ sát của bản nộp.* Dư ở p95 là 2 / 1 / 1 request cho w = 0,5 / 1 / 2 s. Ở p99 là 1 / 0 / **−2**, nên w = 2 s là cửa sổ sát nhất: một cụm hiếm hơn p95 đủ làm cạn xô. Baseline bị 429 đúng **1/137** request ở mọi lần chạy, phù hợp với điều này: thời điểm đến sinh từ `seed`, nên cụm request đó lặp lại y hệt.

*Ramp bước 28: đạt trung bình nhưng vẫn có 429.* Ở w = 2 s, p95 số request đến của một tenant là 31, lớn hơn 30 mà xô cấp được (w = 1 s ở p99 cũng vậy: 21 > 20), nên thỉnh thoảng một tenant bị 429 dù trung bình chỉ 9,3 req/s. Với hệ thống đây là lợi: tổng 28 req/s đã vượt đầu gối (16–20), gọt bớt cụm dồn giúp hàng đợi ngắn hơn. Với tenant đó là hại, vì bị từ chối khi trung bình vẫn trong hạn mức, và request bị 429 không được tính là good. Mình chấp nhận vì việc này không dời đầu gối xuống từ bước 28; đầu gối do capacity quyết định (Phần D), còn token bucket với tổng hạn mức 30 req/s không thay được shed. Số 429 thực tế theo từng bước ramp mình chưa kiểm.

*Kiểm công thức ở fairness.* `noisy` được nhận tối đa `burst + rate × 10` = 10 + 100 = **110**. Đo được **109** nhận và 196 bị 429, trên tổng 305 (`results/fairness.requests.jsonl`). Mô hình xô token khớp với số đo.

*Burst lớn: lợi và hại.* Burst lớn hấp thụ cụm request của `shop` ở baseline. Nhưng ở fairness xô đầy lúc khởi động, nên trong giây đầu gateway có thể nhận `burst + rate` = 20 request của `noisy` cộng khoảng 5 của `shop`, tức ≈ 25 so với capacity 15. Khoảng 10 request dư phải xếp hàng, tương ứng ≈ 10 × 66 = 660 ms chờ, gần hết khoảng dư TTFT (675 ms). Điều này giải thích vì sao ở các lần thử, request bị shed hoặc trễ dồn vào mấy giây đầu (lần 4: request #29–#83; lần 5: #69–#99, trên 341). Sau cụm đầu, tải nhận vào (10 + 5) bằng đúng capacity nên hàng đợi rút rất chậm.

*Các lần thử*

| Lần | rate / burst / max_inflight / SHED (ms) | 429 ở baseline | `shop.good_rate` ở fairness | Thư mục |
|---|---|---|---|---|
| đầu | 50 / 100 / 200 / 2000 | 0 | 0,11 | commit `9378637` |
| 1 | 9 / 8 / 16 / 500 | 6/137 | 1,0 · 0,97 · 0,83 | `results/exp-c-v1/` |
| 2 | 10 / 12 / 14 / 500 | 0 | 0,86 · 0,92 · 0,92 | `results/exp-tune-{1..3}/` |
| 3 | 10 / 12 / 14 / 800 | 0 | 0,97 · 0,94 · 0,75 · 0,92 · 0,81 | `results/exp-tune2-{1..5}/` |
| 4 | 10 / 12 / 18 / 800 | 0 | 0,89 · 0,86 · 0,92 · 0,92 · 0,92 | `results/exp-tune3-{1..5}/` |
| **5 (nộp)** | **10 / 10 / 18 / 800** | **1/137** | 0,94 · 0,92 · 0,97 · 0,94 · 0,97; chính thức **1,0** | `results/exp-tune4-*/`, `results/fairness.json` |

*Burst 12 → 10 là đánh đổi có chủ đích.* Từ lần 4 sang lần 5 chỉ đổi burst. Số lần đạt `shop.good_rate` ≥ 0,9 tăng từ 3/5 lên 5/5, vì cụm đầu của `noisy` nhỏ đi 2 request. Cái giá là baseline bị chặn 1 request: success = 136/137 = **0,9927**, vẫn ≥ SLO 0,99. Mình chấp nhận đánh đổi này nhưng biên rất mỏng: chỉ cần thêm một request lỗi là còn 135/137 = 0,985, dưới SLO.

*`SHED_P95_TTFT_MS` (500 → 800).* Ngưỡng 500 ms thấp hơn SLO 800 ms, nên gateway bắt đầu từ chối khi request vẫn còn có thể kịp SLO. Ở lần 2, `shop` mất 3–5 trên 36 request, toàn bộ do shed, 0 request trễ, đúng dấu hiệu shed thừa. Tuy vậy số đo **không chứng minh** được 800 tốt hơn: trung bình lần 2 là 0,90 (3 lần chạy), lần 3 là 0,88 (5 lần chạy), chênh lệch nhỏ hơn độ dao động. Mình chọn 800 theo cơ chế (khớp với SLO).

*`max_inflight` (14 → 18).* Độ dao động của `shop.good_rate` hẹp lại, từ 0,75–0,97 xuống 0,86–0,92; trung bình từ 0,88 lên 0,90. p95 TTFT của `shop` (`shop.ttft_ms.p95` trong `results/exp-tune2-{1..5}/` và `results/exp-tune3-{1..5}/`): trần 14 cho 656, 391, 1094, 703, 641 ms (khoảng 391–1094 ms), trần 18 cho 766, 812, 782, 781, 797 ms (khoảng 766–812 ms). Nâng trần lên 18 làm p95 dồn sát 800 ms và biên độ hẹp lại, từ ≈ 700 ms xuống ≈ 46 ms. p95 nằm dưới mốc ≈ 917 ms mà riêng trần 18 cho phép (phép tính ngay sau), phù hợp với việc ngưỡng p95 của shed là lớp chặn thực tế. Cái giá: trần 18 cho phép (18 − 6) × 66 ≈ **792 ms** xếp hàng, cộng ≈ 125 ms TTFT khi không chờ là hơn 800 ms. Trần 14 chỉ ≈ 528 ms. Vậy riêng `max_inflight` = 18 không bảo đảm SLO; phải có token bucket giữ tải đầu vào và ngưỡng p95 làm lớp chặn thứ hai.

*Vì sao phải chạy nhiều lần.* Cùng một cấu hình (lần 3), `shop.good_rate` từng là 0,97 và 0,75. `shop` chỉ có 36 request, mỗi request đáng 2,8 điểm phần trăm, và thời điểm lập lịch thread thay đổi giữa các lần chạy. Một lần "đạt" không đủ để kết luận.

*Giới hạn của kết luận.* Vì các lần thử đo khi `lab.py` bị sửa, số chính thức lấy từ `results/fairness.json` (`shop.good_rate` = 1,0, `noisy` nhận 109, 0 request bị shed). Đó mới là **một** lần chạy, và cao hơn cả 5 lần thử cùng cấu hình (0,92–0,97). Mình không coi 1,0 là mức được bảo đảm. Muốn khẳng định chắc hơn thì chạy lại `fairness` 3–5 lần với `lab.py` sạch.

**C2.** 503 sớm so với xếp hàng.

| | Tenant | requests | success | **good** | TTFT p50 / p95 (ms) | Kết quả |
|---|---|---|---|---|---|---|
| starter (`results/before/fairness.json`) | `shop` | 36 | 1,0 | **0,111** | 6766 / 9906 | 200: 36 (32 trễ) |
| starter | `noisy` | 305 | 0,905 | **0,059** | 5953 / 9875 | 200: 276 (258 trễ) · 429 `provider_429`: 28 · 504: 1 |
| bản nộp (`results/fairness.json`) | `shop` | 36 | 1,0 | **1,0** | 187 / 641 | 200: 36 (0 trễ) |
| bản nộp | `noisy` | 305 | 0,357 | **0,357** | 172 / 703 | 200: 109 (0 trễ) · 429 `tenant_rate_limit`: 196 |
| starter | tất cả | 341 | 0,915 | 0,065 | 5969 / 9891 | 312 thành công, ≈ 22 đạt SLO |
| bản nộp | tất cả | 341 | 0,425 | 0,425 | 172 / 641 | 145 thành công, cả 145 đạt SLO |

*Success 1,0 nhưng good 0,111.* Mọi request của `shop` đều có câu trả lời, nhưng một nửa phải chờ ít nhất 6,8 s mới thấy chữ đầu tiên. Với chatbot, người dùng đã coi là hỏng và có thể đã bỏ đi hoặc gửi lại.

*Từ chối nhiều hơn mà phục vụ tốt hơn.* Số request `noisy` đạt SLO tăng từ ≈ 18 lên 109, dù có thêm 196 request bị từ chối. `noisy` gửi 30 req/s vào hệ thống chỉ xử lý được ≈ 15. Nếu nhận hết, hàng đợi dài dần và gần như request nào cũng trễ, kể cả của chính `noisy`. Chặn phần thừa ngay từ cửa thì phần được nhận không phải chờ lâu: p50 TTFT từ 5953 ms xuống 172 ms.

*Goodput.* Tính trên 10 s phát tải: starter ≈ 22 ÷ 10 = **2,2 req/s**, bản nộp 145 ÷ 10 = **14,5 req/s** (≈ 6,6 lần, gần capacity 15). Số request thành công giảm 312 → 145, nhưng phần lớn 312 câu trả lời kia đến quá muộn: chúng tốn capacity mà không tạo ra giá trị.

*Một request "thành công" sau 10 s đã tốn gì.* Trong lúc chờ, nó giữ kết nối và được tính vào `inflight`. Khi đến lượt, nó chiếm một slot decode trong ≈ 0,4 s, tiêu input token (tính vào ITPM), output token và chi phí provider. Slot và token đó lẽ ra dành cho request phía sau còn kịp SLO, trong đó có request của `shop`.

*429 và 503 khác nhau.* Gateway kiểm tra theo thứ tự auth → `TokenBucket.allow()` (429) → `should_shed()` (503) → breaker → provider (`vlab/gateway.py:122-133`). Token bucket có một xô cho mỗi tenant và chỉ chặn tenant vượt hạn mức của mình: đây là lớp **cô lập**. `should_shed` chỉ nhận `inflight` và p95 gần đây, không biết tenant: đây là **lưới an toàn chung**. Ở lần chạy chính thức, shed bắn **0 lần**, nên token bucket đã làm toàn bộ việc. Nói cách khác, cải thiện trong bảng trên đến từ **429 sớm**, không phải từ 503.

*Shed toàn cục và tenant nhỏ.* Ở lần thử 3, lần chạy 5 (`results/exp-tune2-5/`), `shop` bị shed 7/36 ≈ 19%, còn `noisy` 14/305 ≈ 5%. Hai tỉ lệ này không so thẳng được: phần lớn request của `noisy` đã bị 429 trước khi tới bước shed. Với tối đa 12 + 100 = 112 request `noisy` lọt qua xô, tỉ lệ bị shed là ≥ 12,5%, vẫn thấp hơn `shop` nhưng chênh ít hơn nhiều, và mẫu 36 request quá nhỏ để kết luận về độ lớn. Điều không công bằng rõ ràng là `shop` dùng ít hơn phần của mình mà vẫn bị từ chối vì tải do tenant khác gây ra. Cách sửa: khi quá tải, shed trước tenant đang dùng vượt phần chia đều (hoặc theo trọng số), và giữ chỗ cho tenant còn dưới phần. Việc này cần gateway truyền tenant vào `should_shed`, không sửa được chỉ trong `policy.py`.

*28 lần `provider_429`.* ITPM mỗi key là 60 000 token/phút, ÷ 72 token mỗi request ≈ 13,9 req/s (`vlab/provider.py:35`). Starter để `noisy` gửi gần như nguyên 30 req/s lên key của nó, hơn hai lần mức này. Bản nộp không còn `provider_429`, vì `noisy` bị giữ ở 10 req/s (cộng burst), dưới 13,9.

*Lợi ích của fail fast cho client.* Client biết ngay mình bị từ chối, không giữ kết nối 10 s, và có thể lùi theo `retry-after`, chuyển hướng hoặc báo cho người dùng. Cái giá: 196/305 request (64%) của `noisy` không có câu trả lời, nên `success_rate` toàn hệ thống giảm từ 0,915 xuống 0,425. Đây là điều chấp nhận được vì phần bị từ chối là tải vượt hạn mức.

**C3.** Token bucket khi có nhiều replica và bản production.

*Hiện trạng.* Xô nằm trong bộ nhớ một process (`self._tokens`, `self._last`, `threading.Lock`), trong dict `self.buckets` của một đối tượng `Gateway` (`vlab/gateway.py:64-69`). Với N replica và load balancer chia đều, một tenant được tới **N × rate**, burst N × burst. Ví dụ N = 3: 30 req/s và burst 30, gấp đôi capacity 15 nếu cả ba cùng dùng một provider. Nếu chia không đều (sticky session, kết nối dài), hạn mức thực nằm đâu đó giữa rate và N × rate, tuỳ tenant chạm bao nhiêu replica.

| Cách | Độ chính xác | Độ trễ thêm | Điểm lỗi đơn | Khi autoscale đổi N |
|---|---|---|---|---|
| (a) Mỗi replica dùng rate ÷ N | thấp khi chia tải lệch: tenant bị dồn vào một replica chỉ được rate ÷ N | không | không | gãy nếu không cập nhật N cho mọi replica |
| (b) Xô chung trong Redis, cập nhật nguyên tử bằng Lua script (hoặc `INCR` cho bộ đếm theo cửa sổ) | cao | một lượt mạng mỗi request | Redis | không bị ảnh hưởng |
| (c) Định tuyến mỗi tenant về một replica cố định | đúng khi định tuyến ổn định | không đáng kể | replica giữ tenant đó | tenant đổi chỗ nhận xô mới đầy; consistent hashing giảm số tenant bị đổi |

**Lựa chọn cho production: (b), dự phòng bằng (a).** Giới hạn đúng bất kể số replica, đáng đổi lấy một lượt gọi Redis vốn nhỏ so với TTFT hàng trăm ms (chưa đo trong lab). Trong repo, `demos/api-gateway/production/rate_limiter.py` dùng sliding window counter trong bộ nhớ và ghi chú thay bằng Redis; `demos/scaling-reliability/production/` có cấu hình Redis, nhiều instance và Nginx.

*Redis chết thì sao.* Fail-open giữ dịch vụ nhưng mất cô lập, một tenant ồn có thể làm cạn ITPM chung. Fail-closed giữ được hạn mức nhưng biến lỗi Redis thành ngừng dịch vụ, kể cả với tenant trả tiền. Mình chọn mức ở giữa: chuyển sang xô cục bộ rate ÷ N và phát cảnh báo. Với provider có hạn mức cứng, mức cục bộ nên đặt thấp hơn để chắc chắn không vượt.

*Giới hạn theo token.* Provider tính ITPM theo input token, không theo request. Prompt của lab ≈ 72 token, nên 60 000 ITPM ≈ 13,9 req/s; một tenant gửi prompt 720 token chỉ cần ≈ 1,4 req/s đã dùng hết, mà giới hạn theo request không thấy được. Input token đếm được trước khi gửi bằng tokenizer. Output token chưa biết: tạm trừ theo `max_tokens` (hoặc p95 lịch sử của tenant), rồi hoàn lại phần thừa khi có `usage` thật.

*`retry-after` khi trả 429.* Nên gửi. Giá trị tính từ trạng thái xô: `(cost − tokens) ÷ rate` giây, làm tròn lên khi đưa vào header HTTP, thêm chút jitter để client không quay lại cùng lúc. Với rate = 10, thiếu 1 token chỉ cần chờ 0,1 s nhưng header sẽ ghi 1 s. Đây là chiều ngược của B3: ở đó gateway là client phải tôn trọng `retry-after` của provider, ở đây gateway là server phải cho tenant con số đúng.

*Hạn mức theo gói dịch vụ.* Mỗi gói có rate và burst riêng. Nếu yêu cầu tổng hạn mức ≤ capacity thì mọi tenant được bảo đảm, nhưng capacity bị bỏ trống khi có tenant không dùng. Oversubscribe là hợp lý vì tenant hiếm khi cùng đạt đỉnh, với điều kiện phần cam kết tối thiểu vẫn ≤ capacity và có shed ưu tiên theo gói. Bản lab thực ra đã oversubscribe: 4 tenant × 10 = 40 req/s so với capacity 15 (≈ 2,7 lần; gateway có 4 tenant `shop`, `bank`, `batch`, `noisy`, `vlab/gateway.py:31`, nhưng mỗi kịch bản chỉ dùng 1–3 tenant cùng lúc).

*Xô đầy lúc khởi động.* Replica mới hoặc vừa deploy lại cấp đầy xô cho mọi tenant cùng lúc. Với 4 tenant và burst 10 là 40 request có thể vào ngay trên 6 slot (nếu chưa có trần `max_inflight`); request cuối chờ ≈ 34 × 66 ≈ 2,2 s, gần gấp ba SLO. Rolling deploy còn lặp lại việc này ở từng replica. Giảm bằng cách giữ trạng thái xô ngoài process (Redis), hoặc khởi động xô với một phần token và tăng dần.

---

## Phần D: Capacity, đầu gối, Little's law

**D1.** Đầu gối trước và sau, goodput theo offered.

Goodput = `good_rate × requests ÷ 6` (request đạt SLO mỗi giây). Đầu gối = bước **đầu tiên** có `good_rate` < 0,99 (`first_step_below_slo_rps`, `lab.py:250,260`). Tải gồm 7 bước 4 → 28 req/s, mỗi bước 6 s, chia đều cho 3 tenant, open-loop. Nguồn: `results/before/ramp.csv` (starter), `results/ramp.csv` (bản nộp).

| offered | starter: goodput / p95 TTFT (ms) / good | bản nộp: goodput / p95 TTFT (ms) / success / good |
|---|---|---|
| 4 | 3,5 / 157 / 1,0 | 3,5 / 157 / 1,0 / 1,0 |
| 8 | 6,33 / 203 / 1,0 | 6,33 / 172 / 1,0 / 1,0 |
| 12 | 11,83 / 422 / 1,0 | 11,83 / 375 / 1,0 / 1,0 |
| 16 | 16,0 / 828 / 0,914 | 17,33 / 750 / 1,0 / 0,991 |
| 20 | 7,17 / 1703 / 0,371 | 14,33 / 844 / 0,853 / 0,741 |
| 24 | 6,83 / 3172 / 0,283 | 16,0 / 828 / 0,703 / 0,662 |
| 28 | **3,0** / 5328 / 0,102 | **16,5** / 813 / 0,605 / 0,559 |

Starter có `success_rate` = 1,0 ở **mọi** bước. Nguồn: `results/before/ramp_meta.json`, `results/ramp_meta.json`.

| | starter | bản nộp |
|---|---|---|
| `first_step_below_slo_rps` (đầu gối) | 16 | **20** (các lần chạy trước của cùng cấu hình: 16) |
| `max_goodput_rps` | 16,0 | 17,33 |
| goodput ở 28 ÷ `max_goodput_rps` | 3,0 ÷ 16,0 = **18,8%** | 16,5 ÷ 17,33 = **95,2%** |

- **Đầu gối là một vùng 16–20, không phải một con số.** Ở bước 16 bản nộp có good = 0,9905, hơn ngưỡng 0,99 đúng 0,0005. Bước đó có ≈ 105 request (17,33 × 6 ÷ 0,9905), tức 104 đạt và 1 không đạt; thêm **một** request chậm là good = 103/105 = 0,981 và đầu gối nhảy về 16. Các lần chạy trước của cùng cấu hình đo bước 16 ở good 0,905 (p95 843 ms, `results/exp-tune4-1/ramp.csv`) và 0,610 (p95 1125 ms, lần `lab.py all` trước); hai lần này đo khi `lab.py` đang bị sửa nên chỉ dùng cho xu hướng. Mình báo cáo đầu gối bản nộp là **≈ 16 (vùng 16–20)** và coi 20 là kết quả may, không phải năng lực ổn định.
- **Starter sụp (16 → 7,17 → 6,83 → 3,0).** Starter nhận mọi request và cho tất cả xếp hàng chờ 6 slot `main-large`. Từ 16 req/s trở đi tải vượt capacity ≈ 15 req/s; ở 28 req/s hàng đợi lớn thêm ≈ (28 − 15) × 6 ≈ 78 request trong một bước, mỗi request dư làm request mới chờ thêm ≈ 66 ms, nên chờ tới ≈ 5 s (p95 = 5328 ms). Tải open-loop không chậm lại khi hệ thống chậm, nên hàng đợi chỉ lớn lên. Gần như mọi request vẫn xong nhưng quá 800 ms, nên không được tính là good (0,102).
- **Bản nộp phẳng (14–17).** `max_inflight` = 18, token bucket và shed theo p95 từ chối ngay (HTTP 503 `shed`) thay vì cho xếp hàng. Hàng đợi bị chặn ở 18 − 6 = 12 request nên p95 của request được nhận đứng yên quanh 750–844 ms ở mọi bước ≥ 16; goodput bằng đúng capacity thực còn lại. Cái giá: success rơi từ 1,0 xuống 0,605 ở 28 req/s. Request bị từ chối là lỗi theo SLI availability, nên chống sụp goodput đổi lấy burn rate availability cao hơn; shed nên đi cùng thêm capacity chứ không thay thế nó.
- **Vì sao starter `success` = 1,0 mà goodput vẫn sụp.** `success_rate` chỉ đếm `status == 200`. Request chờ 5 s rồi trả 200 vẫn là "thành công" nhưng không đạt SLO latency 800 ms. Đây là khoảng trống giữa "thành công" và "đạt SLO" đã thấy ở C2 (fairness starter: success 1,0, good 0,11), và là lý do `good_rate` tồn tại (A1).
- **Request bị từ chối ở bản nộp đi đâu.** Ở bước 28 mỗi tenant gửi ≈ 28 ÷ 3 = 9,3 req/s, thấp hơn `tenant_rate_per_s` = 10. Trong 6 s tenant cần hơn burst + 10 × 6 = 70 request mới cạn xô, trong khi kỳ vọng chỉ 56 (độ lệch chuẩn Poisson ≈ 7,5), nên 429 của token bucket chỉ là phần nhỏ. Phần lớn 39,5% request bị từ chối là **503 `shed`** (`max_inflight` và ngưỡng p95). Đây là suy luận từ số liệu; để khẳng định cần đếm `reason` trong dữ liệu ramp, mình chưa làm.
- **p50 TTFT thấp hơn ở tải cao (297–328 ms ở 24–28 so với 515–547 ms ở 16–20).** p50 chỉ tính trên request được nhận. Ở 16–20, shed ít (success 1,0 → 0,853) nên hàng đợi chạy gần tới trần 18 và request được nhận phải chờ nhiều; ở 24–28, shed từ chối 30–40% rất sớm nên hàng đợi ngắn và request lọt qua chờ ít. Đây là hiệu ứng chọn lọc: hệ thống không nhanh hơn, mà chỉ giữ lại các request dễ phục vụ.
- **Mục tiêu tự kiểm (goodput ở 28 ≥ 80% `max_goodput_rps`):** bản nộp đạt (95,2%), starter không đạt (18,8%).
- **Hình dạng goodput theo offered** (mỗi ký tự = 1 req/s, làm tròn xuống; `.` starter, `#` bản nộp). Lý tưởng là y = x; cả hai bám đường này tới 12, rồi starter rơi xuống như vách đứng còn bản nộp đi ngang:

```
offered | starter           | bản nộp
   4    | ...               | ###
   8    | ......            | ######
  12    | ...........       | ###########
  16    | ................  | #################
  20    | .......           | ##############
  24    | ......            | ################
  28    | ...               | ################
```

**D2.** Kiểm Little's law.

L = λ × W, với λ = goodput của bản nộp và W ≈ TTFT p50 + 31 × 8,58 ms ≈ TTFT p50 + 266 ms (31 khoảng giữa 32 token). Không xếp hàng thì W ≈ 125 + 266 ≈ 0,39 s, khớp `total_ms` trung bình 0,396 s.

| offered | λ (req/s) | TTFT p50 (ms) | W (ms) | L = λ × W |
|---|---|---|---|---|
| 4 | 3,5 | 110 | 376 | 1,32 |
| 8 | 6,33 | 125 | 391 | 2,48 |
| 12 | 11,83 | 156 | 422 | 4,99 |
| 16 | 17,33 | 515 | 781 | **13,5** |
| 20 | 14,33 | 547 | 813 | **11,7** |
| 24 | 16,0 | 297 | 563 | **9,0** |
| 28 | 16,5 | 328 | 594 | **9,8** |

- **L vượt 6 từ bước 16** (L ≈ 13,5; bước 12 còn 4,99 < 6). Phần dư L − 6 ≈ 7,5 request không có slot nên **xếp hàng**, và biểu hiện ở TTFT: p50 nhảy từ 156 lên 515 ms (+359 ms). Số đó cùng bậc với ≈ 7,5 × 66 ≈ 500 ms; p50 nhỏ hơn một chút vì còn các request được phục vụ ngay.
- **Chiều ngược lại:** 6 slot ÷ 0,396 s ≈ **15,2 req/s**. Khớp "capacity ~15" lab in ra và nằm giữa bước 12 (mọi request tốt) và bước 16 (bắt đầu xếp hàng), tức **ngay dưới** vùng đầu gối đo được 16–20; đầu gối đo được cao hơn capacity lý thuyết một chút vì các lý do ở bullet sau.
- **Vì sao `max_goodput_rps` = 17,33 cao hơn 15,2.** (i) Tải Poisson trong 6 s: bước 16 thực nhận ≈ 105 request, tức ≈ 17,5 req/s thay vì 16, nên goodput đo được vượt kỳ vọng; (ii) bước ngắn nên hàng đợi chưa kịp ổn định và request vào cuối bước chưa chờ đủ; (iii) độ phân giải đồng hồ ≈ 15,6 ms (A2). Mình **không** quy cho fallback như bản nháp trước: `fallback-small` (12 slot) chỉ được dùng khi model chính lỗi hoặc breaker mở, mà ramp chạy không có chaos.
- **L ở bước 16 so với `max_inflight` = 18:** 13,5 < 18 nên trần chưa chặn, khớp success = 1,0 ở bước đó. Trần bắt đầu cắn từ bước 20 (success 0,853). L tính từ goodput còn là cận dưới, vì request không đạt SLO cũng chiếm slot.
- **Khoảng dư để chọn `max_inflight`.** Dư TTFT ≈ 800 − 125 = 675 ms → chịu được ≈ 675 ÷ 66 ≈ 10 request xếp hàng → trần SLO-an-toàn ≈ 6 + 10 = **16**. Cấu hình đang dùng là 18 (trần cho phép (18 − 6) × 66 ≈ 792 ms xếp hàng, cộng ≈ 125 ms là hơn 800 ms), nên trần một mình không bảo đảm SLO; ngưỡng p95 của shed là lớp chặn thứ hai (C).
- **Bước chỉ dài 6 s nên Little's law chỉ đúng gần đúng.** Hệ thống bắt đầu bước với hàng đợi gần như rỗng và chưa tới trạng thái ổn định, nên ở bước quá tải W đo được **thấp hơn** giá trị ổn định và L bị **đánh giá thấp**; sai lệch biên cỡ W ÷ 6 s ≈ 10–13%.
- **Giới hạn của dữ liệu:** W ước lượng từ p50 TTFT và hằng số 266 ms, không phải trung bình. Phân phối chờ lệch phải nên trung bình > p50 và L bị đánh giá thấp thêm. Lab không ghi `total_ms` cho ramp nên mình không kiểm được; ghi nhận đây là giới hạn.

**D3.** Số replica cho 60 req/s.

| Cách chọn mức mỗi replica | req/s | 60 ÷ mức | làm tròn | cộng N+1 |
|---|---|---|---|---|
| `max_goodput_rps` | 17,33 | 3,46 | 4 | 5 |
| capacity theo Little | 15,2 | 3,95 | 4 | 5 |
| **mức dùng: bước 12, có biên** | **12** | **5,0** | **5** | **6** |

- **Mức mỗi replica trong SLO = 12 req/s.** Đó là bước cao nhất mà cả hai bản đều giữ good = 1,0 với p95 = 375 ms (< nửa SLO), và bằng ≈ 79% của 15,2. `max_goodput_rps` = 17,33 không dùng được vì chứa +9% do dao động tải và đầu gối bản nộp dao động 16–20. Kết quả: 60 ÷ 12 = 5, cộng N+1 = **6 replica**; khi một replica chết hoặc đang deploy, 5 replica còn lại vẫn gánh 5 × 12 = 60.
- **Thêm replica gateway chưa chắc tăng capacity.** 6 slot `main-large` (và 12 slot `fallback-small`) nằm trong `vlab/provider.py`, tức là của **provider**, không phải của gateway. Nếu N gateway cùng gọi một provider thì tổng vẫn là 6 slot ≈ 15 req/s. Phép chia 60 ÷ 12 chỉ đúng nếu mỗi "replica" mang theo một bộ slot riêng (thêm provider hoặc deployment); với một provider dùng chung thì phải thêm capacity ở phía provider, còn số gateway chỉ cần đủ cho CPU và số kết nối, mà lab không đo.
- **ITPM theo key là trần thứ hai.** 13,9 req/s × 72 token ≈ 1000 token/s ≈ 60 000 token/phút mỗi key. 60 req/s chia 3 tenant (mỗi tenant một key) là 20 req/s mỗi key, vượt 13,9, sẽ rơi vào kịch bản `ratelimit` (429, breaker mở, p95 > 1 s). Cần ≥ 60 ÷ 13,9 = 4,3 → **5 key**; với 6 key mỗi key 10 req/s, bằng 72% trần ITPM. Số replica và số key phải tăng cùng nhau.
- **Token bucket theo process (C3).** Với 6 replica, mỗi tenant được 6 × 10 = 60 req/s, đủ để một tenant ồn chiếm hết 60 req/s. Cần giữ trạng thái xô ngoài process (Redis) hoặc chia `tenant_rate_per_s` cho số replica.
- **Giả định và giả định dễ sai nhất:**
  - tải chia đều giữa replica (dễ lệch khi kết nối SSE sống lâu và cân bằng tải theo kết nối);
  - mọi prompt dài 72 token;
  - không có chaos;
  - token bucket toàn cục;
  - provider mở rộng tuyến tính.

  **Dễ sai nhất là độ dài prompt cố định 72 token.** ITPM tỉ lệ nghịch với độ dài prompt: prompt 144 token cho ≈ 6,9 req/s mỗi key, tức số key cần gấp đôi, trong khi các giả định còn lại sai thì chủ yếu làm xấu đi từ từ. Giả định "provider tuyến tính" xếp thứ hai vì hạn mức thật thường là trần cứng.

---

## Phần E: Cảnh báo, runbook, postmortem

**E1.** Ngưỡng và % budget mỗi rule.

Budget = 1 − 0,99 = 0,01; burn = (lỗi ÷ request trong cửa sổ) ÷ 0,01; luật bắn khi **cả** cửa sổ dài **và** cửa sổ ngắn vượt ngưỡng (`lab.py:316-325`). 30 ngày = 43 200 phút.

| Luật | Severity | Cửa sổ dài / ngắn | Ngưỡng | % budget cho phép tiêu trước khi bắn (burn × dài ÷ 43 200) | Thiết kế để bắt |
|---|---|---|---|---|---|
| fast-burn | page | 60 / 5 phút | 14,4 | 14,4 × 60 ÷ 43 200 = **2%** | `fast_burn` |
| slow-burn | page | 360 / 30 phút | 6 | 6 × 360 ÷ 43 200 = **5%** | `slow_burn` |
| chronic | ticket | 4320 / 360 phút | 1 | 1 × 4320 ÷ 43 200 = **10%** | `chronic` |

| Sự cố | Tỉ lệ lỗi | Burn | Budget đã tiêu | Cần | Kết quả (`results/alerts.json`) |
|---|---|---|---|---|---|
| fast_burn (60 phút) | 25% | 25 | 4,66% | page | page sau **34** phút |
| slow_burn (360 phút) | 8% | 8 | 2,40% | page | page sau **273** phút |
| blip (3 phút) | 30% | 30 | 0,29% | không gì | không bắn ✓ |
| chronic (4320 phút) | 2% | 2 | 19,13% | ticket | ticket sau **2200** phút, không page ✓ |
| 6 spike (1 phút) | 5% | 5 | — | không gì | `noise_pages` = 0 ✓ |

Mỗi luật nằm ở một dải burn: fast-burn (> 14,4) chỉ thấy `fast_burn` (25) vì burn đỉnh 60 phút của `slow_burn` chỉ 8,7; slow-burn (> 6) thấy `slow_burn` (8); chronic (> 1) thấy `chronic` (2), còn burn đỉnh 360 phút của nó chỉ 2,1 < 6 nên không page. Ngưỡng 14,4 là con số làm 2% budget cạn trong 1 giờ: 14,4 × 1 giờ ÷ 720 giờ = 2% (A3).

- **Blip có burn 30 > 25 nhưng bị bỏ qua nhờ cửa sổ dài.** Trong cửa sổ 60 phút, lỗi chỉ 3 phút: 30 × 3 ÷ 60 = **1,5** (đo: đỉnh 1,6 gồm nền 0,1), rất xa 14,4. Cửa sổ 5 phút **không** lọc được blip (đỉnh 18,7 > 14,4), nên cửa sổ dài mới là bộ lọc.
- **Spike 5% trong 1 phút.** Burn đỉnh ở cửa sổ 5 phút ≈ 5 × 1 ÷ 5 ≈ **1,0** (cộng nền ≈ 1,1), ở cửa sổ 60 phút chỉ ≈ 0,08. Dưới cả 14,4 và 6 ở cả hai cửa sổ nên không luật nào bắn (`noise_pages` = 0).
- **Độ trễ page ≈ (ngưỡng ÷ burn) × cửa sổ dài:**
  - `fast_burn`: 14,4 ÷ 25 = 0,576 × 60 ≈ **35** phút (đo 34).
  - `slow_burn`: 6 ÷ 8 = 0,75 × 360 = **270** phút (đo 273). Page đến khi sự cố đã đi 273 ÷ 360 = **76%** thời lượng, tức ≈ 1,8% trong 2,40% budget đã mất; còn lại ≈ 87 phút. Page này chỉ còn ích để cắt nốt phần còn lại và làm nguồn cho postmortem.
  - Muốn page `slow_burn` sớm hơn: **hạ ngưỡng** 6 → 4 cho 4 ÷ 8 × 360 = 180 phút; **rút cửa sổ dài** 360 → 180 với ngưỡng 6 cho 6 ÷ 8 × 180 = 135 phút; hoặc **thêm luật 60/5 ngưỡng 6** cho 6 ÷ 8 × 60 ≈ 45 phút (đỉnh 60 phút của `slow_burn` là 8,7 > 6). Rủi ro với blip, spike và nền: burn đỉnh của blip ở cửa sổ 60 và 360 phút là 1,6 và 0,4, spike ≈ 0,08, nền 0,1, đều dưới 4 nên cả ba cách vẫn an toàn trên dữ liệu này. Rủi ro thật nằm ở **suy giảm vừa** (burn 6–14) kéo dài, vốn hợp lệ để page nhưng sẽ đánh thức người trực ban đêm sớm hơn; 6 × 60 ÷ 43 200 ≈ 0,8% budget là cái giá để page. Riêng luật 60/5 ngưỡng 6 đã được đo thử trên một bản sao (không đụng `results/` hay `submission/alerts.json`): `fast_burn` page sau **14** phút (ước tính 14), `slow_burn` sau **40** phút (ước tính 45), `chronic` vẫn là ticket sau 2200 phút, blip không bắn, `noise_pages` = 0 với cả 4 luật. Hạ ngưỡng và rút cửa sổ dài chỉ là ước tính.
- **Vai trò cửa sổ ngắn (đợt bắn thật so với chỉ cửa sổ dài):**

  | Luật | Có cửa sổ ngắn | Chỉ cửa sổ dài | Kéo dài thêm |
  |---|---|---|---|
  | fast-burn | 7834 → 7861 | 7834 → 7883 | 7883 − 7861 = **22 phút** (sự cố hết ở 7860; page tắt 1 phút sau, thay vì 23 phút sau) |
  | chronic | 38 200 → 40 575 | 38 200 → 42 746 | 42 746 − 40 575 = **2171 phút ≈ 36 giờ** |

  Cửa sổ dài còn chứa lỗi cũ nên cứ tiếp tục bắn khi sự cố đã hết. Điều xấu với người trực: không biết khắc phục đã có tác dụng chưa, không có tiêu chí đóng rõ ràng, và cảnh báo giả "vẫn đang cháy" làm mất lòng tin vào page.
- **`slow-burn` cũng bắn trong `fast_burn` (7853 → 7881).** Đây là **hành vi đúng, không phải nhiễu**: lúc 10:53 burn 360 phút đã vượt 6 (đỉnh 6,6; ≈ 6,4% lỗi trong cửa sổ 360 phút kết thúc 11:00). Nhưng một người trực nhận 2 page cho cùng một sự cố là phiền. Cần gộp hoặc ức chế: khi `fast-burn` đang bắn cho một dịch vụ thì ức chế `slow-burn` của dịch vụ đó (inhibit rule), hoặc nhóm cảnh báo theo dịch vụ để chỉ có một thông báo.
- **Chronic là ticket, không phải page.** Burn 2× cần 30 ÷ 2 = 15 ngày để cạn budget, nên không cần đánh thức ai; sửa vào giờ làm việc là đủ, dù cả sự cố tiêu tới 19,13% budget. Ticket sau 2200 phút (≈ 37 giờ) chấp nhận được: lúc đó đã tiêu ≈ 2 × 2200 ÷ 43 200 ≈ 10% budget, còn ≈ 90%.
- **Tháng này dùng bao nhiêu budget.** 35 843 lỗi ÷ 9 378 150 request ⇒ burn trung bình 30 ngày ≈ 0,38, tức **≈ 38%** budget (35 843 ÷ 93 782 ≈ 38,2%). Bốn sự cố: 4,66 + 2,40 + 0,29 + 19,13 = **26,48%**. Phần còn lại ≈ 11,7% là nền (0,1% lỗi liên tục ≈ 10% budget) và 6 spike; mình không tách riêng được phần chênh ≈ 1,5% còn lại. Tháng này vẫn đạt SLO availability.
- **So với Google SRE Workbook.** Bộ luật của mình **giống hệt** mẫu: 14,4 / 6 / 1 với cửa sổ dài 1 giờ / 6 giờ / 3 ngày (60 / 360 / 4320 phút) và cửa sổ ngắn bằng 1/12 cửa sổ dài (5 / 30 / 360 phút). Mình giữ nguyên bản nộp vì đã đạt cả ba mục tiêu (bắt đủ sự cố đúng mức, không bắn blip, `noise_pages` = 0). Lý do duy nhất để chỉnh là độ trễ 273 phút của `slow_burn`; đề xuất luật 60/5 ngưỡng 6 ở E3: đo thử trên bản sao đạt 14 và 40 phút với `noise_pages` = 0, nhưng chưa đưa vào bản nộp để không phải đổi số liệu trong `results/`.

**E2.** Runbook cho cảnh báo page nhanh (`fast-burn`).

Dùng được bởi người không viết hệ thống. Các lệnh chạy trên `results/<kịch bản>.requests.jsonl` (hoặc tệp log đang ghi); nếu tên trường khác, xem dòng đầu bằng `head -1 FILE | jq 'keys'`.

1. **Triệu chứng.** Luật `fast-burn` bắn: burn > 14,4 ở cả cửa sổ 60 và 5 phút (sự cố đang tiêu ≥ 2% budget mỗi giờ).
2. **Xác nhận trong 5 phút đầu: sự cố còn hay đã qua?** Tính burn cửa sổ 5 phút. Ban ngày ≈ 300 req/phút nên 5 phút ≈ 1500 dòng cuối:
   `tail -n 1500 FILE | jq -s '(map(select(.status!=200))|length)/length/0.01'`
   - Kết quả > 14,4 → còn đang diễn ra, sang bước 3.
   - Kết quả < 1 → đã qua; ghi nhận, theo dõi 15 phút rồi đóng ở bước 6.
3. **Chẩn đoán theo nhánh.** Đếm nguyên nhân lỗi:
   `jq -s 'map(select(.status!=200))|group_by(.reason)|map({reason:.[0].reason,n:length})|sort_by(-.n)' FILE`
   và tỉ lệ fallback / số lần thử: `jq -s '{fallback:(map(select(.fallback))|length)/length, attempts:(map(.attempts)|add/length)}' FILE`.

   | `reason` chiếm đa số | Chữ ký kèm theo | Kết luận |
   |---|---|---|
   | `provider_503` | `attempts` trung bình tăng, amp ≈ 1,3, fallback thấp | provider lỗi 5xx ngẫu nhiên |
   | `breaker_open` | `fallback_share` ≈ 1, p95 thấp nhưng trả lời từ model nhỏ | model chính sập |
   | `provider_429` | kèm `breaker_open`, p95 > 1 s, fallback không cứu | chạm ITPM |
   | `tenant_rate_limit` (có thể kèm `shed`) | dồn vào một `app.tenant` (lọc span: `app.tenant`) | một tenant quá tải |

4. **Giảm thiểu (đòn bẩy trong `policy.py` → `CONFIG`) và cái giá:**
   - Provider lỗi 5xx → bật hoặc ưu tiên `fallback_model`. Giá: chất lượng câu trả lời thấp hơn. Không tăng `max_attempts` vì retry khuếch đại tải lên provider đang lỗi.
   - Model chính sập → để breaker mở và chạy hoàn toàn trên `fallback_model` (12 slot). Giá: chất lượng thấp hơn và capacity khác.
   - Chạm ITPM → hạ tải vào mỗi key dưới 13,9 req/s (hạ `tenant_rate_per_s` hoặc `max_inflight`). Giá: từ chối nhiều request hơn, và request bị từ chối vẫn là lỗi theo SLI availability.
   - Một tenant quá tải → hạ `tenant_rate_per_s` / `tenant_burst` cho tenant đó. Giá: chặn một khách hàng thật.
5. **Leo thang** (ngưỡng thời gian do mình chọn):
   - 15 phút sau khi giảm thiểu mà burn 5 phút vẫn > 14,4 → báo trưởng nhóm.
   - `provider_503` hoặc `breaker_open` kéo dài ≥ 10 phút, hoặc `provider_429` còn sau khi đã hạ tải → liên hệ provider.
   - good_rate < 0,9 quá 30 phút kể từ lúc page → thông báo khách hàng.
6. **Đóng sự cố.** Cả hai điều kiện cùng đúng liên tục 15 phút: burn cửa sổ 5 phút < 1 (gần mức nền 0,1) và `good_rate` ≥ 0,99 ở cả 3 tenant; luật `fast-burn` đã tắt. Sau đó hoàn tác các đòn bẩy đã đổi (`CONFIG`) và mở postmortem.

**E3.** Postmortem sự cố `fast_burn`.

- **Tóm tắt.** Ngày 6, 10:00 → 11:00 (phút 7800 → 7860), tỉ lệ lỗi 25%. Luật `fast-burn` page lúc 10:34 (trễ 34 phút) và tắt lúc 11:01; sự cố tiêu 4,66% error budget tháng (`results/alerts.json`).
- **Tác động.** Trong 60 phút có 17 546 request, 4 385 lỗi (25%) ⇒ 25% request trong giờ đó thất bại (đo theo request, không theo người dùng). Chiếm **4,66%** budget tháng, cao hơn công thức theo thời gian (60 × 25% ÷ 432 ≈ 3,5%) vì 10h là giờ cao điểm (A3).
- **Dòng thời gian** (dữ liệu = từ `results/alerts.json` và bảng đợt bắn; *giả định* = không có trong dữ liệu):
  - 10:00 sự cố bắt đầu (dữ liệu);
  - 10:34 `fast-burn` page (dữ liệu);
  - 10:36 *giả định:* người trực nhận page và xác nhận burn cửa sổ 5 phút còn cao;
  - 10:45 *giả định:* bật `fallback_model`;
  - 10:53 `slow-burn` bắt đầu bắn (dữ liệu);
  - 11:00 sự cố kết thúc (dữ liệu); 11:01 `fast-burn` tắt (dữ liệu); 11:21 `slow-burn` tắt (dữ liệu).
- **Nguyên nhân gốc.** Không có trong dữ liệu: đây là sự cố mô phỏng (`INCIDENTS` trong `lab.py`). *Giả thuyết, chưa xác nhận:* tỉ lệ lỗi đều 25% khớp chữ ký "provider lỗi 5xx ngẫu nhiên" (E2). Cần thu thêm để xác nhận: phân bố `reason` theo phút trong 10:00–11:00, `fallback_share`, `mean_attempts`, và trạng thái breaker.
- **Tốt.** Page không bắn cho blip và spike (`noise_pages` = 0); `fast-burn` tắt chỉ 1 phút sau khi hết sự cố nhờ cửa sổ ngắn.
- **Chưa tốt.** Cảnh báo đến sau 34 phút vì cần 14,4 ÷ 25 ≈ 58% của cửa sổ 60 phút để vượt ngưỡng; trong thời gian đó đã mất ≈ 4 385 × 34 ÷ 60 ≈ **2 500 request lỗi** và ≈ 2,6% budget (giả định lỗi đều theo thời gian). `slow-burn` bắn trùng 28 phút trong cùng sự cố. Dữ liệu hiện tại không đủ để xác định nguyên nhân gốc.
- **Hành động khắc phục (phụ trách: Hảo, hạn: sau khi nộp):**
  1. Thêm luật page 60/5 ngưỡng 6 (`medium-burn`) vào `submission/alerts.json` để giảm độ trễ phát hiện. Đo: `lab.py burn`; đạt khi `fast_burn` ≤ 20 phút, `slow_burn` ≤ 60 phút và `noise_pages` = 0. Đo thử trên bản sao: 14 phút, 40 phút, `noise_pages` = 0 (đạt); chưa đưa vào bản nộp vì thêm luật thì phải chạy lại `lab.py all` và rà lại mọi số trong báo cáo, nên hạn là sau khi nộp.
  2. Ức chế `slow-burn` khi `fast-burn` đang bắn cho cùng một dịch vụ. Đo: phát lại dòng thời gian, mỗi sự cố chỉ ra 1 page đang hoạt động.
  3. Ghi histogram `reason` theo phút cạnh mỗi page để lần sau xác định được nguyên nhân gốc. Đo: postmortem lần sau trả lời được "lỗi gì" chỉ bằng dữ liệu có sẵn.
  4. Nếu giả thuyết provider 5xx được xác nhận: khắc phục hạn chế đã thấy ở B là retry đi vòng qua breaker, đo bằng amp ≤ 1,3 khi lỗi ngẫu nhiên.
- Viết theo tinh thần blameless: mô tả hệ thống và quy trình, không nêu người.

---

## Ghi chú dùng AI

Tôi dùng Claude (Anthropic, chatbot AI) trong bài này. Claude giải thích cách `lab.py` chấm Phần E, tính burn rate và % budget, gợi ý bộ luật cảnh báo, viết lại `lab.py` cho gọn, và phác thảo bản nháp báo cáo này. Claude cũng viết lại Phần B (bảng, giải thích, đề xuất lựa chọn (a) ở B3) từ `HUONG-DAN-PHAN-B.md`, không chạy lại lab. Claude viết Phần C (phân tích, bảng, lựa chọn và đánh đổi) từ `HUONG-DAN-PHAN-C.md`, không chạy lại lab và không mở mã nguồn hay `results/`. Claude viết lại Phần D và E từ `HUONG-DAN-PHAN-D-E.md`: số liệu chính thức và số "tính thêm" lấy từ hướng dẫn, các phép tính (L = λ × W, burn, % budget, độ trễ page) do Claude tính lại; không chạy lại lab, các con số ước tính (luật 60/5 ngưỡng 6, tỉ lệ 429 so với shed ở bước 28) chưa được kiểm chứng bằng chạy lại lab; riêng luật 60/5 đã được trợ lý đo thử trên bản sao, chưa đưa vào bản nộp. Phần tôi tự làm: các quyết định thiết kế (giữ nguyên SLO ở A1; chọn lựa chọn (a) ở B3; chọn `tenant_rate_per_s`, `tenant_burst`, `max_inflight`, `SHED_P95_TTFT_MS` ở Phần C, trợ lý chỉ cung cấp dữ liệu và ghi số vào `CONFIG`; viết bộ luật cảnh báo 14,4 / 6 / 1 trong `alerts.json`) và đưa code vào `policy.py`. Trợ lý (Claude Code) chạy các lệnh `lab.py` và `labkit` theo yêu cầu của tôi, viết `scripts/p95.py`, sửa một dòng bật `fallback_model` để đo thử, review breaker, soạn các tệp `notes/*.md` và rà từng con số của báo cáo. Code `policy.py` (retry, breaker, token bucket, shed) đến từ:sinh bằng Chat GPT từ docstring/TODO của tệp, tôi đọc lại, chạy kiểm bằng lab.py chaos/fairness; các tham số Phần C do tôi chọn sau nhiều lần đo. Cách tôi kiểm chứng đầu ra của AI: chạy lại lab nhiều lần (3–5 lần với mỗi cấu hình ở Phần C), tự tính p95 bằng `scripts/p95.py` và đối chiếu với `baseline.json` (A2), test 20 thread cùng gọi `allow()` của breaker, và đối chiếu từng con số trong báo cáo với `results/`.
