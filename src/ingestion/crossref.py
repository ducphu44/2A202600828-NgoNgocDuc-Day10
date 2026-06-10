from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass
from pathlib import Path

import requests

from core.config import Settings


@dataclass(frozen=True)
class PaperRecord:
    paper_id: str
    title: str
    summary: str
    authors: list[str]
    categories: list[str]
    primary_category: str
    published: str
    updated: str
    abs_url: str
    pdf_url: str
    comment: str


def _clean_text(text: str) -> str:
    """Xóa các HTML/XML tag và khoảng trắng thừa."""
    text = re.sub(r"<[^>]+>", "", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def parse_crossref_payload(payload: dict) -> list[PaperRecord]:
    """Parse Crossref API payload thành list PaperRecord.

    1. Duyệt payload["message"]["items"].
    2. Lấy DOI, title, abstract, authors, subject, dates, URLs.
    3. Chuẩn hóa text và bỏ record không hợp lệ.
    4. Trả về list PaperRecord.
    """
    records: list[PaperRecord] = []
    items = payload.get("message", {}).get("items", [])

    for item in items:
        # --- DOI (dùng làm paper_id) ---
        doi = item.get("DOI", "").strip()
        if not doi:
            continue  # bỏ qua record không có DOI

        # --- Title ---
        title_list = item.get("title", [])
        title = _clean_text(title_list[0]) if title_list else ""
        if not title:
            continue  # bỏ qua nếu không có title

        # --- Summary / Abstract ---
        summary = _clean_text(item.get("abstract", ""))

        # --- Authors ---
        authors: list[str] = []
        for author in item.get("author", []):
            given = author.get("given", "").strip()
            family = author.get("family", "").strip()
            full_name = f"{given} {family}".strip()
            if full_name:
                authors.append(full_name)

        # --- Categories / Subjects ---
        categories: list[str] = item.get("subject", [])
        primary_category = categories[0] if categories else ""

        # --- Published date ---
        pub_parts = item.get("published", {}).get("date-parts", [[]])
        if pub_parts and pub_parts[0]:
            parts = pub_parts[0]
            year = parts[0] if len(parts) > 0 else 2000
            month = parts[1] if len(parts) > 1 else 1
            day = parts[2] if len(parts) > 2 else 1
            published = f"{year:04d}-{month:02d}-{day:02d}"
        else:
            published = ""

        # --- Updated date (deposited) ---
        deposited_dt = item.get("deposited", {}).get("date-time", "")
        updated = deposited_dt[:10] if deposited_dt else published

        # --- URLs ---
        abs_url = item.get("URL", f"https://doi.org/{doi}")
        pdf_url = ""
        for link in item.get("link", []):
            content_type = link.get("content-type", "").lower()
            if "pdf" in content_type:
                pdf_url = link.get("URL", "")
                break

        # --- Comment (publisher) ---
        comment = item.get("publisher", "")

        records.append(
            PaperRecord(
                paper_id=doi,
                title=title,
                summary=summary,
                authors=authors,
                categories=categories,
                primary_category=primary_category,
                published=published,
                updated=updated,
                abs_url=abs_url,
                pdf_url=pdf_url,
                comment=comment,
            )
        )

    return records


def fetch_source_records(settings: Settings) -> list[PaperRecord]:
    """Gọi Crossref API, lưu raw response, parse thành records.

    1. Tạo params từ settings.source_query, settings.source_filter, settings.max_results.
    2. Gọi API với retry cho các status code như 429/503.
    3. Lưu raw response vào settings.paths.raw_api_response.
    4. Parse payload bằng parse_crossref_payload.
    5. Lưu records vào settings.paths.raw_records_json.
    """
    url = "https://api.crossref.org/works"
    params = {
        "query": settings.source_query,
        "filter": settings.source_filter,
        "rows": settings.max_results,
        "select": "DOI,title,abstract,author,subject,published,deposited,URL,link,publisher",
    }

    print(f"  Calling Crossref API: query='{settings.source_query}'")
    print(f"  Filter: {settings.source_filter}")

    payload: dict = {}
    max_attempts = 3
    for attempt in range(max_attempts):
        try:
            response = requests.get(url, params=params, timeout=30)
            if response.status_code in (429, 503):
                wait = 5 * (attempt + 1)
                print(f"  Rate limited (HTTP {response.status_code}), waiting {wait}s...")
                time.sleep(wait)
                continue
            response.raise_for_status()
            payload = response.json()
            break
        except requests.RequestException as e:
            if attempt == max_attempts - 1:
                raise RuntimeError(f"Failed to fetch Crossref API after {max_attempts} attempts: {e}") from e
            print(f"  Request error (attempt {attempt + 1}): {e}. Retrying...")
            time.sleep(3)

    # Lưu raw API response
    settings.paths.raw_api_response.parent.mkdir(parents=True, exist_ok=True)
    with open(settings.paths.raw_api_response, "w", encoding="utf-8") as f:
        json.dump(payload, f, ensure_ascii=False, indent=2)
    print(f"  Raw response saved → {settings.paths.raw_api_response}")

    # Parse thành PaperRecord
    records = parse_crossref_payload(payload)
    print(f"  Parsed {len(records)} valid records from API response")

    # Lưu raw records
    settings.paths.raw_records_json.parent.mkdir(parents=True, exist_ok=True)
    with open(settings.paths.raw_records_json, "w", encoding="utf-8") as f:
        json.dump([asdict(r) for r in records], f, ensure_ascii=False, indent=2)
    print(f"  Raw records saved → {settings.paths.raw_records_json}")

    return records


def load_raw_records(path: Path) -> list[PaperRecord]:
    """Đọc JSON snapshot và map thành list PaperRecord."""
    with open(path, "r", encoding="utf-8") as f:
        data = json.load(f)
    return [PaperRecord(**item) for item in data]
