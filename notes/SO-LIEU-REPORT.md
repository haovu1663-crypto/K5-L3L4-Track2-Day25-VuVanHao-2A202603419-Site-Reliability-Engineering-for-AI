# Số liệu để viết REPORT.md

Bảng tra số liệu cho từng ô của `submission/REPORT.md`. Mỗi số kèm tệp nguồn trong `results/`.
Tệp này **không** chứa câu trả lời: phần lập luận, giải thích và lựa chọn bạn tự viết.

Số "chính thức" lấy từ lần chạy `py lab.py all` cuối cùng (commit `383910f`, harness gốc).
Các thư mục `results/exp-tune*` được đo khi `lab.py` đang bị sửa ngoài ý muốn: chỉ dùng chúng để nói về *xu hướng* giữa các lần thử.

---

## Đầu báo cáo: Máy đo

| Mục | Giá trị | Nguồn |
|---|---|---|
| CPU | 13th Gen Intel Core i7-13700H | `Get-CimInstance Win32_Processor` |
| Số lõi | 14 lõi vật lý / 20 luồng | như trên |
| OS | Windows 11 Home | |
| Python chạy lab | 3.12.10 | `meta.python` trong mọi `results/*.json` |
| Python của `py --version` | 3.13.15 | máy có hai bản Python; nên ghi bản 3.12.10 vì đó là bản thực sự chạy lab |

---

## Phần A

**A1. SLI**

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| SLO đã ký | TTFT p95 ≤ 800 ms, availability 99% / 30 ngày | `submission/slo.json` |
| TTFT p50 / p95 / p99 | 125 / 172 / 235 ms | `results/baseline.json` → `ttft_ms` |
| TPOT p50 / p95 | 8,55 / 8,58 ms/token | `results/baseline.json` → `tpot_ms` |
| Token vào / ra mỗi request | 72 / 32 | `results/baseline.requests.jsonl` |
| `total_ms` ≈ TTFT + (n_out − 1) × TPOT | ví dụ 172 + 31 × 8,58 ≈ 438 | dòng đầu `baseline.requests.jsonl` |

Câu hỏi cần tự trả lời: vì sao tách TTFT và TPOT? Mỗi đại lượng do thành phần nào gây ra?

**A2. p95 tự tính**

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| Cách lab tính | nearest-rank: `sorted(xs)[int(q*n)]`, chỉ tính request `status == 200` | `vlab/gateway.py:41-45`, `lab.py:130-131` |
| Lệnh tự kiểm | `py scripts/p95.py results/baseline.requests.jsonl` | |
| Số request thành công | 136 / 137 (1 request bị 429 `tenant_rate_limit`) | `results/baseline.json` → `status_codes` |

Chạy lại script với `results/baseline.requests.jsonl` hiện tại, rồi ghi số tự tính, số trong `baseline.json`, và số nội suy để so sánh.
Lần đo đầu (policy khởi đầu, commit `9af2b35`): tự tính 187,0 ms = `baseline.json` 187,0 ms; nội suy 187,1 ms; p95 là request chậm thứ 7 trên 137.

**A3. Error budget**

| Phép tính | Kết quả |
|---|---|
| 30 × 24 × 60 | 43 200 phút |
| 1% × 43 200 | 432 phút (≈ 7,2 giờ), tức 14,4 phút/ngày |
| 300 req/phút × 43 200 | 12 960 000 request |
| 1% × 12 960 000 | 129 600 request lỗi được phép |

---

## Phần B

**B1. Bảng trước/sau.** Mỗi ô theo định dạng success / p95 TTFT (ms) / amp.

| Thay đổi | Nguồn | errors | outage | ratelimit |
|---|---|---|---|---|
| starter | `results/before/chaos.json` | 0,768 / 172 / 1,0 | 0,0 / — / 1,0 | 0,852 / 188 / 1,0 |
| + `fallback_model` | `results/exp-fallback/chaos.json` | 0,913 / 172 / 1,188 | 1,0 / 79 / 2,0 | 0,852 / 187 / 1,148 |
| + retry, backoff, breaker | `results/exp-policy-v1/chaos.json` | 1,0 / 250 / 1,29 | 1,0 / 266 / 1,304 | 0,926 / 2172 / 1,469 |
| bản cuối (sau khi chỉnh C) | `results/chaos.json` | 1,0 / 281 / 1,29 | 1,0 / 250 / 1,304 | 0,926 / 2125 / 1,457 |

Bổ sung cho `ratelimit` ở bản cuối:
- `good_rate` là 0,815, *thấp hơn* bản starter (0,852).
- Status: 200 (75) · 429 `provider_429` (2) · 429 `breaker_open` (4). Nguồn: `results/exp-tune4-1/chaos-ratelimit.requests.jsonl`, cùng xu hướng với bản cuối.

**B2. Status được retry**

| Dữ kiện | Nguồn |
|---|---|
| Danh sách trong code: 408, 429, 500, 502, 503, 504 | `submission/policy.py` → `is_retryable` |
| Gateway trả 504 khi timeout hoặc lỗi mạng, 502 khi stream rỗng | `vlab/gateway.py:104-109` |
| Provider và gateway không bao giờ trả 408 trong lab | `vlab/provider.py` |

**B3. `retry-after` và TTFT**

| Dữ kiện | Giá trị | Nguồn |
|---|---|---|
| `retry-after` tối thiểu | 1 giây: `max(1, round(wait))` | `vlab/provider.py:162` |
| `BACKOFF_CAP_S` | 1,0 s | `submission/policy.py` |
| TTFT đo từ lúc request vào gateway, gồm cả thời gian `sleep` | | `vlab/gateway.py:114, 159` |
| ITPM ở `ratelimit` | 15 000 token/phút ≈ 3,5 req/s mỗi key, trong khi `shop` gửi 8 req/s | `lab.py:194` |
| 429 làm breaker đếm lỗi | `record(status == 200)` | `vlab/gateway.py:155` |

---

## Phần C

**C1. Các lần thử tham số.** Đây là xu hướng, đo khi `lab.py` bị sửa; xem ghi chú đầu tệp.

| Lần thử | rate / burst / max_inflight / SHED_P95 | baseline 429 | `shop.good_rate` các lần chạy | Thư mục |
|---|---|---|---|---|
| ban đầu | 50 / 100 / 200 / 2000 | 0 | 0,11 | `results/exp-policy-v1/` (chaos), commit `9378637` |
| 1 | 9 / 8 / 16 / 500 | 6/137 | 1,0 · 0,97 · 0,83 | `results/exp-c-v1/`, commit `eb038fc` |
| 2 | 10 / 12 / 14 / 500 | 0 | 0,86 · 0,92 · 0,92 | `results/exp-tune-{1..3}/` |
| 3 | 10 / 12 / 14 / 800 | 0 | 0,97 · 0,94 · 0,75 · 0,92 · 0,81 | `results/exp-tune2-{1..5}/` |
| 4 | 10 / 12 / 18 / 800 | 0 | 0,89 · 0,86 · 0,92 · 0,92 · 0,92 | `results/exp-tune3-{1..5}/` |
| **5 (cuối)** | **10 / 10 / 18 / 800** | **1/137** | 0,94 · 0,92 · 0,97 · 0,94 · 0,97; chính thức **1,0** | `results/exp-tune4-*/`, `results/fairness.json` |

Dữ kiện để lập luận:

| Dữ kiện | Giá trị |
|---|---|
| Capacity `main-large` | 6 slot ÷ W 0,396 s ≈ 15 req/s |
| ITPM mỗi key | 60 000 ÷ 72 ≈ 13,9 req/s |
| Request dồn nhiều nhất của `shop` 8 req/s, p95 (w = 0,5 / 1 / 2 s) | 13 / 19 / 29 (mô phỏng 2000 lần) |
| Bất đẳng thức | burst + rate × w ≥ số request dồn nhiều nhất trong w |
| Thời điểm shed ở lần thử 4 | toàn bộ trong khoảng 2,5 s đầu (request #30–#83 trên 341) |

**C2. 503 sớm so với xếp hàng**

| | Nguồn | `shop` good / p95 | `noisy` good / p95 | `noisy` status |
|---|---|---|---|---|
| starter | `results/before/fairness.json` | 0,111 / 9906 ms | 0,059 / 9875 ms | 200: 276 · 429 provider: 28 · 504: 1 |
| bản cuối | `results/fairness.json` | **1,0** / 641 ms | 0,357 / 703 ms | 200: 109 · 429 `tenant_rate_limit`: 196 |

Tỉ lệ bị shed theo tenant ở lần thử 3, lần chạy 5: `shop` 7/36 ≈ 19%, `noisy` 14/305 ≈ 5%. Nguồn: `results/exp-tune2-5/`.

**C3. Nhiều replica.** Tham khảo `demos/api-gateway/production/rate_limiter.py` (Redis) và `demos/scaling-reliability/`.

---

## Phần D

**D1. Đầu gối và goodput**

| offered | starter: goodput / p95 / good | bản cuối: goodput / p95 / good |
|---|---|---|
| 4 | 3,5 / 157 / 1,0 | 3,5 / 157 / 1,0 |
| 8 | 6,33 / 203 / 1,0 | 6,33 / 172 / 1,0 |
| 12 | 11,83 / 422 / 1,0 | 11,83 / 375 / 1,0 |
| 16 | 16,0 / 828 / 0,914 | 17,33 / 750 / 0,991 |
| 20 | 7,17 / 1703 / 0,371 | 14,33 / 844 / 0,741 |
| 24 | 6,83 / 3172 / 0,283 | 16,0 / 828 / 0,662 |
| 28 | **3,0** / 5328 / 0,102 | **16,5** / 813 / 0,559 |

Nguồn: `results/before/ramp.csv`, `results/ramp.csv`.

| | starter | bản cuối |
|---|---|---|
| `first_step_below_slo_rps` | 16 | 20 (các lần chạy trước là 16) |
| `max_goodput_rps` | 16,0 | 17,33 |
| goodput ở 28 so với max | 3,0 / 16,0 ≈ 19% | 16,5 / 17,33 ≈ 95% |

Nguồn: `results/before/ramp_meta.json`, `results/ramp_meta.json`.

**D2. Little's law**

| Dữ kiện | Giá trị |
|---|---|
| W khi không xếp hàng | `total_ms` trung bình ≈ 396 ms (`results/baseline.requests.jsonl`) |
| W tại mỗi bước | ≈ TTFT p50 + 31 × 8,58 ms (`results/ramp.csv`) |
| L tối đa không phải xếp hàng | 6 slot `main-large` (`vlab/provider.py:32`) |

**D3. 60 req/s.** Dùng `max_goodput_rps` của một replica và các giả định từ C3 (ITPM theo key, token bucket theo process).

---

## Phần E

**E1. Luật và % budget**

| Luật | severity | dài / ngắn (phút) | burn |
|---|---|---|---|
| fast-burn | page | 60 / 5 | 14,4 |
| slow-burn | page | 360 / 30 | 6 |
| chronic | ticket | 4320 / 360 | 1 |

Nguồn: `submission/alerts.json`. Công thức % budget: burn × cửa sổ dài ÷ (30 × 24 × 60 phút).

| Sự cố | tỉ lệ lỗi | thời lượng | budget đã tiêu | page sau | ticket sau |
|---|---|---|---|---|---|
| fast_burn | 25% | 60 phút | 4,66% | 34 phút | — |
| slow_burn | 8% | 360 phút | 2,40% | 273 phút | — |
| blip | 30% | 3 phút | 0,29% | không | không |
| chronic | 2% | 4320 phút | 19,13% | không | 2200 phút |

`noise_pages` = 0. Nguồn: `results/alerts.json`. Mô tả sự cố: `lab.py:267-276`.

**E2. Runbook** cho luật `fast-burn`. Các tín hiệu có sẵn để dẫn: trường `reason` trong `*.requests.jsonl` (`provider_503`, `breaker_open`, `tenant_rate_limit`, `shed`, `provider_429`), `fallback_share`, `amplification`, các thuộc tính span `gen_ai.*`, `app.tenant`, `app.attempts`.

**E3. Postmortem** sự cố `fast_burn`:
- bắt đầu ở phút 7800 (ngày 6, 10:00), kéo dài 60 phút, tỉ lệ lỗi 25%;
- tiêu 4,66% budget;
- page sau 34 phút.

Nguồn: `results/alerts.json`.

---

## Ghi chú dùng AI: những việc đã nhờ trợ lý trong phiên này

- Đọc tài liệu và liệt kê việc cần làm.
- Chạy lệnh `lab.py` và `labkit`, commit.
- Viết `scripts/p95.py`.
- Tính error budget.
- Giải thích code gateway và các khái niệm.
- Review `CircuitBreaker` và test đồng thời.
- Bật `fallback_model` để thử nghiệm.
- Cung cấp dữ liệu và mô phỏng Poisson để chọn tham số.
- Ghi các con số do bạn chọn vào `CONFIG`.
- Sửa line ending CRLF và khôi phục `lab.py`.
- Tạo tệp số liệu này.

Bạn tự bổ sung những phần đã tự làm, và nguồn của code `policy.py`.
