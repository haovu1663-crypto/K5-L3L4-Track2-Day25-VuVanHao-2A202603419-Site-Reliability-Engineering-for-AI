# Hướng dẫn tự viết REPORT.md

Mỗi ô trong `submission/REPORT.md` có ba phần ở đây:
- **Dữ liệu**: số cần dẫn và nơi lấy. Số đầy đủ nằm trong [SO-LIEU-REPORT.md](SO-LIEU-REPORT.md).
- **Câu hỏi**: trả lời lần lượt các câu này, rồi nối các câu trả lời lại thành đoạn văn.
- **Kiểm tra**: tự đối chiếu trước khi chuyển sang ô kế.

Tài liệu không có câu trả lời mẫu. Nếu một câu hỏi khiến bạn bí, hãy mở đúng tệp được chỉ và nhìn vào số liệu.

**Công thức chung cho mỗi ô:** *khẳng định → số liệu (kèm đường dẫn) → giải thích cơ chế → đánh đổi hoặc giới hạn.*
Giảng viên chấm lập luận dựa trên số đo, không chấm việc thuộc định nghĩa.

---

## Đầu báo cáo

Điền họ tên, MSSV, và máy đo. Thông tin máy có sẵn trong SO-LIEU-REPORT, mục "Máy đo".

Câu hỏi: lab chạy bằng Python nào? Bản đó khác bản `py --version` in ra. Bạn ghi bản nào, và vì sao?

---

## Phần A: SLI, SLO và baseline

### A1. SLI đã chọn và lý do tách TTFT/TPOT

**Dữ liệu:** `submission/slo.json`; `results/baseline.json` (`ttft_ms`, `tpot_ms`, `success_rate`, `good_rate`); một dòng trong `results/baseline.requests.jsonl`.

**Câu hỏi:**
1. SLI là *đại lượng đo được*. Với dịch vụ này bạn chọn mấy SLI? Viết định nghĩa của mỗi SLI theo dạng "tỉ lệ request … trên tổng request …" hoặc "percentile … của …".
2. TTFT đo từ lúc nào đến lúc nào? Gợi ý: xem `t0` trong `vlab/gateway.py:114` và `rec["ttft_ms"]` ở dòng 159. TPOT đo gì?
3. Người dùng chatbot *cảm nhận* TTFT thế nào, và TPOT thế nào?
4. Những yếu tố nào làm TTFT tăng: hàng đợi slot, retry, backoff, prefill? Yếu tố nào làm TPOT tăng? Hai nhóm này có chung nguyên nhân không?
5. Nếu chỉ đo `total_ms`, thì một câu trả lời 500 token với 20 token có so sánh công bằng được không? Khi `total_ms` tăng, bạn có biết vì hàng đợi hay vì câu trả lời dài không?
6. Trong baseline, TPOT p50 và p95 gần như bằng nhau (8,55 so với 8,58), còn TTFT p50 và p95 chênh nhau rõ. Điều đó nói gì về nguồn gốc biến động?
7. SLO khác SLA ở điểm nào? Bạn giữ nguyên `slo.json` hay sửa, và vì sao?

**Kiểm tra:** có ít nhất 2 con số từ `baseline.json`; có câu trả lời cho "tại sao tách", không chỉ "là gì".

### A2. p95 TTFT tự tính so với `results/baseline.json`

**Dữ liệu:** `py scripts/p95.py results/baseline.requests.jsonl`; `results/baseline.json` → `ttft_ms.p95`; `vlab/gateway.py:41-45`; `lab.py:130-131`.

**Câu hỏi:**
1. Bạn tự tính bằng cách nào (lệnh, công thức)? Ra bao nhiêu? Có khớp `baseline.json` không?
2. Lab dùng nearest-rank hay nội suy? Cách nội suy cho ra số nào? Chênh lệch lớn hay nhỏ, và vì sao lại nhỏ trong baseline?
3. Lab chỉ tính TTFT trên request `status == 200`. Baseline cuối có 1 request bị 429. Request đó có ảnh hưởng tới p95 không? Khi có nhiều request lỗi, p95 TTFT có thể "đẹp giả" thế nào? Trường nào trong `baseline.json` bù cho điểm mù này?
4. Với n ≈ 137, p95 thực chất là request chậm thứ mấy? Còn p99? Hai con số đó đáng tin đến mức nào?
5. (Mở rộng) Lab đo bằng tải open-loop. Nếu đo closed-loop, tức client chờ xong mới gửi tiếp, thì p95 có bị "coordinated omission" làm đẹp đi không?

**Kiểm tra:** có số tự tính, có số trong tệp, có nhận xét về phương pháp tính.

### A3. Error budget 30 ngày

**Dữ liệu:** `submission/slo.json`; SO-LIEU-REPORT mục A3.

**Câu hỏi:**
1. Viết phép tính ra phút và ra số request ở 300 req/phút.
2. Quy về mỗi ngày được bao nhiêu phút? Con số này sẽ xuất hiện lại ở Phần E dưới dạng gì?
3. SLI availability của lab đếm theo *request* hay theo *phút*? Xem `success_rate` trong `lab.py:139`. Với lưu lượng ngày khoảng 300 req/phút và đêm khoảng 80 req/phút (`lab.py:297`), một sự cố 10 phút lúc 14h và lúc 3h sáng tiêu budget khác nhau thế nào?
4. Baseline chỉ chạy 15 s. Nó chứng minh được gì, và không chứng minh được gì về SLO 30 ngày?

**Kiểm tra:** có cả hai đơn vị (phút và request); có ít nhất một câu về ý nghĩa của con số.

---

## Phần B: Resilience dưới chaos

### B1. Bảng trước/sau theo từng hook

**Dữ liệu:** SO-LIEU-REPORT mục B1, gồm 4 dòng: starter, + fallback, + retry/backoff/breaker, bản cuối.

**Câu hỏi:**
1. Template chỉ có 2 dòng. Bạn có thể thêm dòng. Nên giữ bao nhiêu dòng để mỗi dòng ứng với *một* thay đổi?
2. Nhìn cột `outage`: amp từ 1,0 lên 2,0 rồi xuống 1,3. Mỗi bước do hook nào gây ra?
3. Nhìn cột `errors`: success 0,768 → 0,913 → 1,0. Bước nào nhờ fallback, bước nào nhờ retry? Amp tăng bao nhiêu để đổi lấy phần success đó?
4. Nhìn cột `ratelimit`: success tăng nhưng p95 từ 188 ms lên khoảng 2100 ms. Thêm cột `good_rate` có làm bảng trung thực hơn không?
5. p95 ở `outage` bản fallback-only là 79 ms, *nhanh hơn* baseline. Vì sao? Cái giá là gì?

**Kiểm tra:** mọi ô đều có số; ghi đường dẫn tệp cho mỗi dòng; ngưỡng mục tiêu (≥ 0,97, amp ≤ 1,6) được nhắc tới.

### B2. Status được retry và lý do

**Dữ liệu:** `is_retryable` trong `submission/policy.py`; `vlab/gateway.py:104-109, 165-168`; `status_codes` trong `results/before/chaos.json`.

**Câu hỏi:**
1. Liệt kê status bạn retry và status bạn không retry. Phân nhóm theo "thử lại có thể khác kết quả không".
2. 4xx (400, 401, 404) thì sao? Retry chúng gây hại gì cho `amplification`?
3. 429 và 503 cùng là "tạm thời", nhưng khác nhau ở thông tin provider gửi kèm. Khác ở đâu, và ảnh hưởng thế nào tới cách retry?
4. 504 do timeout: với `request_timeout_s` của bạn, một lần timeout cộng một lần retry tốn ít nhất bao nhiêu TTFT? Còn đáng retry không?
5. Retry chỉ an toàn với thao tác idempotent. Gọi chat completion có idempotent không? Nếu đây là thao tác "tạo đơn hoàn tiền" thì sao?
6. 408 có xuất hiện trong lab không? Giữ trong danh sách có sao không? Hãy nói thật nếu nó chưa từng được đo.
7. Bạn chọn `max_attempts` bao nhiêu? Với tỉ lệ lỗi 20%, xác suất mọi lần thử đều hỏng là bao nhiêu? Amp tối đa lý thuyết là bao nhiêu?

### B3. Đánh đổi `retry-after` với TTFT ở `ratelimit`

**Dữ liệu:** `vlab/provider.py:162`; `backoff_delay` và `BACKOFF_CAP_S` trong `policy.py`; `results/chaos.json` → `ratelimit` (success, good, p95, amp); `results/before/chaos.json` → `ratelimit`; `reason` trong `results/chaos-ratelimit.requests.jsonl`.

**Câu hỏi:**
1. `retry-after` nhỏ nhất provider gửi là bao nhiêu? So với khoảng dư TTFT (800 − TTFT bình thường) thì sao?
2. Một request được retry sau 429 có bao giờ đạt SLO TTFT không? Từ đó giải thích vì sao `success_rate` tăng mà `good_rate` lại *giảm* so với starter.
3. Ba lựa chọn: (a) chờ đủ `retry-after`, (b) chờ ít hơn, (c) không retry 429. Mỗi lựa chọn ảnh hưởng thế nào tới success, good, amp, và tới chính provider, khi gọi sớm hơn `retry-after` gần như chắc chắn lại nhận 429?
4. Rate limit tính *theo key*, nên fallback có giúp gì không? Trong `reason` có `breaker_open`. Vì sao 429 làm breaker của `main-large` mở, và có nên như vậy không?
5. Bạn chọn đánh đổi nào cho bản cuối? Nếu giữ nguyên thì lý do là gì, và khách hàng thấy gì: chậm nhưng có câu trả lời, hay lỗi nhanh?
6. Ở production, phía gateway có thể làm gì khác để không chạm ITPM, ví dụ giới hạn token theo key trước khi gửi?

---

## Phần C: Công bằng giữa tenant và load shedding

### C1. Cách chọn `tenant_rate_per_s`, `tenant_burst`

**Dữ liệu:** SO-LIEU-REPORT mục C1, gồm bảng 5 lần thử và bảng mô phỏng Poisson; `lab.py:173, 222, 236-245`.

**Câu hỏi:**
1. Viết ra các ràng buộc: (a) không chặn `shop` ở baseline/chaos; (b) tổng tải nhận vào ở fairness ≤ capacity; (c) ramp. Mỗi ràng buộc là bất đẳng thức nào?
2. Vì sao dùng *trung bình* 8 req/s là không đủ? Dẫn bảng "request dồn nhiều nhất trong w giây" và bất đẳng thức burst + rate × w.
3. Lần thử 1 (9 / 8) bị 6/137 lần 429 ở baseline. Bất đẳng thức giải thích điều đó thế nào?
4. Burst lớn giúp gì cho baseline và gây hại gì cho fairness? Dẫn dữ kiện "shed dồn vào 2,5 giây đầu".
5. Bản cuối vẫn chặn 1/137 request ở baseline. Đây là lỗi hay lựa chọn có chủ đích? Bạn bảo vệ nó thế nào (SLO 99% vẫn đạt)?
6. `max_inflight` và `SHED_P95_TTFT_MS` được chọn ra sao? Dẫn các lần thử 2 → 3 → 4 và độ dao động giữa các lần chạy.
7. Vì sao bạn chạy mỗi cấu hình nhiều lần? Một lần chạy "đạt" có đủ để kết luận không?

### C2. 503 sớm so với xếp hàng

**Dữ liệu:** `results/before/fairness.json`, `results/fairness.json`; tỉ lệ bị shed theo tenant ở `results/exp-tune2-5/`.

**Câu hỏi:**
1. Ở starter, `shop` có `success_rate` 1,0 mà `good_rate` 0,11. Nghĩa là gì với người dùng?
2. Ở bản cuối, `noisy` bị từ chối 196 request, vậy mà `noisy.good_rate` *tăng* từ 0,059 lên khoảng 0,36. Giải thích vì sao từ chối nhiều hơn lại phục vụ tốt hơn.
3. Một request xếp hàng 10 giây rồi "thành công" tốn gì của hệ thống: slot, token, chi phí? Nó có còn giá trị với người dùng không?
4. 429 từ token bucket khác 503 từ `should_shed` thế nào? Lớp nào cô lập tenant, lớp nào là lưới an toàn chung?
5. Shed theo `inflight` toàn cục phạt tenant nhỏ nặng hơn (19% so với 5%). Có cách nào làm shed công bằng hơn?
6. 429 của `noisy` ở starter đến từ đâu? Gợi ý: `reason` = `provider_429` và ITPM theo key.

### C3. Token bucket khi có nhiều replica

**Dữ liệu:** `TokenBucket` trong `policy.py`; `vlab/gateway.py:64-69`; `demos/api-gateway/production/rate_limiter.py`.

**Câu hỏi:**
1. Xô nằm trong bộ nhớ của *một* process. Với N replica sau load balancer, một tenant thực sự được bao nhiêu req/s?
2. Có những cách nào để có giới hạn toàn cục: chia rate cho N, xô dùng chung trong Redis, sticky routing theo tenant? Mỗi cách đánh đổi gì về độ chính xác, độ trễ, và điểm lỗi đơn?
3. Nếu Redis chết thì gateway nên fail-open (cho qua hết) hay fail-closed (chặn hết)? Với tenant trả tiền thì sao?
4. Production thường giới hạn theo *token* chứ không chỉ theo request. Vì sao, khi provider tính ITPM theo input token?
5. Khi trả 429 cho tenant, gateway có nên gửi `retry-after` không? Liên hệ với B3 ở chiều ngược lại.

---

## Phần D: Capacity, đầu gối, Little's law

### D1. Đầu gối trước và sau, goodput theo offered

**Dữ liệu:** `results/before/ramp.csv`, `results/ramp.csv`, hai tệp `ramp_meta.json`.

**Câu hỏi:**
1. Đầu gối được lab định nghĩa thế nào? Xem `lab.py:260`. Trước là bao nhiêu, sau là bao nhiêu?
2. Sau đầu gối, goodput của starter làm gì (16 → 7 → 3)? Của bản bạn làm gì? Vì sao một bên *sụp*, một bên *phẳng*?
3. Ở starter, `success_rate` = 1,0 ở mọi bước, kể cả 28 req/s. Vậy tại sao goodput lại sụp?
4. Đầu gối của bạn từng là 16 ở các lần chạy trước và 20 ở lần cuối. Điều đó nói gì về việc báo cáo một con số đầu gối duy nhất?
5. Nếu được vẽ biểu đồ goodput theo offered cho hai đường, bạn mong thấy hình gì?

### D2. Kiểm Little's law

**Dữ liệu:** W trong `results/baseline.requests.jsonl`; `results/ramp.csv`; số slot ở `vlab/provider.py:32`; `max_inflight`.

**Câu hỏi:**
1. Viết L = λ × W. Với λ = goodput ở một bước và W ≈ TTFT + 31 × TPOT, L ra bao nhiêu? So với 6 slot thì sao?
2. Ngược lại: 6 slot, W ≈ 0,396 s thì λ tối đa là bao nhiêu? Có khớp với đầu gối đo được và "capacity ~15" lab in ra không?
3. Khi L vượt số slot, phần vượt đi đâu? Mỗi request dư làm TTFT tăng khoảng bao nhiêu?
4. `max_inflight` của bạn tương ứng với bao nhiêu ms xếp hàng tối đa? Có khớp với khoảng dư TTFT không?
5. Vì sao `max_goodput_rps` (17,33) lại nhỉnh hơn 15 một chút? Gợi ý: fallback và dao động.

### D3. Số replica cho 60 req/s

**Dữ liệu:** `max_goodput_rps`; ITPM theo key (≈ 13,9 req/s); C3.

**Câu hỏi:**
1. Một replica phục vụ bao nhiêu req/s *trong SLO*? Nên dùng `max_goodput_rps` hay một mức thấp hơn để có biên?
2. 60 chia cho con số đó là bao nhiêu replica? Làm tròn lên và cộng dự phòng N+1 hoặc N+2 không? Vì sao?
3. Có phải cứ thêm replica gateway là tăng capacity không? Nút thắt thật nằm ở gateway hay ở *provider*, tức slot của model và ITPM theo key?
4. Liệt kê các giả định: tải chia đều, không có chaos, cùng phân phối độ dài prompt, giới hạn tenant toàn cục… Giả định nào dễ sai nhất?

---

## Phần E: Cảnh báo, runbook, postmortem

### E1. Ngưỡng và % budget mỗi rule

**Dữ liệu:** `submission/alerts.json`; `results/alerts.json`; `lab.py:267-276`.

**Câu hỏi:**
1. Với mỗi luật, tính % budget mà luật "cho phép tiêu" trước khi bắn: burn × cửa sổ dài ÷ 43 200 phút.
2. Tính burn rate của từng sự cố (tỉ lệ lỗi ÷ 0,01). Luật nào được thiết kế để bắt sự cố nào?
3. `blip` có burn *cao hơn* `fast_burn`. Cơ chế nào giúp luật của bạn bỏ qua nó? Tính trung bình burn của `blip` trên cửa sổ dài của luật `fast-burn`.
4. Cửa sổ ngắn để làm gì? Nếu bỏ đi thì sau khi sự cố kết thúc, luật còn bắn bao lâu?
5. Độ trễ page: `fast_burn` 34 phút, `slow_burn` 273 phút trên 360 phút sự cố. Giải thích từ tỉ số ngưỡng ÷ burn. Page đến khi sự cố đã đi được ¾ chặng đường có còn hữu ích không? Đánh đổi với nhiễu là gì?
6. Vì sao `chronic` nên là ticket chứ không phải page, dù nó tiêu tới 19% budget?

### E2. Runbook cho cảnh báo page nhanh

**Dữ liệu:** các `reason` trong `*.requests.jsonl`; `fallback_share`, `amplification`, `mean_attempts` trong `results/*.json`; thuộc tính span `gen_ai.*`, `app.tenant`, `app.attempts`.

**Khung gợi ý** (tự viết nội dung): *Triệu chứng → Kiểm tra nhanh (5 phút đầu) → Chẩn đoán theo nhánh → Giảm thiểu → Leo thang → Xác nhận đã hồi phục*.

**Câu hỏi:**
1. Người trực nhận page lúc 3 giờ sáng. Việc *đầu tiên* họ nhìn là gì để biết sự cố còn đang diễn ra?
2. Làm sao phân biệt nhanh ba nguyên nhân: provider lỗi 5xx, bị rate limit, hay quá tải do một tenant? Dùng trường `reason`, `status`, `app.tenant`.
3. Với mỗi nguyên nhân, đòn bẩy giảm thiểu có sẵn trong hệ thống của bạn là gì: fallback, hạ rate của tenant, tăng shed?
4. Khi nào thì leo thang lên provider hoặc trưởng nhóm?
5. Tiêu chí nào để đóng sự cố? Gợi ý: burn của cửa sổ ngắn.

### E3. Postmortem sự cố `fast_burn` (≤ 1 trang)

**Dữ liệu:** `results/alerts.json` → `fast_burn`: phút 7800 (ngày 6, 10:00), kéo dài 60 phút, 25% lỗi, tiêu 4,66% budget, page sau 34 phút.

**Khung gợi ý:** *Tóm tắt · Tác động (số liệu) · Dòng thời gian · Nguyên nhân gốc · Điều gì đã tốt / chưa tốt · Hành động khắc phục (người phụ trách, hạn)*.

**Câu hỏi:**
1. Tác động tính bằng gì: số request lỗi ước tính (300 req/phút × 60 × 25%), % budget, số phút?
2. Dòng thời gian: sự cố bắt đầu lúc nào, page lúc nào, hành động nào diễn ra lúc nào? Phần hành động có thể giả định, nhưng phải ghi rõ là giả định.
3. 34 phút từ lúc bắt đầu đến lúc page: trong đó bao nhiêu % budget đã mất? Có hành động khắc phục nào cho độ trễ phát hiện không?
4. "Blameless" nghĩa là gì trong cách bạn viết câu? Viết về hệ thống và quy trình, không viết về người.
5. Hành động khắc phục phải *cụ thể và đo được*. Hãy liên hệ với hook trong `policy.py` hoặc luật trong `alerts.json`.
6. Sự cố này là dữ liệu mô phỏng, nguyên nhân gốc không có sẵn. Bạn sẽ ghi nhận điều đó thế nào cho trung thực?

---

## Ghi chú dùng AI

**Dữ liệu:** danh sách ở cuối SO-LIEU-REPORT.

**Câu hỏi:**
1. Phần nào AI làm, phần nào bạn tự làm, phần nào AI gợi ý rồi bạn quyết định?
2. Code `policy.py` (retry, breaker, token bucket, shed) đến từ đâu? Ghi đúng nguồn.
3. Bạn đã *kiểm chứng* đầu ra của AI thế nào: chạy lại lab, tự tính p95, test đồng thời breaker?

---

## Kiểm tra cuối trước khi nộp

- [ ] Không còn ô `_(điền)_` nào.
- [ ] Mọi con số có đường dẫn `results/...` và khớp với tệp. Chạy `py lab.py all` *trước* khi chốt số, vì chạy lại sẽ đổi số.
- [ ] Mỗi ô có ít nhất một câu "vì sao" và một đánh đổi hoặc giới hạn.
- [ ] E3 không dài quá một trang.
- [ ] `py -m labkit` in ra `Sẵn sàng nộp.`
