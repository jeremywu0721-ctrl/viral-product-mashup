#!/usr/bin/env python3
"""Classify raw product videos into author-category folders (preserving original titles)
and generate valid same-author, same-category mashup combinations."""

import argparse
import itertools
import json
import os
import re
import shutil
import sys
from collections import defaultdict
from pathlib import Path

VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".m4v"}

# Common product categories; extend as needed
KNOWN_CATEGORIES = [
    "中焦贴", "八髎贴", "足贴", "晚安枕", "颈椎贴", "暖宫贴", "艾灸贴", "茯苓饮", "中焦", "八髎"
]

CATEGORY_NORMALIZE = {
    "中焦": "中焦贴",
    "八髎": "八髎贴",
}


WIN_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def configure_stdio():
    """Ensure UTF-8 output on Windows consoles (avoids GBK/cp936 UnicodeEncodeError)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def sanitize_folder_name(name: str) -> str:
    """Make folder names safe across Windows, macOS, and Linux."""
    cleaned = WIN_INVALID_CHARS.sub("_", name).strip().rstrip(". ")
    return cleaned or "未分类"


def parse_author_and_category(filepath: Path) -> tuple[str, str]:
    """Infer (author, category) from filename and immediate parent folder name."""
    stem = filepath.stem
    parent = filepath.parent.name

    # Remove leading date tokens like 12.25- or 8.06- or 11.20-微-
    cleaned = re.sub(r"^\d{1,2}\.\d{1,2}(?:ai开头\+)?(?:\d{1,2}\.\d{1,2})?[-_ ]*", "", stem)
    cleaned = re.sub(r"^微[-_ ]*", "", cleaned)

    # Detect category
    category = "未分类品类"
    for cat in KNOWN_CATEGORIES:
        if cat in stem or cat in parent:
            category = CATEGORY_NORMALIZE.get(cat, cat)
            break

    # Detect author: pattern like "<date>-<author>-<category>..." or "<category><date>-<author>-..."
    author = "未知作者"
    parts = [p.strip() for p in re.split(r"[-_]+", stem) if p.strip()]
    # Filter out date-like tokens, channel tags ("微"), and pure numbers
    candidates = []
    for p in parts:
        if re.fullmatch(r"\d{1,2}\.\d{1,2}.*", p):
            continue
        if p in {"微", "改", "优化"}:
            continue
        # Strip trailing digits/parentheses
        p_clean = re.sub(r"[\d（()）改优化\.]+$", "", p).strip()
        if not p_clean:
            continue
        if any(cat in p_clean for cat in KNOWN_CATEGORIES):
            continue
        candidates.append(p_clean)

    if candidates:
        author = candidates[0]
    else:
        # Fallback: try extracting Chinese author name from parent folder (e.g. "12.28青菀中焦贴")
        p_strip = re.sub(r"^\d{1,2}\.\d{1,2}", "", parent)
        for cat in KNOWN_CATEGORIES:
            p_strip = p_strip.replace(cat, "")
        p_strip = p_strip.strip("-_ （()）")
        if p_strip:
            author = p_strip

    return author, category


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Organize raw footage by author+category (keeping original titles) and list valid combinations."
    )
    parser.add_argument("--src-dir", required=True, help="Root directory containing raw source videos")
    parser.add_argument("--out-dir", default="", help="Destination directory for classified folders (for copy/move)")
    parser.add_argument("--mode", choices=["report", "copy", "move"], default="report",
                        help="report: JSON only; copy: copy into author-category folders; move: move files")
    parser.add_argument("--group-size", type=int, default=2, choices=[2, 3, 4],
                        help="Number of videos per combination (default: 2 for A+B)")
    parser.add_argument("--max-combos-per-group", type=int, default=15,
                        help="Cap listed combinations per author-category bucket")
    args = parser.parse_args()

    src_root = Path(args.src_dir).resolve()
    if not src_root.exists():
        print(f"Error: source directory not found: {src_root}", file=sys.stderr)
        sys.exit(1)

    if args.mode in {"copy", "move"} and not args.out_dir:
        print("Error: --out-dir is required when --mode is copy or move", file=sys.stderr)
        sys.exit(1)

    out_root = Path(args.out_dir).resolve() if args.out_dir else None
    buckets = defaultdict(list)

    for path in sorted(src_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTS:
            continue
        if path.name.startswith("."):
            continue
        author, category = parse_author_and_category(path)
        bucket_key = sanitize_folder_name(f"{author}-{category}")

        final_path = path
        if args.mode in {"copy", "move"} and out_root is not None:
            dest_dir = out_root / bucket_key
            dest_dir.mkdir(parents=True, exist_ok=True)
            # Strictly preserve original filename
            dest_file = dest_dir / path.name
            if dest_file.resolve() != path.resolve():
                if args.mode == "copy":
                    if not dest_file.exists():
                        shutil.copy2(path, dest_file)
                else:
                    shutil.move(str(path), str(dest_file))
            final_path = dest_file

        buckets[bucket_key].append({
            "title": path.stem,
            "filename": path.name,
            "author": author,
            "category": category,
            "path": str(final_path),
        })

    manifest = {
        "src_dir": str(src_root),
        "out_dir": str(out_root) if out_root else None,
        "mode": args.mode,
        "group_size": args.group_size,
        "buckets": {},
    }

    for key, items in sorted(buckets.items()):
        combos = []
        if len(items) >= args.group_size:
            for combo in itertools.islice(itertools.combinations(items, args.group_size), args.max_combos_per_group):
                combos.append([c["title"] for c in combo])
        manifest["buckets"][key] = {
            "count": len(items),
            "files": items,
            "valid_combinations": combos,
        }

    if out_root is not None:
        out_root.mkdir(parents=True, exist_ok=True)
        manifest_path = out_root / "grouping_manifest.json"
        with open(manifest_path, "w", encoding="utf-8") as f:
            json.dump(manifest, f, ensure_ascii=False, indent=2)
        manifest["manifest_file"] = str(manifest_path)

    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
