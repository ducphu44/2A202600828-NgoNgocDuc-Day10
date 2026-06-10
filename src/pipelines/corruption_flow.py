from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd

from core.config import load_settings
from evaluation.metrics import evaluate_pipeline
from ingestion.cleaning import build_clean_dataframe
from ingestion.corruption import corrupt_clean_dataframe
from ingestion.crossref import load_raw_records
from observability.quality import build_freshness_report, run_data_quality_checks
from observability.reporting import generate_corruption_report
from retrieval.index import LocalEmbeddingIndex


def main() -> None:
    """Xây dựng corruption → evaluate → repair → compare flow.

    1. Load baseline metrics và clean dataset.
    2. Tạo corrupted dataframe.
    3. Save corrupted artifacts.
    4. Rebuild index và evaluate.
    5. Run quality checks/freshness trên corrupted data.
    6. Repair lại từ raw records.
    7. Evaluate repaired dataset.
    8. Tạo comparison report.
    """

    # ------------------------------------------------------------------ #
    # BƯỚC 1 — Load settings và baseline để so sánh sau này               #
    # ------------------------------------------------------------------ #
    settings = load_settings()
    run_date = datetime.now(UTC)

    print("=" * 60)
    print("  CORRUPTION FLOW — CORRUPT → REPAIR → COMPARE")
    print("=" * 60)
    print(f"  LLM Provider : {settings.llm_provider}")
    print(f"  LLM Model    : {settings.model_name}")
    print(f"  Run date     : {run_date.strftime('%Y-%m-%d %H:%M:%S')} UTC")
    print()

    # Kiểm tra baseline đã chạy chưa
    if not settings.paths.baseline_metrics.exists():
        raise RuntimeError(
            "❌ Baseline metrics not found! "
            "Please run phase1 first: PYTHONPATH=src python3 script/run_phase1.py"
        )

    # Load baseline metrics (để so sánh cuối)
    print("[Step 1] Loading baseline data...")
    with open(settings.paths.baseline_metrics, encoding="utf-8") as f:
        baseline_metrics = json.load(f)

    # Load clean CSV đã có từ phase1
    df_clean = pd.read_csv(settings.paths.clean_csv)

    # Load test set (dùng lại bộ câu hỏi từ baseline để so sánh công bằng)
    with open(settings.paths.eval_testset, encoding="utf-8") as f:
        test_samples = json.load(f)

    print(f"  → Baseline hit rate : {baseline_metrics.get('retrieval_hit_rate', 0):.1%}")
    print(f"  → Clean rows        : {len(df_clean)}")
    print(f"  → Test questions    : {len(test_samples)}")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 2 — Tạo corrupted dataframe                                    #
    # Áp dụng 6 loại lỗi lên clean data                                  #
    # ------------------------------------------------------------------ #
    print("[Step 2] Corrupting data...")
    df_corrupted = corrupt_clean_dataframe(df_clean, settings.paths.corruption_log)
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 3 — Lưu corrupted data ra file                                 #
    # ------------------------------------------------------------------ #
    print("[Step 3] Saving corrupted artifacts...")
    settings.paths.corrupted_clean_csv.parent.mkdir(parents=True, exist_ok=True)
    df_corrupted.to_csv(settings.paths.corrupted_clean_csv, index=False)
    df_corrupted.to_json(
        settings.paths.corrupted_clean_json,
        orient="records",
        force_ascii=False,
        indent=2,
    )
    print(f"  → CSV  : {settings.paths.corrupted_clean_csv}")
    print(f"  → JSON : {settings.paths.corrupted_clean_json}")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 4 — Rebuild ChromaDB index từ data bị lỗi, rồi evaluate        #
    # Đây là bước quan trọng: đo xem data xấu ảnh hưởng thế nào          #
    # ------------------------------------------------------------------ #
    print("[Step 4] Rebuilding corrupted index and evaluating...")
    print("  → Building ChromaDB from corrupted data...")
    corrupted_index = LocalEmbeddingIndex.build(
        df_corrupted,
        settings,
        settings.paths.corrupted_embeddings_json,
    )

    print(f"  → Evaluating {len(test_samples)} questions on corrupted data...")
    corrupted_bundle = evaluate_pipeline(
        settings=settings,
        index=corrupted_index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.corrupted_metrics,
        answers_output_path=settings.paths.corrupted_answers,
    )
    corrupted_metrics = corrupted_bundle.summary

    print(f"  → Hit Rate  : {corrupted_metrics.get('retrieval_hit_rate', 0):.1%}  "
          f"(was {baseline_metrics.get('retrieval_hit_rate', 0):.1%})")
    print(f"  → Token F1  : {corrupted_metrics.get('mean_token_f1', 0):.3f}  "
          f"(was {baseline_metrics.get('mean_token_f1', 0):.3f})")
    print(f"  → Judge Acc : {corrupted_metrics.get('judge_accuracy', 0):.1%}  "
          f"(was {baseline_metrics.get('judge_accuracy', 0):.1%})")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 5 — Kiểm tra quality và freshness trên data đã corrupt         #
    # Chứng minh quality checks phát hiện được vấn đề                    #
    # ------------------------------------------------------------------ #
    print("[Step 5] Running quality checks on corrupted data...")
    corrupted_quality = run_data_quality_checks(df_corrupted, settings, "corrupted")
    corrupted_freshness_path = settings.paths.quality_dir / "corrupted_freshness.json"
    corrupted_freshness = build_freshness_report(
        df_corrupted, settings, corrupted_freshness_path
    )
    print(f"  → Quality : {corrupted_quality['passed']}/{corrupted_quality['total_checks']} checks passed "
          f"({'⚠️ Degraded' if corrupted_quality['failed'] > 0 else '✅ OK'})")
    print(f"  → Freshness: {'✅ Fresh' if corrupted_freshness['is_fresh'] else '❌ Stale'} "
          f"(stale rows: {corrupted_freshness['stale_rows']}/{corrupted_freshness['total_rows']})")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 6 — Repair: load lại từ raw records rồi clean lại              #
    # Giống như "rollback" — quay về dữ liệu gốc từ nguồn API            #
    # ------------------------------------------------------------------ #
    print("[Step 6] Repairing data from raw records...")
    raw_records = load_raw_records(settings.paths.raw_records_json)
    df_repaired = build_clean_dataframe(raw_records, run_date)

    settings.paths.repaired_clean_csv.parent.mkdir(parents=True, exist_ok=True)
    df_repaired.to_csv(settings.paths.repaired_clean_csv, index=False)
    df_repaired.to_json(
        settings.paths.repaired_clean_json,
        orient="records",
        force_ascii=False,
        indent=2,
    )
    print(f"  → Repaired {len(df_repaired)} rows from raw source")
    print(f"  → CSV  : {settings.paths.repaired_clean_csv}")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 7 — Evaluate lại trên data đã repair                           #
    # Kỳ vọng: điểm phục hồi về gần baseline                             #
    # ------------------------------------------------------------------ #
    print("[Step 7] Rebuilding repaired index and evaluating...")
    print("  → Building ChromaDB from repaired data...")
    repaired_index = LocalEmbeddingIndex.build(
        df_repaired,
        settings,
        settings.paths.repaired_embeddings_json,
    )

    print(f"  → Evaluating {len(test_samples)} questions on repaired data...")
    repaired_bundle = evaluate_pipeline(
        settings=settings,
        index=repaired_index,
        test_set_path=settings.paths.eval_testset,
        metrics_output_path=settings.paths.repaired_metrics,
        answers_output_path=settings.paths.repaired_answers,
    )
    repaired_metrics = repaired_bundle.summary

    print(f"  → Hit Rate  : {repaired_metrics.get('retrieval_hit_rate', 0):.1%}  "
          f"(baseline: {baseline_metrics.get('retrieval_hit_rate', 0):.1%})")
    print(f"  → Token F1  : {repaired_metrics.get('mean_token_f1', 0):.3f}  "
          f"(baseline: {baseline_metrics.get('mean_token_f1', 0):.3f})")
    print(f"  → Judge Acc : {repaired_metrics.get('judge_accuracy', 0):.1%}  "
          f"(baseline: {baseline_metrics.get('judge_accuracy', 0):.1%})")
    print()

    # ------------------------------------------------------------------ #
    # BƯỚC 8 — Quality checks cho repaired data + tạo comparison report   #
    # ------------------------------------------------------------------ #
    print("[Step 8] Generating comparison report...")

    repaired_quality = run_data_quality_checks(df_repaired, settings, "repaired")
    repaired_freshness_path = settings.paths.quality_dir / "repaired_freshness.json"
    repaired_freshness = build_freshness_report(
        df_repaired, settings, repaired_freshness_path
    )

    generate_corruption_report(
        report_path=settings.paths.comparison_report,
        baseline_metrics=baseline_metrics,
        corrupted_metrics=corrupted_metrics,
        repaired_metrics=repaired_metrics,
        corrupted_quality=corrupted_quality,
        repaired_quality=repaired_quality,
        corrupted_freshness=corrupted_freshness,
        repaired_freshness=repaired_freshness,
    )

    # ------------------------------------------------------------------ #
    # TỔNG KẾT — In bảng so sánh 3 phase                                  #
    # ------------------------------------------------------------------ #
    print()
    print("=" * 60)
    print("  ✅  CORRUPTION FLOW COMPLETE!")
    print("=" * 60)
    print()
    print("  📊 FINAL COMPARISON TABLE:")
    print(f"  {'Metric':<25} {'Baseline':>10} {'Corrupted':>10} {'Repaired':>10}")
    print("  " + "-" * 58)

    for key, label in [
        ("retrieval_hit_rate", "Hit Rate"),
        ("mean_token_f1",      "Token F1"),
        ("judge_accuracy",     "Judge Accuracy"),
        ("mean_judge_score",   "Judge Score"),
    ]:
        b = baseline_metrics.get(key, 0)
        c = corrupted_metrics.get(key, 0)
        r = repaired_metrics.get(key, 0)
        trend_c = "📉" if c < b else "📈"
        trend_r = "📈" if r >= c else "📉"
        print(f"  {label:<25} {b:>9.3f}  {c:>8.3f}{trend_c}  {r:>8.3f}{trend_r}")

    print()
    print(f"  📄 Comparison report : {settings.paths.comparison_report}")
    print(f"  📊 Corrupted metrics : {settings.paths.corrupted_metrics}")
    print(f"  📊 Repaired metrics  : {settings.paths.repaired_metrics}")
    print()
