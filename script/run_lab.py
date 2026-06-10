#!/usr/bin/env python3
"""
run_lab.py — CLI để chạy toàn bộ hoặc từng bước của bài lab.

Cách dùng:
    # Chạy toàn bộ end-to-end:
    PYTHONPATH=src python3 script/run_lab.py --all

    # Chỉ chạy phase 1 (baseline):
    PYTHONPATH=src python3 script/run_lab.py --phase1

    # Chỉ chạy corruption flow:
    PYTHONPATH=src python3 script/run_lab.py --corrupt

    # Chạy validate:
    PYTHONPATH=src python3 script/run_lab.py --validate

    # Fetch data mới từ API:
    PYTHONPATH=src python3 script/run_lab.py --phase1 --refresh

    # Xem help:
    PYTHONPATH=src python3 script/run_lab.py --help
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SRC  = ROOT / "src"


def banner(msg: str) -> None:
    print()
    print("=" * 60)
    print(f"  {msg}")
    print("=" * 60)


def run_phase1(refresh: bool = False) -> int:
    banner("PHASE 1 — Baseline Pipeline")
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    if refresh:
        env["REFRESH_SOURCE"]   = "1"
        env["REFRESH_TEST_SET"] = "1"
        print("  [INFO] REFRESH_SOURCE=1, REFRESH_TEST_SET=1 — will re-fetch from API")
    result = subprocess.run(
        [sys.executable, str(ROOT / "script" / "run_phase1.py")],
        env=env,
    )
    return result.returncode


def run_corrupt() -> int:
    banner("CORRUPTION FLOW — Corrupt → Repair → Compare")
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    result = subprocess.run(
        [sys.executable, str(ROOT / "script" / "run_corruption_flow.py")],
        env=env,
    )
    return result.returncode


def run_validate() -> int:
    banner("VALIDATION — Checking all artifacts")
    env = {**os.environ, "PYTHONPATH": str(SRC)}
    result = subprocess.run(
        [sys.executable, str(ROOT / "script" / "validate.py")],
        env=env,
    )
    return result.returncode


def show_summary() -> None:
    banner("ARTIFACTS SUMMARY")
    data = ROOT / "data"
    sections = {
        "Raw Data":     ["raw/crossref_response.json", "raw/crossref_records.json"],
        "Clean Data":   ["clean/papers_clean.csv", "clean/papers_clean_corrupted.csv",
                         "clean/papers_clean_repaired.csv"],
        "Embeddings":   ["embeddings/papers_embeddings.json"],
        "Evaluation":   ["eval/test_set.json"],
        "Results":      ["results/baseline_metrics.json", "results/corrupted_metrics.json",
                         "results/repaired_metrics.json"],
        "Quality":      ["quality/baseline_quality.json", "quality/corrupted_quality.json",
                         "quality/freshness_report.json"],
        "Reports":      ["reports/phase1_report.md", "reports/corruption_report.md"],
    }
    for section, files in sections.items():
        print(f"\n  📁 {section}")
        for f in files:
            p = data / f
            if p.exists():
                size = p.stat().st_size
                print(f"    ✅ {f:<45} {size:>8,} bytes")
            else:
                print(f"    ❌ {f:<45} MISSING")


def main() -> None:
    parser = argparse.ArgumentParser(
        prog="run_lab.py",
        description="Day 10 — Data Pipeline & Data Observability CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  PYTHONPATH=src python3 script/run_lab.py --all          # full end-to-end
  PYTHONPATH=src python3 script/run_lab.py --phase1       # baseline only
  PYTHONPATH=src python3 script/run_lab.py --corrupt      # corruption flow only
  PYTHONPATH=src python3 script/run_lab.py --validate     # check all artifacts
  PYTHONPATH=src python3 script/run_lab.py --summary      # list output files
  PYTHONPATH=src python3 script/run_lab.py --all --refresh  # re-fetch from API
        """,
    )
    parser.add_argument("--all",      action="store_true", help="Chạy phase1 + corruption flow + validate")
    parser.add_argument("--phase1",   action="store_true", help="Chỉ chạy baseline pipeline (phase 1)")
    parser.add_argument("--corrupt",  action="store_true", help="Chỉ chạy corruption flow")
    parser.add_argument("--validate", action="store_true", help="Kiểm tra toàn bộ artifacts")
    parser.add_argument("--summary",  action="store_true", help="Hiển thị danh sách file đầu ra")
    parser.add_argument("--refresh",  action="store_true", help="Re-fetch data từ API (bỏ qua cache)")

    args = parser.parse_args()

    # Default: hiển thị help nếu không có flag nào
    if not any([args.all, args.phase1, args.corrupt, args.validate, args.summary]):
        parser.print_help()
        return

    exit_code = 0

    if args.summary:
        show_summary()
        return

    if args.all or args.phase1:
        rc = run_phase1(refresh=args.refresh)
        if rc != 0:
            print("\n❌ Phase 1 failed! Fix errors above before continuing.")
            sys.exit(rc)

    if args.all or args.corrupt:
        rc = run_corrupt()
        if rc != 0:
            print("\n❌ Corruption flow failed! Fix errors above.")
            sys.exit(rc)

    if args.all or args.validate:
        rc = run_validate()
        exit_code = rc

    if args.all:
        show_summary()

    sys.exit(exit_code)


if __name__ == "__main__":
    main()
