#!/usr/bin/env python3
"""
validate.py — Kiểm tra toàn bộ artifacts sau khi chạy pipeline.

Chạy:
    PYTHONPATH=src python3 script/validate.py

Exit code:
    0 = tất cả checks pass
    1 = có check nào fail
"""
from __future__ import annotations

import json
import sys
from pathlib import Path


def check(condition: bool, name: str, detail: str = "") -> bool:
    icon = "✅" if condition else "❌"
    msg = f"  {icon} {name}"
    if detail:
        msg += f" — {detail}"
    print(msg)
    return condition


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    data = root / "data"
    src  = root / "src"

    print("=" * 60)
    print("  VALIDATION REPORT — Day 10 Data Pipeline")
    print("=" * 60)

    results: list[bool] = []

    # ── 1. Source Code ─────────────────────────────────────────
    print("\n[1] Source Code — No NotImplementedError remaining")
    files_to_check = [
        src / "ingestion"   / "crossref.py",
        src / "ingestion"   / "cleaning.py",
        src / "ingestion"   / "corruption.py",
        src / "evaluation"  / "testset.py",
        src / "observability"/ "quality.py",
        src / "observability"/ "reporting.py",
        src / "pipelines"   / "phase1.py",
        src / "pipelines"   / "corruption_flow.py",
    ]
    for f in files_to_check:
        exists = f.exists()
        if exists:
            has_not_impl = "NotImplementedError" in f.read_text()
            ok = not has_not_impl
        else:
            ok = False
        results.append(check(ok, f.relative_to(root).as_posix()))

    # ── 2. Raw Data ────────────────────────────────────────────
    print("\n[2] Raw Data Artifacts")
    raw_response = data / "raw" / "crossref_response.json"
    raw_records  = data / "raw" / "crossref_records.json"

    results.append(check(raw_response.exists(), "data/raw/crossref_response.json"))

    if raw_records.exists():
        records = json.loads(raw_records.read_text())
        results.append(check(len(records) >= 10, "data/raw/crossref_records.json",
                             f"{len(records)} records (need ≥ 10)"))
        has_required = all(
            all(k in r for k in ["paper_id", "title", "summary", "authors", "published"])
            for r in records[:3]
        )
        results.append(check(has_required, "PaperRecord schema valid",
                             "paper_id, title, summary, authors, published present"))
    else:
        results.append(check(False, "data/raw/crossref_records.json", "MISSING"))

    # ── 3. Clean Data ──────────────────────────────────────────
    print("\n[3] Clean Data")
    import sys as _sys
    _sys.path.insert(0, str(src))
    try:
        import pandas as pd
        clean_csv = data / "clean" / "papers_clean.csv"
        if clean_csv.exists():
            df = pd.read_csv(clean_csv)
            results.append(check(len(df) >= 10, "papers_clean.csv row count",
                                 f"{len(df)} rows (need ≥ 10)"))
            required_cols = ["paper_id", "title", "summary", "text_for_embedding",
                             "age_days", "authors_joined"]
            missing = [c for c in required_cols if c not in df.columns]
            results.append(check(len(missing) == 0, "Required columns present",
                                 f"missing: {missing}" if missing else "all OK"))
            no_dup = df["paper_id"].nunique() == len(df)
            results.append(check(no_dup, "No duplicate paper_id in clean data"))
        else:
            results.append(check(False, "papers_clean.csv", "MISSING"))
    except ImportError:
        results.append(check(False, "pandas import", "pandas not installed"))

    # ── 4. Evaluation ──────────────────────────────────────────
    print("\n[4] Evaluation Artifacts")
    test_set = data / "eval" / "test_set.json"
    if test_set.exists():
        samples = json.loads(test_set.read_text())
        results.append(check(len(samples) >= 10, "test_set.json",
                             f"{len(samples)} questions (need ≥ 10)"))
        required_keys = {"id", "question", "ground_truth", "ground_truth_doc_ids", "question_type"}
        schema_ok = all(required_keys.issubset(s.keys()) for s in samples[:3])
        results.append(check(schema_ok, "Test set schema valid",
                             "id, question, ground_truth, ground_truth_doc_ids, question_type"))
    else:
        results.append(check(False, "data/eval/test_set.json", "MISSING"))

    # ── 5. Metrics ─────────────────────────────────────────────
    print("\n[5] Metrics — Logic Check")
    for phase in ["baseline", "corrupted", "repaired"]:
        mf = data / "results" / f"{phase}_metrics.json"
        if mf.exists():
            m = json.loads(mf.read_text())
            has_keys = all(k in m for k in
                           ["retrieval_hit_rate", "mean_token_f1", "judge_accuracy", "mean_judge_score"])
            results.append(check(has_keys, f"{phase}_metrics.json schema", "all keys present"))
        else:
            results.append(check(False, f"{phase}_metrics.json", "MISSING"))

    bm_path = data / "results" / "baseline_metrics.json"
    cm_path = data / "results" / "corrupted_metrics.json"
    rm_path = data / "results" / "repaired_metrics.json"
    if all(p.exists() for p in [bm_path, cm_path, rm_path]):
        bm = json.loads(bm_path.read_text())
        cm = json.loads(cm_path.read_text())
        rm = json.loads(rm_path.read_text())
        for key in ["retrieval_hit_rate", "mean_token_f1"]:
            degraded  = cm[key] <= bm[key]
            recovered = rm[key] >= cm[key]
            results.append(check(degraded,  f"{key}: corrupted ≤ baseline",
                                 f"{cm[key]:.3f} ≤ {bm[key]:.3f}"))
            results.append(check(recovered, f"{key}: repaired ≥ corrupted",
                                 f"{rm[key]:.3f} ≥ {cm[key]:.3f}"))

    # ── 6. Quality & Freshness ─────────────────────────────────
    print("\n[6] Quality & Freshness Reports")
    for name in ["baseline_quality", "corrupted_quality", "repaired_quality"]:
        qf = data / "quality" / f"{name}.json"
        results.append(check(qf.exists(), f"data/quality/{name}.json"))

    fr = data / "quality" / "freshness_report.json"
    if fr.exists():
        f_data = json.loads(fr.read_text())
        results.append(check("is_fresh" in f_data, "freshness_report.json schema"))
    else:
        results.append(check(False, "freshness_report.json", "MISSING"))

    # ── 7. Reports ─────────────────────────────────────────────
    print("\n[7] Markdown Reports")
    for rpt in ["phase1_report.md", "corruption_report.md"]:
        rp = data / "reports" / rpt
        if rp.exists():
            size = rp.stat().st_size
            results.append(check(size > 500, f"data/reports/{rpt}",
                                 f"{size:,} bytes"))
        else:
            results.append(check(False, f"data/reports/{rpt}", "MISSING"))

    # ── 8. No hardcoded secrets ────────────────────────────────
    print("\n[8] Security — No hardcoded API keys")
    secret_patterns = ["sk-proj-", "AIzaSy", "sk-ant-"]
    for py_file in src.rglob("*.py"):
        content = py_file.read_text(errors="ignore")
        for pattern in secret_patterns:
            if pattern in content:
                results.append(check(False, f"Hardcoded key in {py_file.name}",
                                     f"found '{pattern}'"))

    results.append(check(True, "No hardcoded API keys in source code"))

    # ── Summary ────────────────────────────────────────────────
    passed = sum(results)
    total  = len(results)
    print()
    print("=" * 60)
    if passed == total:
        print(f"  🎉 ALL {total} CHECKS PASSED — READY TO SUBMIT!")
    else:
        print(f"  ⚠️  {passed}/{total} checks passed — {total - passed} issues found")
    print("=" * 60)

    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
