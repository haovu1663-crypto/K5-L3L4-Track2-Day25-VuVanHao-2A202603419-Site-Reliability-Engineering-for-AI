# Hướng dẫn tự viết các hook trong `submission/policy.py`

Ghi chú học tập cho Phần B và C. Tài liệu này mô tả **cần làm gì, vì sao, và dễ sai ở đâu** cho từng hook.
Nó không chứa code hoàn chỉnh và không đưa số `CONFIG` đã tinh chỉnh: bạn tự viết, tự chọn số và bảo vệ bằng số đo.

Quy tắc của lab: chỉ dùng thư viện chuẩn, không `import` từ `vlab/`, giữ nguyên chữ ký hàm.

---

## 0. Gateway gọi các hook ở đâu

Mỗi request đi qua [vlab/gateway.py](../vlab/gateway.py), hàm `handle()`:

```
t0 = monotonic()                                   ← TTFT tính từ đây
1. tenant = API_KEYS[x-api-key]        sai key → 401
2. bucket(tenant).allow()              False   → 429 reason=tenant_rate_limit     (C1)
3. should_shed(inflight, p95_gần_đây)  True    → 503 reason=shed                  (C2)
4. inflight += 1
5. for model in [primary_model, fallback_model?]:
       if not breaker(model).allow():  → bỏ qua model, reason=breaker_open        (B2)
       for attempt in 0 .. max_attempts-1:
           if attempt > 0: sleep(backoff_delay(attempt, retry_after, rng))        (B1)
           gọi provider
           breaker.record(status == 200)
           200 → TTFT = first_token − t0, trả về
           if not is_retryable(status): break → sang model kế                     (B1)
6. hết cách → trả status cuối (429/503/504, còn lại thành 502)
```

Những sự thật rút ra từ code, nên nắm trước khi viết:

| Sự thật | Hệ quả cho bạn |
|---|---|
| TTFT đo từ `t0`, gồm cả mọi lần `sleep` và mọi lần thử hỏng | Mỗi giây backoff là một giây TTFT. Retry *có giá*. |
| Có **một** `TokenBucket` cho mỗi tenant và **một** `CircuitBreaker` cho mỗi model, dùng chung giữa mọi thread | Hai class này phải an toàn luồng. |
| `max_attempts` tính **riêng cho từng model** | Số lần gọi tối đa mỗi request = `max_attempts × số model`. Liên quan trực tiếp tới `amplification`. |
| `record()` nhận `bool`, và 429 cũng thành `False` | Breaker không phân biệt "model chết" với "bị rate limit". |
| `retry_after` chỉ có giá trị khi provider gửi header (thực tế là với 429); với 503 thì là `None` | `backoff_delay` phải chạy được với cả hai trường hợp. |
| Gateway tự kẹp `sleep` trong khoảng `[0, 30]` giây | Kẹp này chỉ để an toàn. Cap theo SLO là việc *bạn* phải làm. |
| Timeout hoặc lỗi mạng → 504; stream rỗng → 502 | Hai status này cũng có thể tới `is_retryable`. |
| `should_shed` được gọi **trước** khi `inflight += 1` | `inflight` là số request *đang* ở trong gateway, chưa tính request mới. |
| `recent_p95_ttft_ms` là `None` khi chưa đủ 20 mẫu | `should_shed` phải xử lý `None`. |

Thứ tự nên làm: `is_retryable` → `backoff_delay` → `CircuitBreaker` → `CONFIG` của Phần B → `TokenBucket` → `should_shed`.
Sau **mỗi** bước chạy đo lại và ghi một dòng vào bảng B1 hoặc mục C.

---

## 1. `is_retryable(status) -> bool` (B1)

**Mục tiêu:** chỉ retry lỗi *tạm thời*, tức thử lại có cơ hội thành công.

**Phân loại cần tự lập luận.** Với mỗi status, hỏi: "nếu gửi lại *y hệt* request này, kết quả có thể khác không?"

| Nhóm | Ví dụ | Gợi ý suy nghĩ |
|---|---|---|
| Lỗi do request của mình | 400, 401, 403, 404, 422 | Gửi lại y hệt thì có khác được không? |
| Bị giới hạn | 429 | Provider *bảo* chờ bao lâu. Thử lại ngay có ích không? Thử lại sau `retry-after` thì sao? |
| Lỗi phía server, tạm thời | 500, 502, 503, 504 | Ở lab, 503 là lỗi ngẫu nhiên 20%. 504 có thể là timeout. Retry một request *đã timeout* thì tốn bao nhiêu TTFT? |

**Dễ sai:**
- Retry mọi thứ khác 200, kể cả lỗi 4xx của chính mình. Hậu quả là tải tăng mà không được gì.
- Quên rằng retry chỉ an toàn khi request **idempotent**. Một lần gọi chat completion có idempotent không? Nếu provider đã bắt đầu sinh token rồi mới lỗi thì sao? Hãy nghĩ câu này cho B2.

**Ghi vào REPORT (B2):** danh sách status được retry kèm lý do cho từng nhóm.

---

## 2. `backoff_delay(attempt, retry_after_s, rng) -> float` (B1)

**Mục tiêu:** trả về số giây chờ trước lần retry thứ `attempt`. `attempt = 1` là lần retry đầu tiên, `0` không bao giờ được truyền vào.

**Ba thành phần cần có:**

1. **Exponential:** khoảng chờ trần tăng gấp đôi theo `attempt`: `base × 2^attempt`, rồi kẹp bởi một `cap`.
2. **Full jitter:** chọn ngẫu nhiên đều trong `[0, khoảng_trần]`, không cộng thêm một phần cố định. Đọc bài của AWS (*Exponential Backoff And Jitter*) để tự giải thích vì sao full jitter làm các client "tản ra" tốt hơn equal jitter khi nhiều request cùng hỏng một lúc.
3. **Tôn trọng `retry-after`:** khi `retry_after_s` không phải `None`, provider đã nói rõ "đừng gọi lại trước X giây". Gọi sớm hơn thì gần như chắc chắn lại nhận 429, tức là tốn thêm một lần gọi (tăng `amplification`) mà không được gì.

**Xung đột phải tự quyết (đây là B3):** nếu `retry-after` dài hơn phần ngân sách TTFT còn lại thì sao?
- Chờ đủ: request *có thể* thành công nhưng TTFT vượt SLO. Request đó thành công nhưng không "good".
- Không chờ, hoặc chờ ít hơn: gần như chắc chắn lại nhận 429.
- Cách thứ ba: thôi không retry nữa và để request thất bại nhanh.

So sánh ba cách bằng hai trường `success_rate` và `good_rate` trong kịch bản `ratelimit`. Đừng chọn theo cảm giác.

**Công cụ thư viện chuẩn:** dùng **`rng`** được truyền vào, ví dụ `rng.uniform(a, b)` hoặc `rng.random()`. Không dùng module `random` toàn cục. Lý do: gateway tạo `rng` từ `seed = 25` (xem `meta.seed`), nên dùng `rng` thì kết quả lặp lại được giữa các lần chạy và giảng viên chạy lại cũng ra số giống bạn.

**Chọn `base` và `cap` thế nào (không có số sẵn):**
- Lấy SLO TTFT trừ đi TTFT bình thường (xem `results/baseline.json`). Đó là khoảng "dư" bạn có thể tiêu cho chờ đợi.
- Một request có thể retry nhiều lần, mỗi lần còn tốn thời gian gọi provider. Tổng của chúng phải nằm trong khoảng dư đó.
- Ghi phép tính này vào REPORT. Con số không cần "đẹp", chỉ cần có lý do.

**Dễ sai:**
- Trả số âm. Gateway kẹp về 0, nhưng đó là dấu hiệu logic sai.
- Quên trường hợp `retry_after_s = 0`. Khác `None` thế nào?
- Để `retry-after` thắng cả `cap` mà không nghĩ đến SLO, hoặc ngược lại, để `cap` cắt ngắn `retry-after` mà không nghĩ đến 429 lặp lại.

---

## 3. `CircuitBreaker` (B2)

**Mục tiêu:** ngừng gọi một model đang chết, cho nó thời gian hồi phục, rồi thử lại thận trọng.

### Bảng chuyển trạng thái

| Trạng thái | `allow()` | `record(True)` | `record(False)` |
|---|---|---|---|
| **closed** | `True` | đặt lại bộ đếm lỗi liên tiếp | tăng bộ đếm; nếu ≥ `failure_threshold` → **open**, ghi thời điểm mở |
| **open** | `False`; *nhưng* nếu đã qua `reset_s` kể từ lúc mở → chuyển **half-open** và trả `True` cho đúng request này (probe) | — | — |
| **half-open** | `False` cho mọi request khác khi probe đang chạy | → **closed**, đặt lại bộ đếm | → **open**, ghi thời điểm mở mới |

### Cần lưu gì trong `__init__`
- `state`: đã có sẵn.
- Bộ đếm **lỗi liên tiếp**. "Liên tiếp" nghĩa là một lần thành công sẽ đưa nó về 0.
- Thời điểm mở. Dùng `now()` ở cuối tệp (`time.monotonic()`). Tự trả lời: vì sao không dùng `time.time()`? Gợi ý: đồng hồ hệ thống có thể bị chỉnh lùi.
- Một `threading.Lock()`, giống `TokenBucket.__init__`.

### Mẫu dùng lock (khối xây dựng, không phải lời giải)

```python
with self.lock:
    # đọc trạng thái, quyết định, và ghi trạng thái mới
    # TẤT CẢ trong cùng một khối, để không thread nào chen vào giữa
    ...
```

### Dễ sai
1. **Hai probe cùng lúc.** Nếu đoạn "kiểm tra đã qua `reset_s` chưa" và đoạn "chuyển sang half-open" nằm ở hai khối lock khác nhau, hai thread có thể cùng lọt qua. Cả hai phải ở trong **một** `with self.lock:`.
2. **Kẹt ở half-open.** Breaker chỉ thoát khỏi half-open khi probe gọi `record()`. Đọc [vlab/gateway.py](../vlab/gateway.py): mỗi lần `allow()` trả `True` có *luôn* dẫn tới đúng một lần `record()` không? Còn các lần retry *trong cùng* request probe thì sao, mỗi lần đều gọi `record()`?
3. **Mở nhầm vì lỗi ngẫu nhiên.** Kịch bản `errors` có 20% lỗi độc lập. Xác suất gặp N lỗi liên tiếp là 0,2^N. Tự tính với vài giá trị N, rồi tự hỏi: breaker mở nhầm có hại gì khi bạn đã có fallback?
4. **429 làm mở breaker.** Ở kịch bản `ratelimit`, nếu breaker mở vì 429 thì request bị đẩy sang fallback, nhưng rate limit tính theo **key**, nên fallback cũng nhận 429. Bạn không sửa được gateway, nhưng nên *ghi nhận* hiện tượng này trong B3.

### Tự kiểm không cần chạy cả lab
Tạo một breaker trong REPL (`py -i submission/policy.py`) với `reset_s` nhỏ, rồi:
- gọi `record(False)` đủ ngưỡng → kiểm `allow()` là `False`;
- chờ quá `reset_s` → `allow()` phải `True` **một lần**, lần gọi thứ hai phải `False`;
- `record(True)` → trạng thái về `closed`.

Muốn kiểm hai probe đồng thời thì chạy nhiều `threading.Thread` cùng gọi `allow()` ngay sau khi hết `reset_s` và đếm xem có bao nhiêu `True`.

---

## 4. `CONFIG` cho Phần B

| Khoá | Câu hỏi để chọn |
|---|---|
| `fallback_model` | Model nào có sẵn trong [vlab/provider.py](../vlab/provider.py)? Nó nhanh hơn hay chậm hơn, nhiều hay ít slot hơn, và *đánh đổi chất lượng* gì? |
| `max_attempts` | Với tỉ lệ lỗi p, xác suất mọi lần thử đều hỏng là bao nhiêu? Mỗi lần thêm tăng `amplification` tối đa bao nhiêu? Ngưỡng tự kiểm là `amplification ≤ 1,6`. |
| `request_timeout_s` | Một lần gọi treo lâu nhất là bao lâu thì vẫn còn cơ hội retry *trong* SLO? |
| `breaker_failure_threshold` | Đủ thấp để mở nhanh khi model chết hẳn (`outage`), đủ cao để không mở vì lỗi ngẫu nhiên (`errors`). Dùng 0,2^N để lập luận. |
| `breaker_reset_s` | Ngắn quá thì gõ liên tục vào model chết, dài quá thì chậm phát hiện model đã sống lại. Ảnh hưởng thế nào tới `amplification` ở `outage`? |

Mỗi giá trị cần **một câu lý do + một con số đo** trong REPORT.

---

## 5. `TokenBucket` (C1)

**Mục tiêu:** mỗi tenant được trung bình `rate_per_s` request/giây, cho phép dồn tối đa `burst` request.

**Mô hình:**
- Xô chứa tối đa `burst` token, ban đầu đầy.
- Token được nạp thêm liên tục với tốc độ `rate_per_s` mỗi giây, không vượt quá `burst`.
- Mỗi request lấy 1 token. Còn token thì `allow()` trả `True`, hết token thì trả `False`, và gateway trả 429.

**Cách nạp không cần thread nền ("lazy refill"):** lưu số token hiện có và thời điểm cập nhật cuối. Mỗi lần `allow()`:
1. tính số giây đã trôi qua từ lần cập nhật cuối;
2. cộng thêm `giây × rate_per_s` token, kẹp ở `burst`;
3. cập nhật thời điểm;
4. nếu có ≥ 1 token thì trừ 1 và trả `True`, ngược lại trả `False`.

Cả bốn bước phải nằm trong **một** `with self.lock:`, vì một tenant có nhiều thread gọi cùng lúc.

**Dễ sai:**
- Dùng `int` cho số token, làm mất phần lẻ khi nạp ở tốc độ không nguyên.
- Quên kẹp ở `burst`, khiến tenant im lặng lâu rồi được "xả" không giới hạn.
- Tạo một xô chung cho mọi tenant. Gateway đã tạo xô riêng cho từng tenant; bạn chỉ viết class.

**Chọn `tenant_rate_per_s`, `tenant_burst` (C1):** không có số sẵn. Hãy tự hỏi:
- Tenant `shop` gửi bao nhiêu req/s trong kịch bản `fairness`? Xem log hoặc `results/fairness.json`.
- Hệ thống phục vụ tổng cộng được bao nhiêu? Gợi ý: số slot và Little's law, rồi đối chiếu với Phần D.
- Đặt limit dưới tải *bình thường* của một tenant hợp lệ thì chuyện gì xảy ra?

**C3 (production):** token bucket nằm trong bộ nhớ của *một* process. Nếu có 3 replica gateway, mỗi replica một xô thì tenant thực sự được bao nhiêu? Đọc `demos/api-gateway/` (Nginx + Redis) để thấy cách làm xô dùng chung.

---

## 6. `should_shed(inflight, recent_p95_ttft_ms) -> bool` (C2)

**Mục tiêu:** từ chối *ngay* (503) những request gần như chắc chắn sẽ trễ SLO, thay vì để chúng xếp hàng và kéo trễ cả những request khác.

**Hai tín hiệu bạn có:**
1. `inflight`: số request đang ở trong gateway. So với `CONFIG["max_inflight"]`, đọc trong hàm qua biến module `CONFIG`.
2. `recent_p95_ttft_ms`: p95 TTFT của khoảng 50 request vừa xong, hoặc `None` khi chưa đủ dữ liệu.

**Câu hỏi để thiết kế:**
- `main-large` có bao nhiêu slot decode? Khi `inflight` vượt số slot, request thừa làm gì? Nó xếp hàng, và thời gian xếp hàng cộng thẳng vào TTFT.
- Little's law: `L = λ × W`. Nếu biết thời gian phục vụ một request (W) và số slot (L tối đa), thì λ tối đa là bao nhiêu? Câu này nối sang Phần D.
- Shed theo latency có nguy cơ **tự khoá**: nếu bạn shed khi p95 cao, sẽ không có request mới nào hoàn thành để p95 giảm xuống. `recent_ttft` chỉ được cập nhật khi có request *thành công*. Làm sao để tránh việc không bao giờ thoát được trạng thái shed?
- `None` nghĩa là chưa đủ dữ liệu: shed hay không shed?

**Đừng** đoán kịch bản đang chạy, ví dụ bằng cách đếm thời gian hay đọc tên tenant. Policy chỉ được phản ứng theo tín hiệu gateway đưa vào.

**Ghi vào REPORT (C2):** so sánh `shop.good_rate` và `noisy` trước/sau. Vì sao 503 *sớm* lại tốt hơn cho người dùng và cho goodput so với để request chờ rồi trễ?

---

## 7. Quy trình đo cho mỗi thay đổi

```powershell
$env:PYTHONUTF8 = "1"
py lab.py chaos --out results/exp-<tên-thay-đổi>   # Phần B
py lab.py fairness                                  # Phần C
py scripts/p95.py results/exp-<tên>/chaos.requests.jsonl   # tự kiểm lại percentile nếu cần
```

Với mỗi lần chạy, đọc trong `chaos.json` ba trường `success_rate`, `ttft_ms.p95`, `amplification`, cộng thêm `status_codes`, `fallback_share`, `mean_attempts` để *giải thích* vì sao các số thay đổi.

Ngưỡng tự kiểm (theo [CHECKPOINTS.md](../CHECKPOINTS.md)):
- B: `errors` và `outage` có `success_rate` ≥ 0,97; `amplification` ≤ 1,6.
- C: `shop.good_rate` ≥ 0,9 khi `noisy` spam 30 req/s.

Cuối cùng chạy `make all` (hoặc `py lab.py all`) với bản `policy.py` cuối, để `results/` khớp SHA mà `labkit` kiểm tra.
