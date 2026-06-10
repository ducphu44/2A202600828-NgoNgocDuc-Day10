from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pandas as pd


def build_test_set(df: pd.DataFrame, output_path) -> list[dict[str, Any]]:
    """Tạo bộ evaluation set từ cleaned dataframe.

    1. Kiểm tra số lượng document tối thiểu.
    2. Chọn một số paper đại diện.
    3. Tạo nhiều loại câu hỏi:
       - summary   : hỏi về nội dung/chủ đề bài báo
       - authors   : hỏi về tác giả
       - date      : hỏi về ngày publish
       - categories: hỏi về lĩnh vực/chủ đề
    4. Mỗi row cần có:
       - id
       - question_type
       - question
       - ground_truth
       - ground_truth_doc_ids
    5. Ghi file JSON vào output_path.
    """

    # ------------------------------------------------------------------ #
    # BƯỚC 1 — Kiểm tra dataset có đủ dữ liệu không                       #
    # ------------------------------------------------------------------ #
    if len(df) < 3:
        raise ValueError(
            f"Cần ít nhất 3 papers để tạo test set, hiện có {len(df)} papers."
        )

    # ------------------------------------------------------------------ #
    # BƯỚC 2 — Chọn các paper đại diện để tạo câu hỏi                     #
    # Lấy tối đa 8 bài đầu (đã sort mới nhất lên đầu từ bước cleaning)   #
    # ------------------------------------------------------------------ #
    sample_df = df.head(min(8, len(df))).copy()

    # ------------------------------------------------------------------ #
    # BƯỚC 3 — Tạo câu hỏi cho từng paper                                 #
    # ------------------------------------------------------------------ #
    samples: list[dict[str, Any]] = []
    idx = 0

    for _, row in sample_df.iterrows():
        paper_id  = str(row["paper_id"])
        title     = str(row["title"])
        summary   = str(row["summary"]).strip()
        authors   = str(row["authors_joined"]).strip()
        published = str(row["published"]).strip()
        categories = str(row["categories_joined"]).strip()

        # -------------------------------------------------------------- #
        # Loại câu hỏi 1: SUMMARY — hỏi về nội dung chính của bài báo   #
        # Chỉ tạo nếu bài có summary (abstract) đủ dài                   #
        # -------------------------------------------------------------- #
        if len(summary) > 50:
            samples.append({
                "id": f"q{idx:03d}",
                "question_type": "summary",
                "question": f"What is the main topic or contribution of the paper titled '{title}'?",
                # ground_truth = phần đầu của abstract (tối đa 600 ký tự)
                "ground_truth": summary[:600],
                "ground_truth_doc_ids": [paper_id],
            })
            idx += 1

        # -------------------------------------------------------------- #
        # Loại câu hỏi 2: AUTHORS — hỏi về tác giả                       #
        # Chỉ tạo nếu bài có thông tin tác giả                           #
        # -------------------------------------------------------------- #
        if authors and authors != "nan":
            samples.append({
                "id": f"q{idx:03d}",
                "question_type": "authors",
                "question": f"Who are the authors of the paper '{title}'?",
                # ground_truth = tên tác giả đã ghép bằng dấu ";"
                "ground_truth": authors,
                "ground_truth_doc_ids": [paper_id],
            })
            idx += 1

        # -------------------------------------------------------------- #
        # Loại câu hỏi 3: DATE — hỏi về ngày publish                     #
        # Chỉ tạo nếu bài có ngày publish hợp lệ                         #
        # -------------------------------------------------------------- #
        if published and published != "nan" and len(published) >= 4:
            samples.append({
                "id": f"q{idx:03d}",
                "question_type": "date",
                "question": f"When was the paper '{title}' published?",
                # ground_truth = ngày publish dạng YYYY-MM-DD
                "ground_truth": published,
                "ground_truth_doc_ids": [paper_id],
            })
            idx += 1

        # -------------------------------------------------------------- #
        # Loại câu hỏi 4: CATEGORIES — hỏi về lĩnh vực nghiên cứu       #
        # Chỉ tạo nếu bài có thông tin categories                        #
        # -------------------------------------------------------------- #
        if categories and categories != "nan" and len(categories) > 2:
            samples.append({
                "id": f"q{idx:03d}",
                "question_type": "categories",
                "question": f"What are the research categories or subjects of the paper '{title}'?",
                # ground_truth = các category ghép bằng dấu phẩy
                "ground_truth": categories,
                "ground_truth_doc_ids": [paper_id],
            })
            idx += 1

    # ------------------------------------------------------------------ #
    # BƯỚC 4 — Kiểm tra tạo được ít nhất 1 câu hỏi                       #
    # ------------------------------------------------------------------ #
    if not samples:
        raise ValueError("Không thể tạo được câu hỏi nào từ dataset.")

    # ------------------------------------------------------------------ #
    # BƯỚC 5 — Ghi file JSON ra output_path                               #
    # ------------------------------------------------------------------ #
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(samples, f, ensure_ascii=False, indent=2)

    print(f"  Saved {len(samples)} test questions → {output_path}")
    return samples
