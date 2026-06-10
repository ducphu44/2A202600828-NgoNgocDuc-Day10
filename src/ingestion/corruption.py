from __future__ import annotations

import json
import random
from pathlib import Path
from typing import Any

import pandas as pd


def corrupt_clean_dataframe(df: pd.DataFrame, output_log_path) -> pd.DataFrame:
    """Simulate nhiều dạng data corruption.

    1. Drop một số latest records.
    2. Blank summary ở một số dòng.
    3. Inject noise vào text.
    4. Làm title bị truncate.
    5. Làm published date cũ đi.
    6. Add duplicate rows.
    7. Rebuild `text_for_embedding`.
    8. Ghi corruption log vào output_log_path.
    """

    # Dùng seed cố định để kết quả reproducible (chạy lại cũng ra giống nhau)
    random.seed(42)

    corrupted = df.copy()
    log: list[dict[str, Any]] = []

    print(f"  Original dataset: {len(corrupted)} rows")

    # ------------------------------------------------------------------ #
    # CORRUPTION 1: Xóa 3 bài mới nhất                                    #
    # Giả lập: pipeline bị lỗi, không lấy được data mới nhất             #
    # ------------------------------------------------------------------ #
    n_drop = min(3, len(corrupted) // 5)   # xóa 3 bài hoặc 20% tùy cái nào nhỏ hơn
    dropped_ids = corrupted.head(n_drop)["paper_id"].tolist()
    corrupted = corrupted.iloc[n_drop:].reset_index(drop=True)

    log.append({
        "corruption_type": "drop_latest_records",
        "description": f"Xóa {n_drop} bài mới nhất — giả lập pipeline không lấy được data mới",
        "count": n_drop,
        "affected_paper_ids": dropped_ids,
    })
    print(f"  [Corruption 1] Dropped {n_drop} latest records → {len(corrupted)} rows remain")

    # ------------------------------------------------------------------ #
    # CORRUPTION 2: Xóa trắng summary của 4 bài                           #
    # Giả lập: lỗi parsing → abstract bị mất                              #
    # ------------------------------------------------------------------ #
    n_blank = min(4, len(corrupted) // 5)
    blank_idx = random.sample(range(len(corrupted)), n_blank)
    original_summaries = corrupted.loc[blank_idx, "summary"].tolist()

    corrupted.loc[blank_idx, "summary"] = ""
    corrupted.loc[blank_idx, "summary_chars"] = 0

    log.append({
        "corruption_type": "blank_summary",
        "description": f"Xóa trắng summary của {n_blank} bài — giả lập lỗi parsing abstract",
        "count": n_blank,
        "affected_indices": blank_idx,
    })
    print(f"  [Corruption 2] Blanked summary of {n_blank} rows")

    # ------------------------------------------------------------------ #
    # CORRUPTION 3: Thêm noise vào summary của 3 bài                      #
    # Giả lập: lỗi encoding hoặc bị inject HTML/ký tự lạ                 #
    # ------------------------------------------------------------------ #
    remaining_idx = [i for i in range(len(corrupted)) if i not in blank_idx]
    n_noise = min(3, len(remaining_idx))
    noise_idx = random.sample(remaining_idx, n_noise)

    noise_texts = [
        "!@#$%^&*() CORRUPTED DATA NULL NULL ",
        ">>> ENCODING ERROR: ????? <<<< ",
        "<script>alert('xss')</script> GARBLED: ",
    ]
    for i, idx in enumerate(noise_idx):
        noise = noise_texts[i % len(noise_texts)]
        corrupted.loc[idx, "summary"] = noise + str(corrupted.loc[idx, "summary"])

    log.append({
        "corruption_type": "noise_injection",
        "description": f"Thêm noise ký tự lạ vào summary {n_noise} bài — giả lập lỗi encoding",
        "count": n_noise,
        "affected_indices": noise_idx,
    })
    print(f"  [Corruption 3] Injected noise into {n_noise} summaries")

    # ------------------------------------------------------------------ #
    # CORRUPTION 4: Cắt ngắn title của 4 bài (chỉ giữ 15 ký tự đầu)      #
    # Giả lập: lỗi truncation khi lưu database, title bị cắt             #
    # ------------------------------------------------------------------ #
    n_trunc = min(4, len(corrupted))
    trunc_idx = random.sample(range(len(corrupted)), n_trunc)

    for idx in trunc_idx:
        original = str(corrupted.loc[idx, "title"])
        corrupted.loc[idx, "title"] = original[:15] + "..."

    log.append({
        "corruption_type": "truncate_title",
        "description": f"Cắt ngắn title của {n_trunc} bài xuống còn 15 ký tự — giả lập lỗi database truncation",
        "count": n_trunc,
        "affected_indices": trunc_idx,
    })
    print(f"  [Corruption 4] Truncated title of {n_trunc} rows")

    # ------------------------------------------------------------------ #
    # CORRUPTION 5: Làm ngày publish thành 2018 cho 3 bài                 #
    # Giả lập: lỗi migration dữ liệu, ngày bị reset về quá khứ           #
    # Hậu quả: bài sẽ bị coi là "stale" trong freshness check            #
    # ------------------------------------------------------------------ #
    n_stale = min(3, len(corrupted))
    stale_idx = random.sample(range(len(corrupted)), n_stale)

    for idx in stale_idx:
        corrupted.loc[idx, "published"] = "2018-01-01"
        corrupted.loc[idx, "age_days"] = 3000   # ~8 năm → rất stale

    log.append({
        "corruption_type": "stale_dates",
        "description": f"Đặt published date = '2018-01-01' cho {n_stale} bài — giả lập lỗi migration ngày tháng",
        "count": n_stale,
        "affected_indices": stale_idx,
    })
    print(f"  [Corruption 5] Made {n_stale} rows stale (published=2018-01-01)")

    # ------------------------------------------------------------------ #
    # CORRUPTION 6: Thêm 3 dòng trùng lặp (duplicate)                    #
    # Giả lập: pipeline chạy 2 lần, insert cùng 1 bài 2 lần vào DB       #
    # ------------------------------------------------------------------ #
    n_dup = min(3, len(corrupted))
    dup_rows = corrupted.head(n_dup).copy()
    corrupted = pd.concat([corrupted, dup_rows], ignore_index=True)

    log.append({
        "corruption_type": "add_duplicates",
        "description": f"Thêm {n_dup} dòng trùng lặp — giả lập pipeline insert data 2 lần",
        "count": n_dup,
    })
    print(f"  [Corruption 6] Added {n_dup} duplicate rows → {len(corrupted)} rows total")

    # ------------------------------------------------------------------ #
    # BƯỚC 7 — Rebuild text_for_embedding sau khi đã corrupt              #
    # Vì title và summary đã bị thay đổi nên cần cập nhật lại            #
    # ------------------------------------------------------------------ #
    corrupted["summary_chars"] = corrupted["summary"].fillna("").str.len()
    corrupted["text_for_embedding"] = (
        "Title: "        + corrupted["title"].fillna("")            + "\n"
        + "Authors: "   + corrupted["authors_joined"].fillna("")    + "\n"
        + "Published: " + corrupted["published"].fillna("")         + "\n"
        + "Abstract: "  + corrupted["summary"].fillna("")
    )

    # ------------------------------------------------------------------ #
    # BƯỚC 8 — Ghi corruption log ra file JSON                            #
    # Log này mô tả chính xác những gì đã bị corrupt                     #
    # ------------------------------------------------------------------ #
    summary_log = {
        "original_rows": len(df),
        "corrupted_rows": len(corrupted),
        "total_corruptions": len(log),
        "corruptions": log,
    }

    Path(output_log_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_log_path, "w", encoding="utf-8") as f:
        json.dump(summary_log, f, ensure_ascii=False, indent=2)

    print(f"  Corruption log saved → {output_log_path}")
    print(f"  Final corrupted dataset: {len(corrupted)} rows")

    return corrupted
