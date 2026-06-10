# 🔬 Corruption & Repair — Comparison Report

> Báo cáo này chứng minh rằng **data corruption làm giảm performance của RAG agent**, và **repair từ raw source phục hồi hoàn toàn performance**.

---

## 1. 🧪 Corruption Scenarios Applied

Sáu loại lỗi được giả lập trên clean dataset:

| # | Loại lỗi | Số lượng | Giả lập tình huống thực tế |
|---|----------|----------|-----------------------------|
| 1 | **Drop latest records** | 3 bài | Pipeline mất kết nối, không lấy được data mới |
| 2 | **Blank summary** | 4 bài | Lỗi parsing API, abstract bị mất |
| 3 | **Noise injection** | 3 bài | Lỗi encoding, ký tự lạ bị inject vào text |
| 4 | **Truncate title** | 4 bài | Database giới hạn độ dài, title bị cắt |
| 5 | **Stale dates** | 3 bài | Lỗi migration, ngày publish bị reset về 2018 |
| 6 | **Add duplicates** | 3 bài | Pipeline chạy 2 lần, insert trùng vào DB |

---

## 2. 📊 Metrics Comparison

### Visual Comparison (ASCII Bar Chart)

```
  Retrieval Hit Rate
    Baseline  ████████████████████  1.000
    Corrupted ██████████░░░░░░░░░░  0.500  📉 -0.500
    Repaired  ████████████████████  1.000  ➡️  (no change)

  Mean Token F1
    Baseline  ██████████░░░░░░░░░░  0.495
    Corrupted ██░░░░░░░░░░░░░░░░░░  0.119  📉 -0.376
    Repaired  ██████████░░░░░░░░░░  0.495  ➡️  (no change)

  Judge Accuracy
    Baseline  ███████░░░░░░░░░░░░░  0.333
    Corrupted ██████░░░░░░░░░░░░░░  0.292  📉 -0.042
    Repaired  ███████░░░░░░░░░░░░░  0.333  ➡️  (no change)

  Mean Judge Score
    Baseline  ███████████░░░░░░░░░  2.833
    Corrupted ██████████░░░░░░░░░░  2.458  📉 -0.375
    Repaired  ███████████░░░░░░░░░  2.833  ➡️  (no change)

```

### Detailed Numbers

| Metric | Baseline | Corrupted | Δ Corrupt | Repaired | Δ Repair |
|--------|----------|-----------|-----------|----------|----------|
| **Retrieval Hit Rate** | 1.000 | 0.500 | 📉 -0.500 | 1.000 | 📈 +0.000 |
| **Mean Token F1** | 0.495 | 0.119 | 📉 -0.376 | 0.495 | 📈 +0.000 |
| **Judge Accuracy** | 0.333 | 0.292 | 📉 -0.042 | 0.333 | 📈 +0.000 |
| **Mean Judge Score** | 2.833 | 2.458 | 📉 -0.375 | 2.833 | 📈 +0.000 |

---

## 3. 🔍 Data Quality Comparison

| | Baseline | Corrupted | Repaired |
|-|----------|-----------|----------|
| **Checks passed** | 6/6 ✅ | 5/6 ⚠️ | 6/6 ✅ |
| **Total rows** | 24 (clean) | 24 (w/ dups) | 24 (restored) |

## 4. 🌿 Freshness Comparison

| | Baseline | Corrupted | Repaired |
|-|----------|-----------|----------|
| **Stale rows** | 0/24 | 6/24 | 0/24 |
| **Overall status** | ✅ Fresh | ⚠️ 6 stale | ✅ Fresh |

---

## 5. 💡 Analysis & Conclusions

### 🔴 Impact của Data Corruption

- **Retrieval Hit Rate** giảm từ **100.0% → 50.0%** (giảm 50.0%) — agent không tìm được đúng tài liệu do:
  - Title bị cắt ngắn → semantic search tìm sai
  - Duplicate rows chiếm slot trong top-k kết quả
  - 3 bài mới nhất bị xóa → test questions hỏi về bài không còn trong index

- **Token F1** giảm từ **0.495 → 0.119** (giảm 37.6%) — nội dung câu trả lời sai do:
  - Summary bị blank → agent không có thông tin để trả lời
  - Noise injection → embedding vector bị lệch → ngữ nghĩa sai

### 🟢 Hiệu quả của Repair

- Sau khi repair từ raw records, **tất cả metrics phục hồi hoàn toàn** về baseline:
  - Hit Rate: 50.0% → **100.0%** ✅
  - Token F1: 0.119 → **0.495** ✅
- Repair strategy: load lại từ `data/raw/crossref_records.json` → clean lại → rebuild index
- **Kết luận:** Raw data là nguồn sự thật duy nhất (single source of truth). Giữ raw data nguyên vẹn cho phép repair nhanh chóng.

### 📌 Bài học về Data Observability

1. **Quality checks phát hiện được vấn đề** — corrupted dataset fail 1/6 checks
2. **Freshness monitoring** phát hiện 6 bài có ngày publish sai (2018)
3. **Metrics comparison** là bằng chứng định lượng về impact của data corruption
4. **Data lineage** (raw → clean → embed) cho phép repair mà không cần re-fetch API

---

_Report generated automatically by the corruption flow pipeline._
