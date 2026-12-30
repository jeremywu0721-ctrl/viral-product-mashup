#!/usr/bin/env python3
"""Probe source videos, detect scene cuts and speech silence pauses, and build 1s contact sheets.
Zero external ML dependencies: uses Python stdlib + ffmpeg/ffprobe only."""

from __future__ import annotations

import argparse
import json
import math
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path


def configure_stdio():
    """Ensure UTF-8 output on Windows consoles (avoids GBK/cp936 UnicodeEncodeError)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def resolve_bin(name: str) -> str:
    """Locate ffmpeg/ffprobe across Windows, macOS, and Linux."""
    found = shutil.which(name)
    if found:
        return found
    candidates = []
    if os.name == "nt":
        exe = f"{name}.exe"
        local_app = os.environ.get("LOCALAPPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        candidates = [
            os.path.join(local_app, "Microsoft", "WinGet", "Links", exe),
            os.path.join(r"C:\ffmpeg\bin", exe),
            os.path.join(program_files, "ffmpeg", "bin", exe),
        ]
    else:
        candidates = [
            f"/opt/homebrew/bin/{name}",
            f"/usr/local/bin/{name}",
            f"/usr/bin/{name}",
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    hint = "winget install Gyan.FFmpeg" if os.name == "nt" else "brew install ffmpeg"
    raise FileNotFoundError(f"'{name}' not found in PATH. Please install ffmpeg (e.g. `{hint}`).")


def run_cmd(cmd):
    if cmd and cmd[0] in {"ffmpeg", "ffprobe"}:
        cmd = [resolve_bin(cmd[0]), *cmd[1:]]
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return proc.returncode, proc.stdout, proc.stderr


def probe_video(path: str) -> dict:
    cmd = [
        "ffprobe", "-v", "error",
        "-show_format", "-show_streams",
        "-of", "json", path,
    ]
    code, out, err = run_cmd(cmd)
    if code != 0:
        raise RuntimeError(f"ffprobe failed for {path}: {err.strip()}")
    data = json.loads(out)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)

    fps = 30.0
    if v_stream and v_stream.get("r_frame_rate"):
        num, den = v_stream["r_frame_rate"].split("/")
        if float(den) > 0:
            fps = round(float(num) / float(den), 3)

    return {
        "path": os.path.abspath(path),
        "title": Path(path).stem,
        "filename": os.path.basename(path),
        "duration": round(duration, 3),
        "width": int(v_stream.get("width", 0)) if v_stream else 0,
        "height": int(v_stream.get("height", 0)) if v_stream else 0,
        "fps": fps,
        "has_audio": a_stream is not None,
        "audio_sample_rate": int(a_stream.get("sample_rate", 0)) if a_stream and a_stream.get("sample_rate") else 0,
    }


def detect_scenes(path: str, threshold: float = 0.30) -> list:
    cmd = [
        "ffmpeg", "-hide_banner", "-i", path,
        "-vf", f"select='gt(scene,{threshold})',showinfo",
        "-f", "null", "-",
    ]
    _, _, err = run_cmd(cmd)
    times = [0.0]
    for match in re.finditer(r"pts_time:([0-9]+\.?[0-9]*)", err):
        t = round(float(match.group(1)), 2)
        if t - times[-1] >= 0.4:
            times.append(t)
    return times


def detect_silences(path: str, noise_db: str = "-30dB", min_dur: float = 0.25) -> list:
    """Find natural speech pauses so cuts never slice mid-sentence."""
    cmd = [
        "ffmpeg", "-hide_banner", "-i", path,
        "-af", f"silencedetect=noise={noise_db}:d={min_dur}",
        "-f", "null", "-",
    ]
    _, _, err = run_cmd(cmd)
    pauses = []
    cur_start = None
    for line in err.splitlines():
        m_start = re.search(r"silence_start:\s*([0-9.]+)", line)
        if m_start:
            cur_start = round(float(m_start.group(1)), 2)
            continue
        m_end = re.search(r"silence_end:\s*([0-9.]+)", line)
        if m_end and cur_start is not None:
            end_t = round(float(m_end.group(1)), 2)
            mid_t = round((cur_start + end_t) / 2.0, 2)
            pauses.append({"start": cur_start, "end": end_t, "midpoint": mid_t})
            cur_start = None
    return pauses


def build_contact_sheet(path: str, duration: float, out_jpg: str, interval: float = 1.0, max_frames: int = 36):
    if duration <= 0:
        return
    eff_interval = max(interval, duration / max_frames)
    num_frames = min(max_frames, max(4, int(math.ceil(duration / eff_interval))))
    cols = 6
    rows = int(math.ceil(num_frames / cols))

    font_opt = ""
    if os.name == "nt":
        win_dir = os.environ.get("WINDIR", r"C:\Windows")
        for font_name in ("arial.ttf", "consola.ttf", "msyh.ttc"):
            candidate = os.path.join(win_dir, "Fonts", font_name)
            if os.path.isfile(candidate):
                escaped = candidate.replace("\\", "/").replace(":", r"\:")
                font_opt = f"fontfile='{escaped}':"
                break

    vf = (
        f"fps=1/{eff_interval:.4f},"
        f"scale=270:480:force_original_aspect_ratio=decrease,"
        f"pad=270:480:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"drawtext={font_opt}text='%{{pts\\:hms}}':x=8:y=8:fontsize=22:fontcolor=yellow:box=1:boxcolor=black@0.7,"
        f"tile={cols}x{rows}"
    )
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", path, "-vf", vf, "-frames:v", "1", "-q:v", "3", out_jpg,
    ]
    code, _, _ = run_cmd(cmd)
    if code != 0:
        vf_fallback = (
            f"fps=1/{eff_interval:.4f},"
            f"scale=270:480:force_original_aspect_ratio=decrease,"
            f"pad=270:480:(ow-iw)/2:(oh-ih)/2:color=black,"
            f"tile={cols}x{rows}"
        )
        run_cmd([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-i", path, "-vf", vf_fallback, "-frames:v", "1", "-q:v", "3", out_jpg,
        ])


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Probe videos, detect scene cuts & silence pauses, and extract 1s contact sheets."
    )
    parser.add_argument("--inputs", nargs="+", required=True, help="Input video file paths (2 to 4 files)")
    parser.add_argument("--out-dir", required=True, help="Directory to save probe JSON and contact sheets")
    parser.add_argument("--scene-threshold", type=float, default=0.30, help="Scene change threshold (default 0.30)")
    parser.add_argument("--silence-db", default="-30dB", help="Silence threshold in dB (default -30dB)")
    parser.add_argument("--interval", type=float, default=1.0, help="Seconds per thumbnail frame (default 1.0)")
    args = parser.parse_args()

    out_dir = Path(args.out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    summary = []
    for idx, inp in enumerate(args.inputs, start=1):
        if not os.path.exists(inp):
            print(f"Error: file not found: {inp}", file=sys.stderr)
            sys.exit(1)
        info = probe_video(inp)
        info["scene_cuts"] = detect_scenes(inp, args.scene_threshold)
        info["silence_pauses"] = detect_silences(inp, args.silence_db) if info["has_audio"] else []
        sheet_path = str(out_dir / f"contact_{idx}.jpg")
        build_contact_sheet(inp, info["duration"], sheet_path, interval=args.interval)
        info["contact_sheet"] = os.path.abspath(sheet_path)
        summary.append(info)

    summary_path = out_dir / "probe_summary.json"
    with open(summary_path, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)

    print(json.dumps({"summary_file": str(summary_path.resolve()), "videos": summary}, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
