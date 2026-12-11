# Hướng dẫn viết Phần B của REPORT

Dữ liệu dưới đây lấy từ `results/` ở lần chạy `py lab.py all` cuối cùng (commit `383910f`), cộng các thư mục thử nghiệm `results/before/`, `results/exp-fallback/`, `results/exp-policy-v1/`.
Tài liệu chỉ có **dữ liệu và câu hỏi**. Nhận định, lựa chọn và đánh đổi bạn tự viết.

**Công thức mỗi mục:** khẳng định → số liệu (kèm đường dẫn) → cơ chế → đánh đổi hoặc giới hạn.

---

## B1. Bảng trước/sau theo từng hook

### Dữ liệu (chép được vào bảng)

Mỗi ô theo định dạng success / p95 TTFT (ms) / amp. Cột `ratelimit` thêm `good`.

| Thay đổi | errors | outage | ratelimit: success / good / p95 / amp |
|---|---|---|---|
| starter (`results/before/chaos.json`) | 0,768 / 172 / 1,0 | 0,0 / — / 1,0 | 0,852 / 0,852 / 188 / 1,0 |
| + fallback (`results/exp-fallback/chaos.json`) | 0,913 / 172 / 1,188 | 1,0 / 79 / 2,0 | 0,852 / 0,852 / 187 / 1,148 |
| + retry/backoff/breaker (`results/exp-policy-v1/chaos.json`) | 1,0 / 250 / 1,29 | 1,0 / 266 / 1,304 | 0,926 / 0,815 / 2172 / 1,469 |
| bản cuối (`results/chaos.json`) | 1,0 / 281 / 1,29 | 1,0 / 250 / 1,304 | 0,926 / 0,815 / 2125 / 1,457 |

Mục tiêu tự kiểm ([CHECKPOINTS.md](../CHECKPOINTS.md)): `errors` và `outage` có success ≥ 0,97, amp ≤ 1,6.

### Phân tích thêm từ log bản cuối (`results/chaos-*.requests.jsonl`)

| Kịch bản | Số lần thử mỗi request | Fallback | `mean_attempts` / `provider_calls` |
|---|---|---|---|
| `errors` | 1 lần: 54 · 2 lần: 10 · 3 lần: 5 | 0 / 69 | 1,29 / 89 |
| `outage` | 1 lần: 62 · **4 lần: 7** | 69 / 69 | 1,304 / 90 |
| `ratelimit` | 1 lần: 66 · 2 lần: 5 · 3 lần: 3 · 6 lần: 1 | 1 | 1,457 / 118 |

Ở `ratelimit`, **cả 9 request phải retry đều có TTFT > 800 ms**.

Lưu ý: dòng "+ retry/backoff/breaker" đổi cùng lúc nhiều hook. Hãy ghi rõ điều đó trong báo cáo, hoặc đo tách từng hook vào `results/exp-b-*` nếu muốn bảng chặt hơn.

### Câu hỏi

1. Ở `errors`, fallback **không được dùng lần nào** trong bản cuối. Vậy ở dòng "+ fallback", success tăng từ 0,768 lên 0,913 nhờ cơ chế gì? Ở bản cuối, hook nào thay vai trò đó?
2. Ở `outage`, vì sao có **7** request mất 4 lần thử (3 lần trên `main-large` + 1 lần trên fallback)?
   - Breaker mở sau 5 lần lỗi *liên tiếp*, nhưng nhiều request đang chạy song song.
   - Half-open probe chạy mỗi `breaker_reset_s` = 2 s, trong kịch bản dài 10 s, nên có bao nhiêu probe? Mỗi probe là một request phải thử bao nhiêu lần (`max_attempts`)?
3. Amp ở `outage` giảm từ 2,0 xuống 1,304. Tự tính amp tối thiểu lý thuyết khi có breaker, rồi so với số đo.
4. Ở `outage`, p95 tăng từ 79 ms (fallback-only) lên 250–266 ms. Những request nào kéo p95 lên?
5. Ở `errors`, p95 tăng từ 172 lên 250–281 ms. Thành phần nào của TTFT tăng (xem `backoff_delay`)? Vẫn còn cách 800 ms bao xa?
6. Ở `ratelimit`, `good_rate` = 0,815 = 66/81, đúng bằng số request **thành công ngay lần đầu**. Điều này nói gì về giá trị của retry trong kịch bản này?

---

## B2. Status được retry và lý do

### Dữ liệu

| Dữ kiện | Nguồn |
|---|---|
| Danh sách retry: 408, 429, 500, 502, 503, 504 | `submission/policy.py` → `is_retryable` |
| `max_attempts` = 3; `request_timeout_s` = 1,5 s | `submission/policy.py` → `CONFIG` |
| Timeout hoặc lỗi mạng → 504; stream rỗng → 502 | [vlab/gateway.py:104-109](../vlab/gateway.py#L104-L109) |
| Status cuối không thuộc 429/503/504 thì bị đổi thành 502 | [vlab/gateway.py:167](../vlab/gateway.py#L167) |
| Provider không trả 408 lần nào | tìm `408` trong `vlab/provider.py` |
| Status thực tế gặp trong chaos: chỉ có 503 và 429 | `status_codes` trong `results/before/chaos.json` |
| `errors`: 5 request phải thử 3 lần, 0 request thất bại | `results/chaos-errors.requests.jsonl` |

### Câu hỏi

1. Chia status thành hai nhóm: *thử lại có thể cho kết quả khác* và *thử lại chắc chắn như cũ*. 4xx (400, 401, 404) thuộc nhóm nào? Retry chúng gây hại gì cho `amplification`?
2. Với 20% lỗi độc lập và 3 lần thử, xác suất cả 3 lần đều hỏng là bao nhiêu? Với 69 request thì kỳ vọng bao nhiêu request thất bại? So với số đo.
3. 429 và 503 đều là lỗi "tạm thời". Provider gửi kèm thông tin gì khác nhau, và điều đó ảnh hưởng thế nào tới cách retry?
4. 504 với timeout 1,5 s: một lần timeout cộng một lần retry tốn ít nhất bao nhiêu TTFT? Vẫn retry 504 thì được gì, mất gì?
5. Chat completion có idempotent không? Nếu provider đã stream một phần rồi lỗi thì sao? Nếu thao tác là "tạo đơn hoàn tiền" thì sao?
6. 408 chưa từng xuất hiện trong lab. Bạn giữ nó với lý do gì? Hãy nói rõ là "chưa được đo".
7. Vì sao `max_attempts` = 3 mà không phải 2 hay 5? Liên hệ với ngưỡng amp ≤ 1,6 và xác suất ở câu 2.

---

## B3. Đánh đổi `retry-after` với TTFT ở `ratelimit`

### Dữ liệu

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| `retry-after` nhỏ nhất | **1 s**: `max(1, round(wait))` | [vlab/provider.py:162](../vlab/provider.py#L162) |
| `backoff_delay` khi có `retry_after_s` | `max(jitter, min(retry_after, 1,0))`, tức luôn ≥ 1 s | `submission/policy.py`, `BACKOFF_CAP_S` = 1,0 |
| TTFT đo từ `t0`, gồm cả thời gian `sleep` | | [vlab/gateway.py:114, 151, 159](../vlab/gateway.py#L114) |
| Khoảng dư TTFT | 800 − 125 = 675 ms | `results/baseline.json` |
| ITPM ở `ratelimit` | 15 000 token/phút ÷ 72 ≈ 3,5 req/s mỗi key; `shop` gửi 8 req/s | [lab.py:194](../lab.py#L194), `vlab/provider.py:35` |
| starter: success / good | 0,852 / 0,852; 12 lần `provider_429`, không retry | `results/before/chaos.json` |
| bản cuối: success / good / p95 / amp | 0,926 / **0,815** / 2125 ms / 1,457 | `results/chaos.json` |
| bản cuối: reason lỗi | `provider_429`: 3 · **`breaker_open`: 3** | `results/chaos-ratelimit.requests.jsonl` |
| Request phải retry mà vẫn kịp SLO | **0 / 9** | như trên |
| Breaker coi 429 là lỗi | `br.record(last_status == 200)` | [vlab/gateway.py:155](../vlab/gateway.py#L155) |
| Rate limit tính **theo key**, không theo model | | `vlab/provider.py:158` |

### Câu hỏi

1. So `retry-after` nhỏ nhất (1 s) với khoảng dư TTFT (675 ms). Có cách retry 429 nào vừa tôn trọng `retry-after` vừa kịp SLO không?
2. Retry làm success tăng (+0,074) nhưng good giảm (−0,037) so với starter. Với khách hàng, nhận câu trả lời sau hơn 1 giây có tốt hơn nhận lỗi ngay không? Với SLO thì sao? Hai góc nhìn này có mâu thuẫn không?
3. Vì sao có 3 lần `breaker_open`? Chuỗi 429 liên tiếp đã làm gì với breaker của `main-large`? Khi rate limit tính theo key, chuyển sang `fallback-small` có cứu được không? Xem `fallback_share` = 0,013.
4. Ba lựa chọn:
   - (a) giữ như hiện tại: chờ `retry-after`, cap 1 s;
   - (b) không retry 429;
   - (c) retry 429 nhưng bỏ cuộc ngay nếu `retry-after` lớn hơn khoảng dư TTFT.

   Mỗi lựa chọn ảnh hưởng thế nào tới success, good, amp và tải lên provider? Gọi sớm hơn `retry-after` thì gần như chắc chắn lại nhận 429. Muốn có số thật thì sửa `policy.py` và đo vào `results/exp-b-*`.
5. Bạn chọn đánh đổi nào cho bản nộp, và vì sao? Nếu giữ (a) thì phải bảo vệ được việc `good` thấp hơn starter.
6. Có nên để 429 làm mở breaker không? Bạn không sửa được gateway, nhưng có thể ghi nhận đây là hạn chế của thiết kế và đề xuất cách khác.
7. Ở tầng gateway, có cách nào *tránh* chạm ITPM ngay từ đầu không, ví dụ giới hạn theo token cho mỗi key? Liên hệ với C3.

---

## Kiểm tra trước khi chuyển sang Phần C

- [ ] Bảng B1 không còn ô `_(điền)_`, mỗi dòng có đường dẫn tệp.
- [ ] B1 có ít nhất một đoạn giải thích *vì sao* số thay đổi giữa các dòng, không chỉ chép bảng.
- [ ] B2 có danh sách status, lý do theo nhóm, và nhắc đến idempotency.
- [ ] B3 có số 1 s so với 675 ms, cặp success/good trước và sau, và lựa chọn của bạn kèm lý do.
- [ ] Nếu bạn sửa `policy.py` để thử (b) hoặc (c), nhớ chạy lại `py lab.py all` trước khi chốt số trong báo cáo.
