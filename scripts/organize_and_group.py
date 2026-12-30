#!/usr/bin/env python3
"""Classify raw product videos into author-category folders (preserving original titles),
optionally rank by single-video ad spend (JSON or exported Qianchuan/WeChat Shop CSV),
and generate valid same-author, same-category mashup combinations."""

from __future__ import annotations

import argparse
import csv
import itertools
import json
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

TITLE_KEYS = ("title", "name", "filename", "素材名称", "素材标题", "视频名称", "视频标题", "标题")
SPEND_KEYS = ("spend", "cost", "消耗", "总消耗", "消耗金额", "花费", "广告消耗")
CHANNEL_KEYS = ("channel", "platform", "渠道", "平台")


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


def parse_number(value) -> float | None:
    """Parse numeric spend strings like '¥12,345.67' or '3.2w' into float."""
    if value is None:
        return None
    if isinstance(value, (int, float)):
        return float(value)
    text = str(value).strip().replace(",", "").replace("¥", "").replace("￥", "").replace("元", "")
    if not text:
        return None
    multiplier = 1.0
    if text.endswith(("w", "W", "万")):
        multiplier = 10000.0
        text = text[:-1].strip()
    try:
        return float(text) * multiplier
    except ValueError:
        return None


def normalize_title_key(title: str) -> str:
    """Normalize a material title or filename stem for spend-table matching."""
    key = Path(title.strip()).stem if "." in title and title.lower().endswith(tuple(VIDEO_EXTS)) else title.strip()
    return key.strip()


def load_spend_map(spend_file: Path) -> dict[str, dict]:
    """Load spend metadata from JSON or CSV into {normalized_title: {'spend': float, 'channel': str}}."""
    if not spend_file.exists():
        print(f"Error: spend file not found: {spend_file}", file=sys.stderr)
        sys.exit(1)

    spend_map: dict[str, dict] = {}
    suffix = spend_file.suffix.lower()

    if suffix == ".json":
        data = json.loads(spend_file.read_text(encoding="utf-8-sig"))
        if isinstance(data, dict):
            # Support either {"items": [...]} or {"title": spend}
            if isinstance(data.get("items"), list):
                rows = data["items"]
            else:
                rows = [{"title": k, "spend": v} for k, v in data.items()]
        elif isinstance(data, list):
            rows = data
        else:
            rows = []

        for row in rows:
            if not isinstance(row, dict):
                continue
            title = next((row[k] for k in TITLE_KEYS if k in row and row[k]), None)
            spend_val = next((row[k] for k in SPEND_KEYS if k in row and row[k] is not None), None)
            channel = next((str(row[k]).strip() for k in CHANNEL_KEYS if k in row and row[k]), "")
            if title:
                key = normalize_title_key(str(title))
                spend = parse_number(spend_val)
                if spend is not None:
                    prev = spend_map.get(key)
                    if prev is None or spend > prev["spend"]:
                        spend_map[key] = {"spend": spend, "channel": channel}
    elif suffix == ".csv":
        with open(spend_file, "r", encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            headers = reader.fieldnames or []
            title_col = next((h for h in headers if any(k in h.lower() for k in TITLE_KEYS)), None)
            spend_col = next((h for h in headers if any(k in h.lower() for k in SPEND_KEYS)), None)
            channel_col = next((h for h in headers if any(k in h.lower() for k in CHANNEL_KEYS)), None)
            if not title_col or not spend_col:
                print(
                    f"Warning: could not auto-detect title/spend columns in {spend_file} (headers: {headers})",
                    file=sys.stderr,
                )
                return spend_map
            for row in reader:
                title = (row.get(title_col) or "").strip()
                spend = parse_number(row.get(spend_col))
                channel = (row.get(channel_col) or "").strip() if channel_col else ""
                if title and spend is not None:
                    key = normalize_title_key(title)
                    prev = spend_map.get(key)
                    if prev is None or spend > prev["spend"]:
                        spend_map[key] = {"spend": spend, "channel": channel}
    else:
        print(f"Error: unsupported spend file format '{suffix}' (use .json or .csv)", file=sys.stderr)
        sys.exit(1)

    return spend_map


def infer_channel(filepath: Path, fallback: str = "") -> str:
    """Infer ad channel from metadata or parent path names."""
    if fallback:
        return fallback
    full = str(filepath)
    if "千川" in full:
        return "千川"
    if "微信" in full or "小店" in full or "-微-" in filepath.stem:
        return "微信小店"
    return ""


def parse_author_and_category(filepath: Path) -> tuple[str, str]:
    """Infer (author, category) from filename and immediate parent folder name."""
    stem = filepath.stem
    parent = filepath.parent.name

    # Detect category
    category = "未分类品类"
    for cat in KNOWN_CATEGORIES:
        if cat in stem or cat in parent:
            category = CATEGORY_NORMALIZE.get(cat, cat)
            break

    # Detect author: pattern like "<date>-<author>-<category>..." or "<category><date>-<author>-..."
    author = "未知作者"
    parts = [p.strip() for p in re.split(r"[-_]+", stem) if p.strip()]
    candidates = []
    for p in parts:
        if re.fullmatch(r"\d{1,2}\.\d{1,2}.*", p):
            continue
        if p in {"微", "改", "优化"}:
            continue
        p_clean = re.sub(r"[\d（()）改优化\.]+$", "", p).strip()
        if not p_clean:
            continue
        if any(cat in p_clean for cat in KNOWN_CATEGORIES):
            continue
        candidates.append(p_clean)

    if candidates:
        author = candidates[0]
    else:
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
        description="Organize raw footage by author+category (keeping original titles), optionally rank by spend, and list valid combinations."
    )
    parser.add_argument("--src-dir", required=True, help="Root directory containing raw source videos")
    parser.add_argument("--out-dir", default="", help="Destination directory for classified folders (for copy/move)")
    parser.add_argument("--mode", choices=["report", "copy", "move"], default="report",
                        help="report: JSON only; copy: copy into author-category folders; move: move files")
    parser.add_argument("--group-size", type=int, default=2, choices=[2, 3, 4],
                        help="Number of videos per combination (default: 2 for A+B)")
    parser.add_argument("--max-combos-per-group", type=int, default=15,
                        help="Cap listed combinations per author-category bucket")
    parser.add_argument("--spend-file", default="",
                        help="Optional JSON or CSV file with per-video ad spend for descending priority sorting")
    parser.add_argument("--min-spend", type=float, default=None,
                        help="Optional minimum spend filter (applied only when explicitly specified)")
    parser.add_argument("--top-n", type=int, default=None,
                        help="Optional cap on top-N highest-spend videos per author-category bucket")
    args = parser.parse_args()

    src_root = Path(args.src_dir).resolve()
    if not src_root.exists():
        print(f"Error: source directory not found: {src_root}", file=sys.stderr)
        sys.exit(1)

    if args.mode in {"copy", "move"} and not args.out_dir:
        print("Error: --out-dir is required when --mode is copy or move", file=sys.stderr)
        sys.exit(1)

    spend_map = load_spend_map(Path(args.spend_file).resolve()) if args.spend_file else {}
    out_root = Path(args.out_dir).resolve() if args.out_dir else None
    buckets = defaultdict(list)

    for path in sorted(src_root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in VIDEO_EXTS:
            continue
        if path.name.startswith("."):
            continue

        spend_info = spend_map.get(normalize_title_key(path.stem))
        spend = spend_info["spend"] if spend_info else None
        if args.min_spend is not None and (spend is None or spend < args.min_spend):
            continue

        author, category = parse_author_and_category(path)
        bucket_key = sanitize_folder_name(f"{author}-{category}")

        buckets[bucket_key].append({
            "title": path.stem,
            "filename": path.name,
            "author": author,
            "category": category,
            "channel": infer_channel(path, spend_info["channel"] if spend_info else ""),
            "spend": spend,
            "src_path": path,
        })

    manifest = {
        "src_dir": str(src_root),
        "out_dir": str(out_root) if out_root else None,
        "mode": args.mode,
        "group_size": args.group_size,
        "spend_file": str(Path(args.spend_file).resolve()) if args.spend_file else None,
        "buckets": {},
    }

    for key, raw_items in sorted(buckets.items()):
        # Sort by spend descending (known spend first, then alphabetical by title)
        raw_items.sort(key=lambda x: (x["spend"] is None, -(x["spend"] or 0.0), x["title"]))
        if args.top_n is not None and args.top_n > 0:
            raw_items = raw_items[:args.top_n]

        items = []
        for item in raw_items:
            path = item["src_path"]
            final_path = path
            if args.mode in {"copy", "move"} and out_root is not None:
                dest_dir = out_root / key
                dest_dir.mkdir(parents=True, exist_ok=True)
                dest_file = dest_dir / path.name
                if dest_file.resolve() != path.resolve():
                    if args.mode == "copy":
                        if not dest_file.exists():
                            shutil.copy2(path, dest_file)
                    else:
                        shutil.move(str(path), str(dest_file))
                final_path = dest_file

            items.append({
                "title": item["title"],
                "filename": item["filename"],
                "author": item["author"],
                "category": item["category"],
                "channel": item["channel"],
                "spend": item["spend"],
                "path": str(final_path),
            })

        combos = []
        if len(items) >= args.group_size:
            all_combos = list(itertools.combinations(items, args.group_size))
            if spend_map:
                all_combos.sort(
                    key=lambda group: (
                        sum(1 for c in group if c["spend"] is None),
                        -sum(c["spend"] or 0.0 for c in group),
                    )
                )
            for combo in all_combos[:args.max_combos_per_group]:
                entry = {"titles": [c["title"] for c in combo]}
                if spend_map:
                    spends = [c["spend"] for c in combo if c["spend"] is not None]
                    entry["combined_spend"] = round(sum(spends), 2) if spends else None
                combos.append(entry)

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
