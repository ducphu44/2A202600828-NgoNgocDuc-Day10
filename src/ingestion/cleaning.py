from __future__ import annotations

from datetime import datetime

import pandas as pd

from ingestion.crossref import PaperRecord


def build_clean_dataframe(records: list[PaperRecord], run_date: datetime) -> pd.DataFrame:
    """Clean raw records thành dataframe sẵn sàng để embed.

    1. Normalize title, summary, authors, categories.
    2. Parse published/updated date.
    3. Tính age_days.
    4. Tạo cột helper:
       - authors_joined
       - categories_joined
       - summary_chars
       - text_for_embedding
    5. Drop duplicates và filter row xấu.
    6. Sort dataframe và return.
    """

    # ------------------------------------------------------------------ #
    # BƯỚC 1 — Chuyển list PaperRecord thành list dict rồi tạo DataFrame  #
    # ------------------------------------------------------------------ #
    rows = []
    for r in records:
        rows.append({
            "paper_id":         r.paper_id,
            "title":            r.title,
            "summary":          r.summary,
            "authors":          r.authors,           # vẫn là list
            "categories":       r.categories,        # vẫn là list
            "primary_category": r.primary_category,
            "published":        r.published,
            "updated":          r.updated,
            "abs_url":          r.abs_url,
            "pdf_url":          r.pdf_url,
            "comment":          r.comment,
        })

    df = pd.DataFrame(rows)

    # ------------------------------------------------------------------ #
    # BƯỚC 2 — Normalize text (xóa khoảng trắng đầu/cuối, fill NaN)      #
    # ------------------------------------------------------------------ #
    df["title"]   = df["title"].fillna("").str.strip()
    df["summary"] = df["summary"].fillna("").str.strip()
    df["primary_category"] = df["primary_category"].fillna("")

    # ------------------------------------------------------------------ #
    # BƯỚC 3 — Tạo cột helper: authors_joined, categories_joined          #
    # ------------------------------------------------------------------ #
    # Ghép list authors thành 1 chuỗi, ví dụ: "Alice Smith; Bob Lee"
    df["authors_joined"] = df["authors"].apply(
        lambda x: "; ".join(x) if isinstance(x, list) else str(x)
    )
    # Ghép list categories thành 1 chuỗi, ví dụ: "CS, AI, NLP"
    df["categories_joined"] = df["categories"].apply(
        lambda x: ", ".join(x) if isinstance(x, list) else str(x)
    )

    # ------------------------------------------------------------------ #
    # BƯỚC 4 — Parse published date và tính age_days                      #
    # ------------------------------------------------------------------ #
    # Chuyển chuỗi "2025-12-30" thành datetime object
    df["published_dt"] = pd.to_datetime(df["published"], errors="coerce")

    # age_days = số ngày kể từ ngày publish đến hôm nay (run_date)
    run_ts = pd.Timestamp(run_date).tz_localize(None)
    df["age_days"] = (run_ts - df["published_dt"]).dt.days.fillna(9999).astype(int)

    # Giữ published ở dạng string "YYYY-MM-DD"
    df["published"] = df["published_dt"].dt.strftime("%Y-%m-%d").fillna("")
    df = df.drop(columns=["published_dt"])

    # ------------------------------------------------------------------ #
    # BƯỚC 5 — Tính summary_chars (số ký tự của abstract)                 #
    # ------------------------------------------------------------------ #
    df["summary_chars"] = df["summary"].str.len()

    # ------------------------------------------------------------------ #
    # BƯỚC 6 — Tạo cột text_for_embedding                                  #
    # Đây là đoạn text sẽ được đưa vào mô hình để tạo vector embedding    #
    # ------------------------------------------------------------------ #
    df["text_for_embedding"] = (
        "Title: "      + df["title"]             + "\n"
        + "Authors: "  + df["authors_joined"]    + "\n"
        + "Published: " + df["published"]        + "\n"
        + "Categories: " + df["categories_joined"] + "\n"
        + "Abstract: "  + df["summary"]
    )

    # ------------------------------------------------------------------ #
    # BƯỚC 7 — Xóa dữ liệu xấu                                            #
    # ------------------------------------------------------------------ #
    before = len(df)

    # Bỏ các row trùng paper_id (DOI)
    df = df.drop_duplicates(subset=["paper_id"])

    # Bỏ các row không có title
    df = df[df["title"].str.len() > 0]

    after = len(df)
    if before != after:
        print(f"  Dropped {before - after} invalid/duplicate rows")

    # ------------------------------------------------------------------ #
    # BƯỚC 8 — Sort theo ngày publish mới nhất lên đầu                    #
    # ------------------------------------------------------------------ #
    df = df.sort_values("published", ascending=False).reset_index(drop=True)

    return df
