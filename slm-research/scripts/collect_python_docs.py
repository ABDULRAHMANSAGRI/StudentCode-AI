#!/usr/bin/env python3
"""
Inventory and extract a local Python HTML documentation archive.

- Never modifies or deletes source HTML.
- Writes extracted text, inventory CSV/JSON, and a summary report to separate folders.
- Uses only the Python standard library.
"""
from __future__ import annotations

import csv
import hashlib
import json
import re
from collections import Counter, defaultdict
from datetime import datetime, timezone
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin

PROJECT = Path(r"D:\private_performance_slm")
ARCHIVE_ROOT = PROJECT / "data" / "source_docs" / "python314" / "full_html_archive" / "python-3.14-docs-html"
OUTPUT_ROOT = PROJECT / "data" / "source_docs" / "python314" / "inventory"
TEXT_ROOT = OUTPUT_ROOT / "extracted_text"
CSV_PATH = OUTPUT_ROOT / "python_docs_inventory.csv"
JSON_PATH = OUTPUT_ROOT / "python_docs_inventory.json"
REPORT_PATH = OUTPUT_ROOT / "collection_report.txt"
BASE_URL = "https://docs.python.org/3.14/"

SKIP_TEXT_TAGS = {"script", "style", "noscript", "svg"}
BLOCK_TAGS = {
    "address", "article", "aside", "blockquote", "br", "dd", "div", "dl",
    "dt", "fieldset", "figcaption", "figure", "footer", "form", "h1", "h2",
    "h3", "h4", "h5", "h6", "header", "hr", "li", "main", "nav", "ol",
    "p", "pre", "section", "table", "tbody", "td", "th", "thead", "tr", "ul"
}

class DocParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title_parts = []
        self.text_parts = []
        self.in_title = False
        self.skip_depth = 0
        self.skip_tags = []
        self.canonical = ""
        self.description = ""

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "title":
            self.in_title = True
        if tag == "link" and attrs.get("rel", "").lower() == "canonical":
            self.canonical = attrs.get("href", "")
        if tag == "meta" and attrs.get("name", "").lower() == "description":
            self.description = attrs.get("content", "")
        if tag in SKIP_TEXT_TAGS:
            self.skip_depth += 1
            self.skip_tags.append(tag)
        elif not self.skip_depth and tag in BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_endtag(self, tag):
        if tag == "title":
            self.in_title = False
        if self.skip_depth and tag in self.skip_tags:
            # HTML docs are well-formed enough for this simple stack.
            idx = len(self.skip_tags) - 1 - self.skip_tags[::-1].index(tag)
            self.skip_tags = self.skip_tags[:idx]
            self.skip_depth = len(self.skip_tags)
        if not self.skip_depth and tag in BLOCK_TAGS:
            self.text_parts.append("\n")

    def handle_data(self, data):
        if self.in_title:
            self.title_parts.append(data)
        if not self.skip_depth:
            self.text_parts.append(data)

def normalize_text(parts):
    raw = "".join(parts).replace("\xa0", " ")
    lines = [re.sub(r"[ \t\f\v]+", " ", line).strip() for line in raw.splitlines()]
    out = []
    blank = False
    for line in lines:
        if not line:
            if out and not blank:
                out.append("")
            blank = True
        else:
            out.append(line)
            blank = False
    return "\n".join(out).strip() + "\n"

def sha256_file(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def main():
    if not ARCHIVE_ROOT.exists():
        raise SystemExit(f"Archive root not found: {ARCHIVE_ROOT}")

    html_files = sorted(p for p in ARCHIVE_ROOT.rglob("*.html") if p.is_file())
    if not html_files:
        raise SystemExit(f"No HTML files found under: {ARCHIVE_ROOT}")

    OUTPUT_ROOT.mkdir(parents=True, exist_ok=True)
    TEXT_ROOT.mkdir(parents=True, exist_ok=True)

    rows = []
    hash_to_paths = defaultdict(list)
    section_counts = Counter()
    failed = []
    empty_text = []
    total_source_bytes = 0
    total_text_bytes = 0

    for i, path in enumerate(html_files, 1):
        rel = path.relative_to(ARCHIVE_ROOT)
        rel_posix = rel.as_posix()
        raw_bytes = path.stat().st_size
        total_source_bytes += raw_bytes
        file_hash = sha256_file(path)
        hash_to_paths[file_hash].append(rel_posix)

        try:
            html = path.read_text(encoding="utf-8", errors="replace")
            parser = DocParser()
            parser.feed(html)
            parser.close()
            extracted = normalize_text(parser.text_parts)
            title = re.sub(r"\s+", " ", "".join(parser.title_parts)).strip()
            if not extracted.strip():
                empty_text.append(rel_posix)

            text_path = (TEXT_ROOT / rel).with_suffix(".txt")
            text_path.parent.mkdir(parents=True, exist_ok=True)
            text_path.write_text(extracted, encoding="utf-8", newline="\n")
            text_bytes = text_path.stat().st_size
            total_text_bytes += text_bytes

            # Preserve a canonical URL if supplied by the page; otherwise derive
            # from the official docs base URL and the page's relative path.
            canonical = parser.canonical.strip()
            if canonical and not canonical.startswith(("http://", "https://")):
                canonical = urljoin(BASE_URL, canonical)
            if not canonical:
                canonical = urljoin(BASE_URL, rel_posix)

            first_dir = rel.parts[0] if len(rel.parts) > 1 else "(root)"
            section_counts[first_dir] += 1
            rows.append({
                "relative_path": rel_posix,
                "title": title,
                "canonical_url": canonical,
                "description": re.sub(r"\s+", " ", parser.description).strip(),
                "source_sha256": file_hash,
                "source_bytes": raw_bytes,
                "extracted_text_path": str(text_path.relative_to(PROJECT)),
                "extracted_text_bytes": text_bytes,
                "extracted_characters": len(extracted),
                "empty_extraction": not bool(extracted.strip()),
                "status": "extracted",
            })
        except Exception as e:
            failed.append({"relative_path": rel_posix, "error": repr(e)})
            rows.append({
                "relative_path": rel_posix,
                "title": "",
                "canonical_url": urljoin(BASE_URL, rel_posix),
                "description": "",
                "source_sha256": file_hash,
                "source_bytes": raw_bytes,
                "extracted_text_path": "",
                "extracted_text_bytes": 0,
                "extracted_characters": 0,
                "empty_extraction": True,
                "status": f"failed: {type(e).__name__}",
            })

        if i % 500 == 0:
            print(f"Processed {i:,}/{len(html_files):,} HTML files...")

    fieldnames = list(rows[0].keys())
    with CSV_PATH.open("w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)

    duplicate_groups = [
        {"sha256": h, "paths": paths}
        for h, paths in hash_to_paths.items() if len(paths) > 1
    ]
    payload = {
        "generated_at_utc": datetime.now(timezone.utc).isoformat(),
        "archive_root": str(ARCHIVE_ROOT),
        "base_url": BASE_URL,
        "html_file_count": len(html_files),
        "extracted_count": sum(r["status"] == "extracted" for r in rows),
        "failed_count": len(failed),
        "empty_extraction_count": len(empty_text),
        "duplicate_content_groups": duplicate_groups,
        "failed_files": failed,
        "empty_extraction_files": empty_text,
        "section_counts": dict(sorted(section_counts.items())),
        "source_bytes_total": total_source_bytes,
        "extracted_text_bytes_total": total_text_bytes,
        "inventory_csv": str(CSV_PATH),
        "inventory_json": str(JSON_PATH),
        "text_output_root": str(TEXT_ROOT),
        "records": rows,
    }
    JSON_PATH.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    report_lines = [
        "PYTHON DOCUMENTATION COLLECTION REPORT",
        f"Generated UTC: {payload['generated_at_utc']}",
        f"Archive root: {ARCHIVE_ROOT}",
        f"HTML files found: {len(html_files)}",
        f"Successfully extracted: {payload['extracted_count']}",
        f"Extraction failures: {len(failed)}",
        f"Empty text extractions: {len(empty_text)}",
        f"Duplicate-content groups (identical HTML SHA-256): {len(duplicate_groups)}",
        f"Source size (MB): {total_source_bytes / (1024*1024):.2f}",
        f"Extracted text size (MB): {total_text_bytes / (1024*1024):.2f}",
        "",
        "HTML pages by top-level section:",
    ]
    report_lines += [f"  {k}: {v}" for k, v in sorted(section_counts.items())]
    report_lines += ["", f"CSV inventory: {CSV_PATH}", f"JSON inventory: {JSON_PATH}", f"Extracted text: {TEXT_ROOT}"]
    if failed:
        report_lines += ["", "FAILED FILES:"] + [f"  {x['relative_path']}: {x['error']}" for x in failed]
    if empty_text:
        report_lines += ["", "EMPTY EXTRACTIONS:"] + [f"  {x}" for x in empty_text]
    if duplicate_groups:
        report_lines += ["", "IDENTICAL HTML CONTENT GROUPS:"] + [
            "  " + " | ".join(g["paths"]) for g in duplicate_groups
        ]
    REPORT_PATH.write_text("\n".join(report_lines) + "\n", encoding="utf-8")

    print("\n" + "\n".join(report_lines))
    print("\nOriginal HTML files were not modified.")
    print("No candidate dataset or manifest files were modified.")

if __name__ == "__main__":
    main()
