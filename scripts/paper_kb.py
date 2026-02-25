#!/usr/bin/env python3
"""MinerU single-file conversion tool

Usage:
    python3 tools/paper_kb.py <file> [--kb knowledge-base] [--language en|ch] [--ocr] [--force]

On success, the last stdout line is:
    OUTPUT_DIR=<absolute_staging_path>

Staging layout (knowledge-base/_staging/<stem>/):
    full.md
    images/   (if any)

A sub-agent then reads full.md, writes summary.md, and moves the folder to
knowledge-base/papers/<canonical_title>/.
"""
from __future__ import annotations

import argparse
import os
import re
import shutil
import tempfile
import time
import zipfile
from pathlib import Path

import requests


PROJECT_ROOT = Path.cwd()
DEFAULT_KB = "knowledge-base"
API_BASE = "https://mineru.net/api/v4"
SUPPORTED_EXTS = {".pdf", ".doc", ".docx", ".ppt", ".pptx", ".png", ".jpg", ".jpeg", ".html"}
HTML_EXTS = {".html"}
TERMINAL_STATES = {"done", "failed"}


class MineruError(RuntimeError):
    pass


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def _load_key_from_dotenv(dotenv_path: Path, key_names: list[str]) -> str | None:
    if not dotenv_path.exists():
        return None
    content = dotenv_path.read_text(encoding="utf-8", errors="replace")
    patterns = [re.compile(rf"^\s*{re.escape(k)}\s*=\s*(.+?)\s*$") for k in key_names]
    for line in content.splitlines():
        if not line or line.strip().startswith("#"):
            continue
        for pat in patterns:
            m = pat.match(line)
            if m:
                v = m.group(1).strip()
                if len(v) >= 2 and v[0] == v[-1] and v[0] in ('"', "'"):
                    v = v[1:-1].strip()
                return v
    return None


def _sanitize_name(name: str) -> str:
    """Strip filesystem-illegal characters for use as a staging directory name."""
    s = name.replace("\x00", "")
    s = re.sub(r'[\\/:*?"<>|]', " ", s)
    s = s.replace("\xa0", " ")
    s = re.sub(r"\s+", " ", s).strip(" .")
    return (s or "untitled-paper")[:120]


def _pick_markdown(extract_root: Path) -> Path:
    mds = [p for p in extract_root.rglob("*.md") if p.is_file()]
    if not mds:
        raise MineruError("No markdown file found in zip archive")
    for p in mds:
        if p.name.lower() == "full.md":
            return p
    mds.sort(key=lambda p: p.stat().st_size, reverse=True)
    return mds[0]


# ---------------------------------------------------------------------------
# MinerU API
# ---------------------------------------------------------------------------

def _api_json(
    session: requests.Session,
    method: str,
    endpoint: str,
    *,
    json_payload: dict | None = None,
    timeout: int = 120,
) -> dict:
    url = f"{API_BASE}{endpoint}"
    resp = session.request(method=method, url=url, json=json_payload, timeout=timeout)
    try:
        resp.raise_for_status()
    except requests.HTTPError as exc:
        raise MineruError(f"{endpoint} HTTP {resp.status_code}: {resp.text[:300]}") from exc
    payload = resp.json()
    if int(payload.get("code", -1)) != 0:
        raise MineruError(f"{endpoint} failed: {payload.get('msg')}")
    data = payload.get("data")
    if not isinstance(data, dict):
        raise MineruError(f"{endpoint} returned unexpected data structure")
    return data


def _convert(
    src: Path,
    staging_dir: Path,
    *,
    session: requests.Session,
    language: str,
    is_ocr: bool,
    poll_interval: int,
    max_wait: int,
) -> None:
    """Upload a single file to MinerU, poll until done, and write full.md + images/ to staging_dir."""
    data_id = src.name  # single-file scenario; filename is a sufficient unique identifier

    # 1. Get upload URL
    print(f"[1/4] Requesting upload URL: {src.name}")
    is_html = src.suffix.lower() in HTML_EXTS
    if is_html:
        json_payload = {
            "model_version": "MinerU-HTML",
            "files": [{"name": src.name, "data_id": data_id}],
        }
    else:
        json_payload = {
            "enable_formula": True,
            "enable_table": True,
            "language": language,
            "files": [{"name": src.name, "is_ocr": is_ocr, "data_id": data_id}],
        }
    data = _api_json(session, "POST", "/file-urls/batch", json_payload=json_payload)
    batch_id = str(data.get("batch_id") or "")
    if not batch_id:
        raise MineruError("Missing batch_id in response")
    raw_urls = data.get("file_urls") or []
    if not raw_urls:
        raise MineruError("file_urls list is empty in response")
    upload_url = str(raw_urls[0])

    # 2. Upload file
    print(f"[2/4] Uploading file ({src.stat().st_size // 1024} KB)")
    file_bytes = src.read_bytes()
    try:
        resp = requests.put(upload_url, data=file_bytes, timeout=600)
    except requests.exceptions.SSLError:
        resp = requests.put(upload_url, data=file_bytes, timeout=600, verify=False)
    resp.raise_for_status()

    # 3. Poll for conversion result
    print(f"[3/4] Waiting for conversion (batch_id={batch_id}) ...")
    deadline = time.time() + max_wait
    result_row: dict = {}
    while True:
        poll_data = _api_json(session, "GET", f"/extract-results/batch/{batch_id}", timeout=120)
        for row in poll_data.get("extract_result") or []:
            if isinstance(row, dict) and str(row.get("data_id") or "") == data_id:
                result_row = row
        state = str(result_row.get("state", "")).strip().lower()
        if state in TERMINAL_STATES:
            break
        if time.time() > deadline:
            raise MineruError("Polling timed out")
        time.sleep(max(1, poll_interval))

    if str(result_row.get("state", "")).strip().lower() != "done":
        raise MineruError(f"Conversion failed: {result_row.get('err_msg') or 'unknown'}")

    # 4. Download zip, extract markdown + images
    zip_url = str(result_row.get("full_zip_url") or "")
    if not zip_url:
        raise MineruError("Missing full_zip_url in result")

    print("[4/4] Downloading and extracting result...")
    with tempfile.TemporaryDirectory(prefix="mineru_") as td:
        zip_path = Path(td) / "result.zip"
        dl = requests.get(zip_url, timeout=600)
        dl.raise_for_status()
        zip_path.write_bytes(dl.content)

        extract_root = Path(td) / "extract"
        extract_root.mkdir()
        with zipfile.ZipFile(zip_path) as zf:
            zf.extractall(extract_root)

        md_path = _pick_markdown(extract_root)
        md_text = md_path.read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
        if not md_text.endswith("\n"):
            md_text += "\n"

        staging_dir.mkdir(parents=True, exist_ok=True)
        (staging_dir / "full.md").write_text(md_text, encoding="utf-8")

        # Copy images/ directory if present (sibling of the markdown file)
        img_src = md_path.parent / "images"
        if img_src.exists() and img_src.is_dir():
            shutil.copytree(img_src, staging_dir / "images", dirs_exist_ok=True)
            print(f"  images: {len(list((staging_dir / 'images').iterdir()))} files")


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------

def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(
        prog="paper_kb.py",
        description="MinerU single-file converter: PDF/DOC/DOCX → knowledge-base/_staging/<stem>/full.md",
    )
    parser.add_argument("file", help="Path to the file to convert (absolute or relative to project root)")
    parser.add_argument("--kb", default=None, help=f"Knowledge base root directory (default: {DEFAULT_KB})")
    parser.add_argument("--api-key", default=None, help="MinerU API key")
    parser.add_argument("--language", default="en", choices=["ch", "en"], help="Parsing language (default: en)")
    parser.add_argument("--ocr", action="store_true", help="Enable OCR mode (for scanned documents)")
    parser.add_argument("--poll-interval", type=int, default=8, help="Polling interval in seconds (default: 8)")
    parser.add_argument("--max-wait", type=int, default=3600, help="Maximum wait time in seconds (default: 3600)")
    parser.add_argument("--force", action="store_true", help="Re-convert even if staging output already exists")
    args = parser.parse_args(argv)

    # Resolve file path
    src = Path(args.file)
    if not src.is_absolute():
        src = (PROJECT_ROOT / src).resolve()
    if not src.exists():
        raise SystemExit(f"File not found: {src}")
    if src.suffix.lower() not in SUPPORTED_EXTS:
        raise SystemExit(f"Unsupported format: {src.suffix} (supported: {', '.join(sorted(SUPPORTED_EXTS))})")

    # Resolve knowledge base path
    kb_root = Path(args.kb) if args.kb else (PROJECT_ROOT / DEFAULT_KB)
    if not kb_root.is_absolute():
        kb_root = (PROJECT_ROOT / kb_root).resolve()

    staging_dir = kb_root / "_staging" / _sanitize_name(src.stem)

    # Skip if already converted
    if not args.force and (staging_dir / "full.md").exists():
        print(f"Already exists, skipping (use --force to re-convert): {staging_dir}")
        print(f"OUTPUT_DIR={staging_dir}")
        return 0

    # Load API key
    api_key = (
        args.api_key
        or os.environ.get("MINERU_API_KEY")
        or _load_key_from_dotenv(PROJECT_ROOT / ".env", ["MINERU_API_KEY", "MineruAPIkey"])
    )
    if not api_key:
        raise SystemExit("Missing MinerU API key (set MINERU_API_KEY env var or add to .env)")

    session = requests.Session()
    session.headers["Authorization"] = f"Bearer {api_key}"

    _convert(
        src,
        staging_dir,
        session=session,
        language=args.language,
        is_ocr=args.ocr,
        poll_interval=args.poll_interval,
        max_wait=args.max_wait,
    )

    print(f"OUTPUT_DIR={staging_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(__import__("sys").argv[1:]))
