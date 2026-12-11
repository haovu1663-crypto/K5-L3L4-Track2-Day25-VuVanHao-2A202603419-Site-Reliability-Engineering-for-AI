# Hướng dẫn viết Phần C của REPORT

Số liệu chính thức lấy từ lần chạy `py lab.py all` cuối (commit `383910f`): `results/fairness.json`, `results/fairness.requests.jsonl`, `results/before/fairness.*`.
Các thư mục `results/exp-c-v1/` và `results/exp-tune*/` là các lần thử tham số. Chúng được đo khi `lab.py` đang bị sửa ngoài ý muốn, nên chỉ dùng để nói về **xu hướng** giữa các lần thử, và nên ghi chú điều đó trong báo cáo.

Tài liệu chỉ có **dữ liệu và câu hỏi**. Nhận định, lựa chọn và đánh đổi bạn tự viết.
Công thức mỗi mục: khẳng định → số liệu (kèm đường dẫn) → cơ chế → đánh đổi hoặc giới hạn.

---

## Bối cảnh chung

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| Kịch bản `fairness` | `noisy` 30 req/s + `shop` 5 req/s, 10 s | [lab.py:222](../lab.py#L222) |
| Capacity lab in ra | "~15 req/s" | như trên |
| Slot decode `main-large` | 6 | [vlab/provider.py:32](../vlab/provider.py#L32) |
| W khi không xếp hàng | `total_ms` trung bình ≈ 396 ms | `results/baseline.requests.jsonl` |
| Capacity theo Little's law | 6 ÷ 0,396 ≈ 15 req/s | |
| ITPM mỗi key (bình thường) | 60 000 ÷ 72 token ≈ 13,9 req/s | `vlab/provider.py:35` |
| Thứ tự kiểm tra trong gateway | auth → `TokenBucket.allow()` (429) → `should_shed()` (503) → breaker → provider | [vlab/gateway.py:122-133](../vlab/gateway.py#L122-L133) |
| Xô token | một xô **cho mỗi tenant**, dùng chung giữa các thread | [vlab/gateway.py:64-69](../vlab/gateway.py#L64-L69) |
| `should_shed` | **không** biết request thuộc tenant nào, chỉ nhận `inflight` và p95 gần đây | [vlab/gateway.py:131](../vlab/gateway.py#L131) |
| Một bộ `tenant_rate_per_s` / `tenant_burst` cho **mọi** tenant | | `submission/policy.py` → `CONFIG` |

Tải theo từng lệnh, mà cấu hình phải thoả **đồng thời**:

| Lệnh | Tải mỗi tenant | Nguồn |
|---|---|---|
| `baseline` (15 s), `chaos` (10 s) | `shop` 8 req/s | [lab.py:173](../lab.py#L173) |
| `fairness` (10 s) | `noisy` 30, `shop` 5 req/s | [lab.py:222](../lab.py#L222) |
| `ramp` (6 s mỗi bước) | tổng ÷ 3 cho `shop`, `bank`, `batch`; bước 28 → ≈ 9,3 req/s mỗi tenant | [lab.py:236-245](../lab.py#L236-L245) |

---

## C1. Cách chọn `tenant_rate_per_s`, `tenant_burst`

### Dữ liệu 1: request dồn nhiều nhất trong một cửa sổ trượt

Mô phỏng 2000 lần, cùng mô hình `expovariate` mà lab dùng.

| Tải | Kéo dài | w = 0,5 s (p95 / p99) | w = 1 s (p95 / p99) | w = 2 s (p95 / p99) |
|---|---|---|---|---|
| `shop` 8 req/s (baseline) | 15 s | 13 / 14 | 19 / 20 | 29 / 32 |
| `shop` 8 req/s (chaos) | 10 s | 12 / 14 | 18 / 20 | 29 / 31 |
| `shop` 5 req/s (fairness) | 10 s | 9 / 10 | 13 / 15 | 20 / 22 |
| 1 tenant ở ramp 28 (≈ 9,3 req/s) | 6 s | 13 / 14 | 19 / 21 | 31 / 34 |

**Điều kiện không chặn tenant hợp lệ:** `burst + rate × w ≥ số request dồn nhiều nhất trong w`, phải đúng với **mọi** w.

### Dữ liệu 2: các lần thử tham số

| Lần thử | rate / burst / max_inflight / SHED_P95 (ms) | 429 ở baseline | `shop.good_rate` các lần chạy | Thư mục |
|---|---|---|---|---|
| ban đầu | 50 / 100 / 200 / 2000 | 0 | 0,11 (p95 12,3 s) | commit `9378637`, `results/fairness.json` lúc đó |
| 1 | 9 / 8 / 16 / 500 | **6/137** | 1,0 · 0,97 · 0,83 | `results/exp-c-v1/`, commit `eb038fc` |
| 2 | 10 / 12 / 14 / 500 | 0 | 0,86 · 0,92 · 0,92 | `results/exp-tune-{1..3}/` |
| 3 | 10 / 12 / 14 / 800 | 0 | 0,97 · 0,94 · 0,75 · 0,92 · 0,81 | `results/exp-tune2-{1..5}/` |
| 4 | 10 / 12 / 18 / 800 | 0 | 0,89 · 0,86 · 0,92 · 0,92 · 0,92 | `results/exp-tune3-{1..5}/` |
| **5 (nộp)** | **10 / 10 / 18 / 800** | **1/137** | 0,94 · 0,92 · 0,97 · 0,94 · 0,97; chính thức **1,0** | `results/exp-tune4-*/`, `results/fairness.json` |

Chi tiết đáng chú ý:
- **Lần thử 2:** `shop` mất 3–5 request trên 36, **toàn bộ do bị shed**, 0 request trễ.
- **Lần thử 4:** `shop` bị shed **đúng 3 request ở cả 5 lần chạy**. Các lần shed và trễ đều rơi vào khoảng request #29–#83 trên 341, tức **khoảng 2,5 s đầu**.
- **Lần thử 5:** shed rơi vào request #69–#99; 0 request trễ.
- **Bản nộp, chính thức:** `noisy` được nhận **109** request trong 10 s; **0** request bị shed (`results/fairness.requests.jsonl`).

### Câu hỏi

1. Viết ba ràng buộc thành bất đẳng thức:
   - (a) không chặn `shop` ở baseline/chaos;
   - (b) tải nhận vào ở fairness ≤ capacity;
   - (c) ramp.

   Thay số của bản nộp vào để kiểm.
2. Vì sao dùng trung bình 8 req/s là không đủ? Dùng bảng dữ liệu 1 để giải thích lần thử 1 bị 6/137 lần 429: 8 + 9 × 1 = ? so với 19.
3. Thay rate = 10, burst = 10 vào bất đẳng thức ở w = 0,5 / 1 / 2 s. Cửa sổ nào sát nhất? Điều đó giải thích thế nào việc bản nộp vẫn chặn **1/137** request ở baseline, lần chạy nào cũng đúng 1 request (thời điểm đến được sinh từ `seed`)?
4. Kiểm công thức: `noisy` được nhận tối đa `burst + rate × 10 s` = ? So với 109 đo được thì sao?
5. Burst lớn giúp gì cho baseline? Gây hại gì cho fairness? Dùng dữ kiện "shed dồn vào 2,5 s đầu" và câu hỏi: trong giây đầu tiên, gateway nhận bao nhiêu request của `noisy` (burst + rate) cộng 5 của `shop`, so với capacity 15?
6. Vì sao giảm burst từ 12 xuống 10 lại làm fairness ổn định hơn (3/5 → 5/5), đổi lại baseline bị chặn 1 request? Đây là lỗi hay lựa chọn có chủ đích? Bạn bảo vệ thế nào (SLO 99%: 136/137 = 0,9927)?
7. `max_inflight` và `SHED_P95_TTFT_MS`:
   - Lần thử 2 → 3 (SHED 500 → 800): vì sao ngưỡng thấp hơn SLO lại shed thừa?
   - Lần thử 3 → 4 (max_inflight 14 → 18): độ dao động thay đổi thế nào? p95 của `shop` thay đổi thế nào?
   - Mỗi request vượt số slot làm request mới chờ thêm khoảng W ÷ 6 ≈ 66 ms. Trần 18 tương ứng tối đa bao nhiêu ms xếp hàng?
8. Vì sao phải chạy mỗi cấu hình 3–5 lần? Một lần chạy "đạt" có đủ để kết luận không? Dẫn lần thử 3: 0,97 và 0,75 với **cùng một cấu hình**.
9. (Trung thực) Các lần thử được đo khi `lab.py` đang bị sửa. Bạn ghi nhận điều đó thế nào, và vì sao kết luận vẫn dựa được vào bản chính thức?

---

## C2. 503 sớm so với xếp hàng, số `shop` và `noisy` trước và sau

### Dữ liệu

| | Nguồn | Tenant | requests | success | **good** | TTFT p50 / p95 | Kết quả |
|---|---|---|---|---|---|---|---|
| starter | `results/before/fairness.json` | `shop` | 36 | 1,0 | **0,111** | 6766 / 9906 ms | 200: 36 (**32 trễ > 800 ms**) |
| starter | như trên | `noisy` | 305 | 0,905 | **0,059** | 5953 / 9875 ms | 200: 276 (258 trễ) · 429 `provider_429`: 28 · 504: 1 |
| bản nộp | `results/fairness.json` | `shop` | 36 | 1,0 | **1,0** | 187 / 641 ms | 200: 36 (0 trễ) |
| bản nộp | như trên | `noisy` | 305 | 0,357 | **0,357** | 172 / 703 ms | 200: 109 (0 trễ) · 429 `tenant_rate_limit`: 196 |
| starter | | **tất cả** | 341 | 0,915 | 0,065 | 5969 / 9891 ms | 312 thành công, chỉ khoảng 22 request đạt SLO |
| bản nộp | | **tất cả** | 341 | 0,425 | 0,425 | 172 / 641 ms | 145 thành công, cả 145 đạt SLO |

Tỉ lệ bị shed theo tenant ở lần thử 3, lần chạy 5 (`results/exp-tune2-5/`): `shop` 7/36 ≈ **19%**, `noisy` 14/305 ≈ **5%**.

### Câu hỏi

1. Ở starter, `shop` có success **1,0** mà good **0,111**. Với người dùng, chờ 6,8 s (p50) mới thấy chữ đầu tiên nghĩa là gì?
2. Ở bản nộp, `noisy` bị từ chối 196 request, vậy mà `noisy.good_rate` **tăng** từ 0,059 lên 0,357, tức số request đạt SLO tăng từ khoảng 18 lên 109. Giải thích vì sao từ chối nhiều hơn lại phục vụ tốt hơn cho *chính* tenant bị từ chối.
3. Tính **goodput** (số request đạt SLO mỗi giây) của toàn hệ thống trước và sau. Hệ thống làm *ít* request thành công hơn (312 → 145) mà goodput lại tăng. Vì sao?
4. Một request xếp hàng 10 s rồi "thành công" đã tốn gì: slot decode, token, chi phí provider? Nó lấy chỗ của ai?
5. 429 từ token bucket khác 503 từ `should_shed` thế nào: ai bị chặn, dựa trên tín hiệu gì? Lớp nào **cô lập** tenant, lớp nào là **lưới an toàn chung**? Ở bản nộp, shed bắn 0 lần. Vậy lớp nào đã làm toàn bộ việc?
6. Shed theo `inflight` toàn cục phạt tenant nhỏ nặng hơn (19% so với 5%). Vì sao? Có cách nào làm shed công bằng hơn, ví dụ shed theo tenant hoặc ưu tiên tenant chưa dùng hết phần của mình?
7. 28 lần 429 của `noisy` ở starter đến từ đâu (`reason` = `provider_429`)? Vì sao 30 req/s của `noisy` vượt ITPM của *key* đó (≈ 13,9 req/s)? Bản nộp có còn `provider_429` không, và vì sao?
8. Fail fast còn lợi ích gì cho client? Một 429 nhanh kèm `retry-after` giúp client lập kế hoạch, còn chờ 10 s rồi timeout thì không.

---

## C3. Token bucket khi có nhiều replica và bản production

### Dữ liệu

| Dữ kiện | Nguồn |
|---|---|
| Xô lưu trong bộ nhớ process: `self._tokens`, `self._last`, `threading.Lock` | `submission/policy.py` → `TokenBucket` |
| Gateway tạo xô trong dict `self.buckets` của *một* đối tượng `Gateway` | [vlab/gateway.py:58, 64-69](../vlab/gateway.py#L64-L69) |
| Demo rate limiter: sliding window counter, lưu trong bộ nhớ, ghi chú "production: thay bằng Redis" | `demos/api-gateway/production/rate_limiter.py:5-9` |
| Demo scaling có Redis + nhiều instance + Nginx | `demos/scaling-reliability/production/` (`docker-compose.yml`, `nginx.conf`, `test_stateless.py`) |
| Provider giới hạn theo **input token** mỗi phút, không theo request | `vlab/provider.py:16-17, 35, 158` |
| Prompt của lab ≈ 72 input token mỗi request | `results/baseline.requests.jsonl` |

### Câu hỏi

1. Với N replica gateway sau load balancer, mỗi replica một xô `rate` req/s, một tenant thực sự được bao nhiêu? Nếu load balancer chia không đều (sticky session, kết nối dài) thì sao?
2. Có ba cách để có giới hạn toàn cục:
   - (a) chia rate cho N;
   - (b) xô dùng chung trong Redis, cập nhật nguyên tử bằng `INCR` hoặc Lua script;
   - (c) định tuyến tenant về cố định một replica.

   Mỗi cách đánh đổi gì về độ chính xác, độ trễ thêm mỗi request, và điểm lỗi đơn? Khi N thay đổi do autoscale thì cách nào gãy?
3. Nếu Redis chết thì gateway nên **fail-open** (cho qua hết) hay **fail-closed** (chặn hết)? Với tenant trả tiền và với provider có hạn mức cứng thì câu trả lời có khác không?
4. Production nên giới hạn theo **token** chứ không chỉ theo request. Vì sao, khi provider tính ITPM theo input token và độ dài prompt mỗi tenant khác nhau? Khi gateway chưa biết số output token trước, bạn ước lượng thế nào?
5. Khi trả 429 cho tenant, gateway có nên gửi `retry-after` không? Giá trị đó tính từ trạng thái xô thế nào? Liên hệ với B3 ở chiều ngược lại: lúc đó gateway là *client* của provider, giờ gateway là *server* của tenant.
6. Bản lab dùng **một** bộ tham số cho mọi tenant. Production thường có hạn mức theo gói dịch vụ. Điều đó thay đổi gì với ràng buộc "tổng hạn mức ≤ capacity"? Có nên cho phép "oversubscribe" không?
7. Burst đầy lúc khởi động là một rủi ro (dữ liệu 2, lần thử 4). Ở production, khi một replica mới khởi động hoặc deploy lại, mọi tenant có xô đầy cùng lúc. Hệ quả là gì?

---

## Kiểm tra trước khi chuyển sang Phần D

- [ ] C1 có các bất đẳng thức, thay số bản nộp vào, và giải thích 1/137 request bị chặn ở baseline là đánh đổi có chủ đích.
- [ ] C1 có bảng các lần thử, ít nhất tóm tắt, và ghi chú về độ dao động giữa các lần chạy.
- [ ] C1 ghi rõ các lần thử đo khi `lab.py` bị sửa; số chính thức lấy từ `results/fairness.json`.
- [ ] C2 có số `shop` và `noisy` trước/sau kèm đường dẫn, và giải thích vì sao từ chối nhiều hơn lại tăng goodput.
- [ ] C3 trả lời câu hỏi nhiều replica bằng số (N × rate), có ít nhất một phương án production kèm đánh đổi.
- [ ] Nếu sửa `policy.py` thì chạy lại `py lab.py all` trước khi chốt số.
