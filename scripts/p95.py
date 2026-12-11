"""Tự tính lại percentile TTFT từ một tệp *.requests.jsonl để đối chiếu với results/*.json.

Cách dùng:
    py scripts/p95.py results/baseline.requests.jsonl
    py scripts/p95.py results/chaos.requests.jsonl 0.99
"""
import json
import statistics
import sys


def nearest_rank(values, q):
    # Cùng công thức với vlab/gateway.py:pct: sắp xếp rồi lấy phần tử ở chỉ số int(q * n)
    s = sorted(values)
    i = min(len(s) - 1, int(q * len(s)))
    return s[i], i


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "results/baseline.requests.jsonl"
    q = float(sys.argv[2]) if len(sys.argv) > 2 else 0.95

    with open(path, encoding="utf-8") as f:
        recs = [json.loads(line) for line in f if line.strip()]

    # lab.py:summarize chỉ tính TTFT trên request thành công (status 200)
    ok = [r for r in recs if r.get("status") == 200]
    ttft = [r["ttft_ms"] for r in ok if r.get("ttft_ms") is not None]

    value, idx = nearest_rank(ttft, q)
    print(f"tệp             : {path}")
    print(f"tổng request    : {len(recs)}  (thành công: {len(ok)})")
    print(f"p{q * 100:g} nearest-rank: {value} ms  (chỉ số {idx} trong {len(ttft)} giá trị đã sắp xếp,")
    print(f"                   tức request chậm thứ {len(ttft) - idx} tính từ trên xuống)")

    # So sánh với cách nội suy của thư viện chuẩn
    cuts = statistics.quantiles(ttft, n=100, method="exclusive")
    k = round(q * 100)
    if 1 <= k <= 99:
        print(f"p{k} nội suy     : {cuts[k - 1]:.1f} ms  (statistics.quantiles, method='exclusive')")


if __name__ == "__main__":
    main()
