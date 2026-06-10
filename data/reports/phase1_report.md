# 📊 Phase 1 — Baseline Pipeline Report

> **Run date:** 2026-06-10T07:21:32.313067+00:00  
> **LLM Provider:** OpenAI · **Model:** gpt-4o-mini  
> **Embedding Model:** sentence-transformers/all-MiniLM-L6-v2

---

## 1. 🌐 Data Source

| Field | Value |
|-------|-------|
| **API** | Crossref REST API |
| **Search Query** | `agentic retrieval augmented generation large language model` |
| **Raw records fetched** | 24 papers |
| **After cleaning** | 24 papers |

---

## 2. 🤖 Agent Evaluation Metrics

```
  Retrieval Hit Rate  ████████████████████  100.0%
  Mean Token F1       ██████████░░░░░░░░░░  0.495
  Judge Accuracy      ███████░░░░░░░░░░░░░  33.3%
  Mean Judge Score    ███████████░░░░░░░░░  2.833/5.0
```

| Metric | Value | Interpretation |
|--------|-------|---------------|
| **Retrieval Hit Rate** | 100.0% | Agent tìm đúng tài liệu trong 100.0% câu hỏi |
| **Mean Token F1** | 0.495 | Độ trùng khớp từ ngữ giữa câu trả lời và ground truth |
| **Judge Accuracy** | 33.3% | Tỷ lệ LLM judge đánh giá câu trả lời là đúng |
| **Mean Judge Score** | 2.833/5 | Điểm chất lượng trung bình do LLM judge |
| **Samples evaluated** | 24 | Số câu hỏi trong test set |

> **📝 Analysis:** Hit rate đạt 100% cho thấy ChromaDB embedding index hoạt động tốt — agent luôn tìm được đúng tài liệu chứa câu trả lời. Token F1 = 0.495 phản ánh mức độ khớp từ ngữ trung bình, hợp lý vì câu hỏi summary yêu cầu diễn đạt lại nội dung phức tạp. Judge accuracy 33% chủ yếu do câu hỏi summary khó đánh giá tự động.

---

## 3. 🔍 Data Quality Report

**Total rows:** 24 | **Checks passed:** 6/6

| Check | Value | Status | Description |
|-------|-------|--------|-------------|
| `row_count` | 24 | ✅ PASS | Dataset phải có ít nhất 5 rows |
| `paper_id_not_null` | 0 | ✅ PASS | Không được có paper_id null |
| `paper_id_unique` | 24 | ✅ PASS | paper_id phải unique, không được trùng |
| `title_not_null` | 0 | ✅ PASS | Không được có title null hoặc rỗng |
| `summary_coverage` | 23/24 (96%) | ✅ PASS | Ít nhất 50% papers phải có abstract > 50 ký tự |
| `freshness` | 24/24 (100%) fresh papers | ✅ PASS | Ít nhất 50% papers phải được publish trong 180 ngày qua |

---

## 4. 🌿 Freshness Report

| Field | Value |
|-------|-------|
| **Latest published** | 2026-06-02 |
| **Oldest published** | 2025-12-19 |
| **Stale rows** | 0/24 (0%) |
| **Freshness threshold** | 180 days |
| **Overall status** | ✅ Fresh — dữ liệu còn mới |

---

_Report generated automatically by the baseline pipeline._
