from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd

from core.config import Settings


def run_data_quality_checks(df: pd.DataFrame, settings: Settings, report_name: str) -> dict[str, Any]:
    """Tạo bộ data quality checks.

    1. Check row count.
    2. Check `paper_id` not null và unique.
    3. Check `title` not null.
    4. Check độ dài `summary`.
    5. Check freshness bằng `age_days`.
    6. Ghi kết quả vào `data/quality/`.
    """

    checks: dict[str, Any] = {}

    # Check 1: Số dòng tối thiểu (phải có ít nhất 5 papers)
    checks["row_count"] = {
        "value": len(df),
        "pass": len(df) >= 5,
        "description": "Dataset phải có ít nhất 5 rows",
    }

    # Check 2: paper_id không được null
    null_ids = int(df["paper_id"].isna().sum())
    checks["paper_id_not_null"] = {
        "value": null_ids,
        "pass": null_ids == 0,
        "description": "Không được có paper_id null",
    }

    # Check 3: paper_id phải unique (không trùng)
    n_unique = int(df["paper_id"].nunique())
    checks["paper_id_unique"] = {
        "value": n_unique,
        "pass": n_unique == len(df),
        "description": "paper_id phải unique, không được trùng",
    }

    # Check 4: title không được null hoặc rỗng
    null_titles = int((df["title"].isna() | (df["title"].str.strip() == "")).sum())
    checks["title_not_null"] = {
        "value": null_titles,
        "pass": null_titles == 0,
        "description": "Không được có title null hoặc rỗng",
    }

    # Check 5: Ít nhất 50% bài có summary đủ dài (> 50 ký tự)
    has_summary = int((df["summary_chars"] > 50).sum())
    ratio = has_summary / len(df) if len(df) > 0 else 0
    checks["summary_coverage"] = {
        "value": f"{has_summary}/{len(df)} ({ratio:.0%})",
        "pass": ratio >= 0.5,
        "description": "Ít nhất 50% papers phải có abstract > 50 ký tự",
    }

    # Check 6: Freshness — ít nhất 50% bài phải còn "fresh" (trong 180 ngày gần đây)
    fresh_count = int((df["age_days"] <= settings.freshness_threshold_days).sum())
    fresh_ratio = fresh_count / len(df) if len(df) > 0 else 0
    checks["freshness"] = {
        "value": f"{fresh_count}/{len(df)} ({fresh_ratio:.0%}) fresh papers",
        "pass": fresh_ratio >= 0.5,
        "description": f"Ít nhất 50% papers phải được publish trong {settings.freshness_threshold_days} ngày qua",
    }

    # Tổng hợp kết quả
    passed = sum(1 for c in checks.values() if c["pass"])
    failed = sum(1 for c in checks.values() if not c["pass"])

    result: dict[str, Any] = {
        "report_name": report_name,
        "total_rows": len(df),
        "total_checks": len(checks),
        "passed": passed,
        "failed": failed,
        "checks": checks,
    }

    # Lưu file JSON vào data/quality/
    settings.paths.quality_dir.mkdir(parents=True, exist_ok=True)
    out_path = settings.paths.quality_dir / f"{report_name}_quality.json"
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
    print(f"  Quality report saved → {out_path}")

    return result


def build_freshness_report(df: pd.DataFrame, settings: Settings, report_path) -> dict[str, Any]:
    """Tổng hợp freshness report.

    1. Tìm latest và oldest published date.
    2. Đếm số dòng stale.
    3. Tạo payload.
    4. Ghi JSON report.
    """

    # Lấy các giá trị published hợp lệ
    valid_dates = df["published"][df["published"].str.len() >= 4]

    latest_published = str(valid_dates.max()) if len(valid_dates) > 0 else "N/A"
    oldest_published = str(valid_dates.min()) if len(valid_dates) > 0 else "N/A"

    # Đếm số row "stale" (quá cũ, vượt threshold)
    stale_count = int((df["age_days"] > settings.freshness_threshold_days).sum())
    total = len(df)
    stale_ratio = stale_count / total if total > 0 else 0

    report: dict[str, Any] = {
        "latest_published": latest_published,
        "oldest_published": oldest_published,
        "stale_rows": stale_count,
        "total_rows": total,
        "stale_ratio": round(stale_ratio, 4),
        "freshness_threshold_days": settings.freshness_threshold_days,
        "is_fresh": stale_ratio < 0.5,   # fresh nếu < 50% bài bị stale
    }

    Path(report_path).parent.mkdir(parents=True, exist_ok=True)
    with open(report_path, "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    print(f"  Freshness report saved → {report_path}")

    return report
