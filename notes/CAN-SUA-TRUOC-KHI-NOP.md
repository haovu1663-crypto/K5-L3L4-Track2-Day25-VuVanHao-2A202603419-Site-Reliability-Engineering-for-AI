# Những chỗ cần sửa trước khi nộp

Trạng thái khi soạn tệp này: `py -m labkit` báo **1 lỗi** (`REPORT.md còn 3 ô _(điền)_`). Code, kết quả, tệp frozen và alerts đều đạt.
Tệp này liệt kê từng chỗ cần sửa: vị trí, nội dung hiện tại, vấn đề, dữ liệu đúng, và câu hỏi gợi ý. Câu chữ trong REPORT bạn tự viết.

Thứ tự nên làm: **mục 1 → 6 (bắt buộc)**, rồi mục 7 (tuỳ chọn), rồi phần "Quy trình nộp" ở cuối.

---

## Mục 1 (bắt buộc): Ghi chú dùng AI, 3 ô `_(điền)_`

**Vị trí:** `submission/REPORT.md`, mục "Ghi chú dùng AI" (khoảng dòng 397).

**Hiện tại:**
```
Phần tôi tự làm: _(điền)_. Code `policy.py` (retry, breaker, token bucket, shed) đến từ: _(điền)_.
Cách tôi kiểm chứng đầu ra của AI: _(điền)_.
```

**Vấn đề:** đây là 3 ô duy nhất `labkit` còn đếm. Chỉ bạn biết câu trả lời.

**Dữ liệu để bạn đối chiếu:** các việc đã làm cùng trợ lý trong Claude Code (phiên làm lab), theo thứ tự thời gian.

| Việc | Ai quyết định / ai làm |
|---|---|
| Chạy `check_setup.py`, `lab.py baseline/chaos/fairness/ramp/burn/all`, `labkit`, commit | trợ lý chạy lệnh theo yêu cầu của bạn |
| `scripts/p95.py` | trợ lý viết |
| Bật `fallback_model` để đo thử | trợ lý sửa 1 dòng theo yêu cầu |
| Code `CircuitBreaker`, `TokenBucket`, `should_shed`, `backoff_delay`, `is_retryable` | **bạn đưa vào** `policy.py` (nguồn: bạn tự ghi) |
| Review breaker, test 20 thread cùng gọi `allow()` | trợ lý |
| Chọn `tenant_rate_per_s`, `tenant_burst`, `max_inflight`, `SHED_P95_TTFT_MS` | **bạn chọn số**, trợ lý cung cấp dữ liệu (mô phỏng Poisson, Little's law), ghi số vào `CONFIG` và đo 3–5 lần |
| Viết `alerts.json` (14,4 / 6 / 1) | **bạn** (nguồn: bạn tự ghi) |
| Sửa CRLF, khôi phục `lab.py` bị sửa | trợ lý |
| Các tệp `notes/*.md` (số liệu, câu hỏi, hướng dẫn) | trợ lý |
| Review từng phần REPORT, kiểm từng con số | trợ lý |
| Bản nháp REPORT | theo ghi chú của chính bạn: một phiên Claude khác viết từ các tệp hướng dẫn |

**Câu hỏi gợi ý cho từng ô:**
- *Phần tôi tự làm:* những quyết định nào là của bạn? Ví dụ: chọn số ở Phần C, chọn lựa chọn (a) ở B3, giữ SLO ở A1, chọn bộ luật ở E. Bạn đã tự đọc và tự chạy những gì?
- *Code `policy.py` đến từ:* bạn tự viết, lấy từ công cụ AI nào, hay sửa từ đâu? Ghi đúng sự thật.
- *Cách kiểm chứng:* chạy lại lab nhiều lần, tự tính p95 bằng `scripts/p95.py`, test đồng thời breaker, đối chiếu số trong REPORT với `results/`…

---

## Mục 2 (bắt buộc): Dòng 5, phiên bản Python sai

**Hiện tại:** `Lab chạy bằng Python: python3.13.5`

**Vấn đề:** sai ở cả hai chỗ. Giảng viên đối chiếu được ngay với `meta.python` trong mọi tệp `results/*.json`.

**Dữ liệu đúng:**

| Nguồn | Giá trị |
|---|---|
| `results/baseline.json` → `meta.python` (bản **thực sự chạy lab**) | **3.12.10** |
| `py --version` (bản mặc định của trình khởi chạy `py`) | 3.13.15 |
| Các bản Python có trên máy (`py -0p`) | 3.13 (mặc định), 3.12 |
| Lý do khác nhau | `lab.py` dòng 1 có shebang `#!/usr/bin/env python3`; trình khởi chạy `py` đọc dòng này và chọn bản 3.12. `check_setup.py` không có shebang nên chạy bằng 3.13 mặc định. |

**Viết gồm 3 ý:** bản nào chạy lab, bằng chứng (đường dẫn và tên trường), vì sao khác `py --version`. Có thể thêm một câu nối sang mục 4: phiên bản này quyết định độ phân giải đồng hồ đo.

---

## Mục 3 (bắt buộc): Dòng 3, thông tin máy đo chưa đủ

**Hiện tại:** `Máy đo (CPU, số lõi, OS, Python): 13th Gen Intel Core i7-13700H`

**Dữ liệu cần thêm:**

| Mục | Giá trị |
|---|---|
| Số lõi | 14 lõi vật lý / 20 luồng |
| OS | Windows 11 Home |
| Python | 3.12.10 (khớp mục 2) |

---

## Mục 4 (bắt buộc): Dòng 17, giải thích TPOT 8,55 ms chưa đúng

**Hiện tại (câu cuối dòng 17):**
> TPOT đo được 8,55 ms thay vì 8 ms vì `time.sleep(0,008)` ngủ không ít hơn 8 ms và còn cộng độ trễ lập lịch của hệ điều hành, thời gian ghi/flush một dòng SSE… khoảng +0,55 ms (≈ 7%) này lặp lại ở mọi token nên p50 và p95 gần như trùng nhau.

**Vấn đề:** phần lớn chênh lệch đến từ **độ phân giải của đồng hồ đo**, không phải từ chi phí mỗi token.

**Dữ liệu:**

1. Cả 136 request chỉ cho ra **3 giá trị TPOT** (`results/baseline.requests.jsonl`):

   | TPOT | Số request | (last − first) = TPOT × 31 |
   |---|---|---|
   | 8,06 ms | 32 | ≈ 250 ms |
   | 8,55 ms | 46 | ≈ 265 ms |
   | 8,58 ms | 58 | ≈ 266 ms |

2. Đồng hồ `time.monotonic()` mà gateway dùng để đo ([vlab/gateway.py:99, 114](../vlab/gateway.py#L99)):
   ```
   py -3.12 -c "import time; print(time.get_clock_info('monotonic'))"
   → implementation='GetTickCount64()', resolution=0.015625

   py -3.13 -c "import time; print(time.get_clock_info('monotonic'))"
   → implementation='QueryPerformanceCounter()', resolution=1e-07
   ```
   Python 3.12 trên Windows chỉ đo được theo bước **15,625 ms**: 250 ms = 16 bước, 265 ms = 17 bước.

**Câu hỏi để tự viết lại:**
- Thời gian thật của 31 token nằm trong khoảng nào? Gợi ý: giữa 16 và 17 bước, tức khoảng 250–266 ms. Suy ra chi phí thật mỗi token (so với 8 ms danh nghĩa) nằm trong khoảng nào?
- Kết luận "p50 ≈ p95 nên TPOT ổn định" còn đứng vững không, khi chỉ có 3 giá trị rời rạc? Phần nào là tính chất của hệ thống, phần nào là giới hạn của dụng cụ đo?
- (Tuỳ chọn) Nối sang A2: TTFT cũng chỉ có 15 giá trị khác nhau vì cùng nguyên nhân.

Nên giữ ý "mock đặt TPOT hằng số, TTFT phụ thuộc slot", vì ý đó vẫn đúng.

---

## Mục 5 (bắt buộc): Dòng 21, hai chi tiết sai trong A2

**Chi tiết a, dãy số chép thừa một số 172.**
Hiện tại: `(… 171, 172, 172, 172, 172, 172, 172, 219, 219, 234, 235, 281)` có **6** số 172.

Dữ liệu đúng (TTFT của request thành công, đã sắp xếp):

| Chỉ số | 125 | 126 | 127 | 128 | **129 (p95)** | 130 | 131 | 132 |
|---|---|---|---|---|---|---|---|---|
| TTFT (ms) | 171 | 172 | 172 | 172 | **172** | 172 | 219 | 219 |

Vậy có **5** số 172 (chỉ số 126–130).

**Chi tiết b, "một request đổi vị trí… p95 nhảy lên 219".**
p95 ở chỉ số 129, còn giá trị 219 bắt đầu ở chỉ số 131. Câu hỏi: cần thêm bao nhiêu request chậm (≥ 219 ms) thì phần tử ở chỉ số 129 mới thành 219? Sửa con số trong câu.

**Chi tiết c (nên sửa):** cụm "độ phân giải mặc định của bộ định thời Windows (≈ 15,6 ms, tức 64 Hz)" nên nói chính xác hơn: *đồng hồ `time.monotonic()` của Python 3.12 trên Windows (`GetTickCount64`, 15,625 ms)*, và dẫn lệnh `get_clock_info` ở mục 4 làm bằng chứng.

---

## Mục 6 (bắt buộc): Dòng 154, ô `_(điền từ …)_` ở C1

**Hiện tại:** `p95 TTFT của shop: _(điền từ results/exp-tune2-*/ và results/exp-tune3-*/)_.`

**Vấn đề:** `labkit` không đếm dạng này, nhưng giảng viên đọc thấy ngay.

**Dữ liệu** (`results/exp-tune2-{1..5}/fairness.json` và `results/exp-tune3-{1..5}/fairness.json` → `shop.ttft_ms.p95`):

| Lần chạy | 1 | 2 | 3 | 4 | 5 | Khoảng |
|---|---|---|---|---|---|---|
| Lần thử 3 (`max_inflight` 14) | 656 | 391 | 1094 | 703 | 641 | 391 – 1094 ms |
| Lần thử 4 (`max_inflight` 18) | 766 | 812 | 782 | 781 | 797 | 766 – 812 ms |

**Câu hỏi:**
- Nâng trần lên 18 thì p95 của `shop` dịch về phía nào? Dao động rộng hay hẹp lại?
- Điều đó khớp thế nào với phép tính "(18 − 6) × 66 ≈ 792 ms" ở câu ngay sau? Vì sao p95 dồn sát 800?

Hai lần thử này đo khi `lab.py` bị sửa. Câu mở đầu Phần C đã ghi chú điều đó nên không cần nhắc lại.

---

## Mục 7: E3 hành động 1 có hạn "trước khi nộp"

**Vị trí:** dòng 387 (E3, hành động khắc phục 1); liên quan dòng 327 và 339 ("chưa chạy lại", "chờ kiểm chứng").

**Hiện tại:** *"Thêm luật page 60/5 ngưỡng 6 … (phụ trách: Hảo, hạn: trước khi nộp)"*

**Vấn đề:** bạn tự đặt hạn là trước khi nộp, nên phải làm hoặc đổi hạn.

**Dữ liệu:** trợ lý đã đo thử luật này trong scratchpad, **không** động vào `results/` hay `submission/alerts.json`. Thêm luật `{"name": "medium-burn", "severity": "page", "long_window_min": 60, "short_window_min": 5, "burn_rate": 6}` vào 3 luật hiện có:

| | Hiện tại (3 luật) | Thêm luật 60/5 ngưỡng 6 | Tiêu chí bạn tự đặt |
|---|---|---|---|
| `fast_burn` page sau | 34 phút | **14 phút** (bạn ước tính 14) | ≤ 20 ✓ |
| `slow_burn` page sau | 273 phút | **40 phút** (bạn ước tính 45) | ≤ 60 ✓ |
| `chronic` | ticket sau 2200, không page | không đổi | ✓ |
| `blip` | không bắn | không bắn | ✓ |
| `noise_pages` | 0 | 0 (cả 4 luật đều 0) | = 0 ✓ |

**Chọn một trong hai cách:**

**Cách A: làm luôn.**
1. Thêm luật trên vào `submission/alerts.json`, giữ đúng định dạng JSON.
2. Chạy `py lab.py all`, khoảng 2 phút. Chạy lại toàn bộ thì *mọi* số trong `results/` có thể đổi nhẹ.
3. Kiểm `results/alerts.json` → `summary` vẫn đạt cả 6 mục.
4. **Rà lại toàn bộ REPORT** để số khớp với `results/` mới. Ramp và fairness dao động giữa các lần chạy (ví dụ đầu gối 16 hay 20, `shop.good_rate`).
5. Cập nhật E1 (bảng luật, % budget: 6 × 60 ÷ 43 200 = ?), dòng 327 và 339 (bỏ "chưa chạy lại" và "chờ kiểm chứng", thay bằng số đo), E3 (đánh dấu hành động 1 đã làm, kèm số đo).

**Cách B: không làm trước khi nộp** (ít rủi ro hơn vì không phải đổi số liệu).
1. Đổi hạn của hành động 1 thành mốc sau khi nộp.
2. Ở dòng 327, 339 và E3, thay "ước tính / chờ kiểm chứng" bằng kết quả đo thử: 14 phút, 40 phút, `noise_pages` = 0. Ghi rõ là đo trên bản sao, chưa đưa vào bản nộp.

**Câu hỏi để chọn:** bạn còn bao nhiêu thời gian? Có sẵn sàng rà lại mọi con số không? Theo Workbook, thêm một luật page có làm người trực bị đánh thức nhiều hơn trong thực tế không?

---

## Mục 8 (tuỳ chọn): Dòng 270, câu không nhất quán

**Hiện tại:** *"… 15,2 req/s … nằm giữa bước 12 và bước 16, **tức trong vùng đầu gối 16–20**."*

**Vấn đề:** 15,2 không nằm trong khoảng 16–20. Hãy viết lại cho đúng quan hệ: capacity lý thuyết nằm *ngay dưới* vùng đầu gối đo được. Vì sao đầu gối đo được lại cao hơn capacity lý thuyết một chút? Bạn đã trả lời ở dòng 271.

---

## Mục 9 (tuỳ chọn): Phần C, số tenant

Dòng 203 ("3 tenant × 10 = 30") và dòng 205 ("3 tenant và burst 10 là 30 request"): gateway có **4** tenant (`shop`, `bank`, `batch`, `noisy`, xem [vlab/gateway.py:31](../vlab/gateway.py#L31)). Tính lại tổng hạn mức và thời gian chờ của request cuối với 4 tenant. Có thể nói thêm rằng mỗi kịch bản chỉ dùng 1–3 tenant cùng lúc.

---

## Kiểm tra sau khi sửa

```powershell
$env:PYTHONUTF8 = "1"
Select-String -Path submission\REPORT.md -Pattern '_\(điền'   # phải không còn dòng nào
py -m labkit                                                   # phải in "Sẵn sàng nộp." (dòng "!" về git là cảnh báo)
```
Nếu đã sửa `alerts.json` hoặc `policy.py` thì chạy `py lab.py all` **trước** `labkit`.

---

## Quy trình nộp (theo [SUBMISSION.md](../SUBMISSION.md))

**Bước 1: quyết định các thay đổi chưa commit.**

| Thay đổi | Gợi ý |
|---|---|
| `README.md` đã sửa | Bạn sửa gì? Nếu không cần thì hoàn tác bằng `git checkout -- README.md` |
| `RUBRIC.md`, `RULES.md` bị xoá | Hai tệp có sẵn trong repo gốc. Nếu không cố ý xoá thì khôi phục bằng `git checkout -- RUBRIC.md RULES.md` |
| `notes/` (7 tệp hướng dẫn) | Giữ trong repo nộp (và nhắc trong Ghi chú dùng AI) hoặc không đưa vào commit |

**Bước 2: commit.**
```powershell
git add submission/REPORT.md      # cộng alerts.json và results/ nếu bạn chọn Cách A ở mục 7
git commit -m "docs: báo cáo lab 25"
py -m labkit                      # chạy lại sau commit
```

**Bước 3: tạo repo private và push.** Tên theo quy định: `K5-CS-Track2-DAY25-VuVanHao-2A202603419-SRE`.
- Cách 1, giao diện web: GitHub → New repository → tên trên → **Private** → không thêm README. Sau đó:
  ```powershell
  git remote add submit https://github.com/<tài-khoản>/K5-CS-Track2-DAY25-VuVanHao-2A202603419-SRE.git
  git push submit main
  ```
- Cách 2, dùng `gh` CLI: `gh repo create K5-CS-Track2-DAY25-VuVanHao-2A202603419-SRE --private --source . --remote submit --push`

Repo hiện có remote `origin` trỏ tới `github.com/haovu1663-crypto/K5-L3L4-Track2-Day25-VuVanHao-2A202603419-Site-Reliability-Engineering-for-AI`. Đây là repo của chính bạn, nhưng **tên khác** tên quy định (`K5-CS-Track2-DAY25-...-SRE`). Có hai cách:
- tạo repo mới đúng tên như trên (an toàn nhất);
- hoặc đổi tên repo `origin` trên GitHub thành tên quy định, kiểm tra nó đang **Private**, rồi `git push origin main`.

Hãy kiểm tra với lớp xem tên nào được chấp nhận.

**Bước 4: mời giảng viên.** Vào repo → Settings → Collaborators → thêm tài khoản giảng viên với quyền **Read**.

**Bước 5: lấy SHA và nộp LMS.**
```powershell
git rev-parse HEAD      # SHA 40 ký tự
```
Nộp lên LMS: URL repo, SHA, họ tên, MSSV. Hạn là 48 giờ sau buổi học (giờ ICT). Commit sau SHA đã nộp không được chấm.
