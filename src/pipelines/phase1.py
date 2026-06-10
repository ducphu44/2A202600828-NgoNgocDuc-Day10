from __future__ import annotations

import json
from datetime import UTC, datetime

from core.config import load_settings
from evaluation.metrics import evaluate_pipeline
from evaluation.testset import build_test_set
from ingestion.cleaning import build_clean_dataframe
from ingestion.crossref import fetch_source_records, load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_phase1_report
from retrieval.index import LocalEmbeddingIndex


def main() -> None:
    """Baseline pipeline end-to-end.

    1. Load settings.
    2. Load hoặc fetch raw records.
    3. Clean data.
    4. Save clean CSV/JSON.
    5. Build Chroma index.
    6. Tạo hoặc load evaluation set.
    7. Evaluate.
    8. Run quality checks và freshness report.
    9. Tạo markdown report.
    """

    # ------------------------------------------------------------------ #
    # BƯỚC 1 — Load settings (đọc .env, thiết lập paths)                  #
    # ------------------------------------------------------------------ #
    settings = load_settings()
    run_date = datetime.now(UTC)

    print("=" * 60)
    print("  PHASE 1 — BASELINE PIPELINE")
    print("=" * 60)
    print(f"  LLM Provider : {settings.llm_provider}")
    print(f"  LLM Model    : {settings.model_name}")
    print(f"  Run date     : {run_date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 2 — Load hoặc fetch raw records                                 #
    # - Nếu REFRESH_SOURCE=1 hoặc chưa có file → gọi API                  #
    # - Nếu đã có file → load từ cache (tiết kiệm thời gian)              #
    # ------------------------------------------------------------------ #
    print("[Step 2] Loading raw records...")
    if settings.refresh_source or not settings.paths.raw_records_json.exists():
        print("  → Fetching fresh data from Crossref API...")
        records = fetch_source_records(settings)
    else:
        print(f"  → Using cached records from {settings.paths.raw_records_json}")
        records = load_raw_records(settings.paths.raw_records_json)
    print(f"  → {len(records)} records loaded\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 3 — Clean data                                                  #
    # Normalize text, tính age_days, tạo text_for_embedding               #
    # ------------------------------------------------------------------ #
    print("[Step 3] Cleaning data...")
    df = build_clean_dataframe(records, run_date)
    print(f"  → {len(df)} clean rows, {len(df.columns)} columns\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 4 — Save clean data ra CSV và JSON                              #
    # ------------------------------------------------------------------ #
    print("[Step 4] Saving clean data...")
    settings.paths.clean_csv.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(settings.paths.clean_csv, index=False)
    df.to_json(settings.paths.clean_json, orient="records", force_ascii=False, indent=2)
    print(f"  → CSV  : {settings.paths.clean_csv}")
    print(f"  → JSON : {settings.paths.clean_json}\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 5 — Build Chroma embedding index                               #
    # Chuyển text_for_embedding thành vectors, nạp vào ChromaDB           #
    # ------------------------------------------------------------------ #
    print("[Step 5] Building embedding index (ChromaDB)...")
    print("  → This may take 1-2 minutes for the first time...")
    index = LocalEmbeddingIndex.build(df, settings)
    print(f"  → Index '{settings.baseline_collection_name}' built with {len(df)} documents\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 6 — Tạo hoặc load evaluation test set                          #
    # ------------------------------------------------------------------ #
    print("[Step 6] Preparing evaluation test set...")
    if settings.refresh_test_set or not settings.paths.eval_testset.exists():
        print("  → Building new test set from clean data...")
        build_test_set(df, settings.paths.eval_testset)

    with open(settings.paths.eval_testset, encoding="utf-8") as f:
        test_samples = json.load(f)
    print(f"  → {len(test_samples)} test questions ready\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 7 — Evaluate: chạy từng câu hỏi qua agent, tính metrics        #
    # - agent tìm kiếm trong ChromaDB                                      #
    # - LLM trả lời câu hỏi                                               #
    # - So sánh với ground_truth để tính điểm                             #
    # ------------------------------------------------------------------ #
    print("[Step 7] Evaluating RAG pipeline...")
    print(f"  → Running {len(test_samples)} questions through agent (this will call OpenAI API)...")
    bundle = evaluate_pipeline(
        settings=settings,
        index=index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.baseline_metrics,
        answers_output_path=settings.paths.baseline_answers,
    )
    metrics = bundle.summary
    print(f"  → Retrieval Hit Rate : {metrics.get('retrieval_hit_rate', 0):.1%}")
    print(f"  → Mean Token F1      : {metrics.get('mean_token_f1', 0):.3f}")
    print(f"  → Judge Accuracy     : {metrics.get('judge_accuracy', 0):.1%}")
    print(f"  → Mean Judge Score   : {metrics.get('mean_judge_score', 0):.3f}")
    print(f"  → Saved to           : {settings.paths.baseline_metrics}\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 8 — Data quality checks và freshness report                     #
    # ------------------------------------------------------------------ #
    print("[Step 8] Running data quality & freshness checks...")
    quality = run_data_quality_checks(df, settings, "baseline")
    freshness = build_freshness_report(df, settings, settings.paths.freshness_report)
    print(f"  → Quality : {quality['passed']}/{quality['total_checks']} checks passed")
    print(f"  → Freshness: {'Fresh ✅' if freshness['is_fresh'] else 'Stale ⚠️'} "
          f"(latest: {freshness['latest_published']})\n")

    # ------------------------------------------------------------------ #
    # BƯỚC 9 — Tạo markdown report tổng hợp                               #
    # ------------------------------------------------------------------ #
    print("[Step 9] Generating markdown report...")
    source_summary = {
        "source": settings.source_api,
        "query": settings.source_query,
        "total_raw": len(records),
        "total_clean": len(df),
        "run_date": run_date.isoformat(),
    }
    generate_phase1_report(
        settings.paths.baseline_report,
        source_summary,
        metrics,
        quality,
        freshness,
    )

    # ------------------------------------------------------------------ #
    # TỔNG KẾT                                                             #
    # ------------------------------------------------------------------ #
    print()
    print("=" * 60)
    print("  ✅  PHASE 1 COMPLETE!")
    print("=" * 60)
    print(f"  📄 Clean data  : {settings.paths.clean_csv}")
    print(f"  📊 Metrics     : {settings.paths.baseline_metrics}")
    print(f"  🔍 Answers     : {settings.paths.baseline_answers}")
    print(f"  📋 Report      : {settings.paths.baseline_report}")
    print(f"  🔎 Quality     : {settings.paths.quality_dir}")
    print()
