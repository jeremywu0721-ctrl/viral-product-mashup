#!/usr/bin/env python3
"""Render a linear 2-to-4 segment 9:16 vertical product mashup from plan.json.
Features:
- Zero extra ML dependencies (Python stdlib + ffmpeg/ffprobe only)
- Normalizes mixed resolutions/fps to 1080x1920 30fps without cropping bottom disclaimers
- Vocal-focused audio cleanup + unified BGM (with ducking) + transition SFX at cut boundaries
- Standard output naming: 日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4
- No deduplication passes
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

WIN_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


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


def sanitize_filename(name: str) -> str:
    """Ensure generated filename is valid on Windows, macOS, and Linux."""
    cleaned = WIN_INVALID_CHARS.sub("_", name).strip().rstrip(". ")
    return cleaned or "mashup_output"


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
    if proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc.stdout, proc.stderr


def has_audio_stream(path: str) -> bool:
    proc = subprocess.run(
        [
            resolve_bin("ffprobe"), "-v", "error", "-select_streams", "a",
            "-show_entries", "stream=codec_type", "-of", "csv=p=0", path,
        ],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return "audio" in proc.stdout


def probe_duration(path: str) -> float:
    out, _ = run_cmd([
        "ffprobe", "-v", "error", "-show_entries", "format=duration",
        "-of", "csv=p=0", path,
    ])
    return float(out.strip() or 0.0)


def resolve_output_path(plan: dict) -> str:
    """Build exact filename: 日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4"""
    if plan.get("output"):
        return os.path.abspath(plan["output"])
    out_dir = Path(plan.get("output_dir", ".")).resolve()
    date_str = str(plan.get("date", "01.01")).strip()
    editor = str(plan.get("editor", "余甘")).strip()
    category = str(plan.get("category", "产品")).strip()
    index = str(plan.get("index", 1)).strip()
    titles = [Path(c["source"]).stem for c in plan["clips"]]
    joined = "+".join(titles)
    filename = sanitize_filename(f"{date_str}-{editor}-{category}{index}（{joined}）.mp4")
    return str(out_dir / filename)


def render_normalized_segment(clip: dict, out_path: str, width: int, height: int, fps: int, vocal_mode: str):
    src = clip["source"]
    start = float(clip["start"])
    end = float(clip["end"])
    dur = max(0.2, end - start)

    # Aspect-preserving fit/fill to 1080x1920 without cropping bottom compliance text
    vf = (
        f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
        f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2:color=black,"
        f"fps={fps},format=yuv420p,setsar=1"
    )

    vocal_src = clip.get("vocal_source")
    use_external_vocal = bool(vocal_src and os.path.exists(vocal_src))
    src_has_audio = has_audio_stream(src)

    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", src,
    ]

    if use_external_vocal:
        cmd += ["-ss", f"{start:.3f}", "-t", f"{dur:.3f}", "-i", vocal_src]
        af = "aresample=48000,aformat=channel_layouts=stereo,dynaudnorm=f=150:g=15"
        cmd += [
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", vf, "-af", af,
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest", out_path,
        ]
    elif src_has_audio:
        if vocal_mode == "clean_voice":
            # Focus on human vocal band and suppress light background noise/music
            af = (
                "highpass=f=120,lowpass=f=4800,"
                "afftdn=nf=-25,"
                "acompressor=threshold=-20dB:ratio=3:attack=10:release=120,"
                "aresample=48000,aformat=channel_layouts=stereo"
            )
        else:
            af = "aresample=48000,aformat=channel_layouts=stereo"
        cmd += [
            "-vf", vf, "-af", af,
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            out_path,
        ]
    else:
        cmd += [
            "-f", "lavfi", "-t", f"{dur:.3f}", "-i", "anullsrc=channel_layout=stereo:sample_rate=48000",
            "-map", "0:v:0", "-map", "1:a:0",
            "-vf", vf,
            "-c:v", "libx264", "-preset", "fast", "-crf", "17",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            "-shortest", out_path,
        ]

    run_cmd(cmd)


def stitch_with_transitions(seg_paths: list, seg_durs: list, out_path: str, transition: str, trans_dur: float):
    """Stitch normalized segments with optional short xfade + acrossfade transitions."""
    n = len(seg_paths)
    if n == 1:
        run_cmd(["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", seg_paths[0], "-c", "copy", out_path])
        return []

    cut_points = []
    if transition == "none" or trans_dur <= 0:
        concat_file = out_path + ".concat.txt"
        with open(concat_file, "w", encoding="utf-8", newline="\n") as f:
            for sp in seg_paths:
                posix_sp = Path(sp).resolve().as_posix().replace("'", r"'\''")
                f.write(f"file '{posix_sp}'\n")
        run_cmd([
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "concat", "-safe", "0", "-i", concat_file,
            "-c", "copy", out_path,
        ])
        acc = 0.0
        for d in seg_durs[:-1]:
            acc += d
            cut_points.append(round(acc, 3))
        return cut_points

    cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error"]
    for sp in seg_paths:
        cmd += ["-i", sp]

    v_filters = []
    a_filters = []
    cur_v = "[0:v]"
    cur_a = "[0:a]"
    elapsed = seg_durs[0]

    for i in range(1, n):
        td = min(trans_dur, seg_durs[i - 1] * 0.3, seg_durs[i] * 0.3)
        offset = max(0.0, elapsed - td)
        cut_points.append(round(offset, 3))
        next_v = f"[v{i}]" if i < n - 1 else "[vout]"
        next_a = f"[a{i}]" if i < n - 1 else "[aout]"
        v_filters.append(f"{cur_v}[{i}:v]xfade=transition={transition}:duration={td:.3f}:offset={offset:.3f}{next_v}")
        a_filters.append(f"{cur_a}[{i}:a]acrossfade=d={td:.3f}:c1=tri:c2=tri{next_a}")
        cur_v = next_v
        cur_a = next_a
        elapsed = offset + seg_durs[i]

    fc = ";".join(v_filters + a_filters)
    cmd += [
        "-filter_complex", fc,
        "-map", "[vout]", "-map", "[aout]",
        "-c:v", "libx264", "-preset", "fast", "-crf", "17", "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
        out_path,
    ]
    run_cmd(cmd)
    return cut_points


def build_qa_sheet(video_path: str, qa_sheet_path: str):
    dur = max(1.0, probe_duration(video_path))
    interval = max(0.2, dur / 6.0)
    vf = f"fps=1/{interval:.4f},scale=270:480,tile=3x2"
    run_cmd([
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", video_path, "-vf", vf, "-frames:v", "1", "-q:v", "3", qa_sheet_path,
    ])


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(description="Render linear 9:16 viral product mashup from plan.json")
    parser.add_argument("--plan", required=True, help="Path to plan.json")
    parser.add_argument("--qa-sheet", default="", help="Optional path to save 6-frame QA contact sheet")
    args = parser.parse_args()

    with open(args.plan, "r", encoding="utf-8") as f:
        plan = json.load(f)

    clips = plan.get("clips", [])
    if not (2 <= len(clips) <= 4):
        raise ValueError("plan.json must contain 2 to 4 clips for linear mashup")

    width = int(plan.get("width", 1080))
    height = int(plan.get("height", 1920))
    fps = int(plan.get("fps", 30))
    transition = str(plan.get("transition", "fade"))
    trans_dur = float(plan.get("transition_duration", 0.25))
    vocal_mode = str(plan.get("vocal_mode", "clean_voice"))

    output_path = resolve_output_path(plan)
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(prefix="viral_mashup_") as tmpdir:
        seg_paths = []
        seg_durs = []
        for idx, clip in enumerate(clips):
            sp = os.path.join(tmpdir, f"seg_{idx:02d}.mp4")
            render_normalized_segment(clip, sp, width, height, fps, vocal_mode)
            seg_paths.append(sp)
            seg_durs.append(probe_duration(sp))

        stitched_path = os.path.join(tmpdir, "stitched.mp4")
        cut_points = stitch_with_transitions(seg_paths, seg_durs, stitched_path, transition, trans_dur)
        total_dur = probe_duration(stitched_path)

        bgm = plan.get("bgm")
        sfx = plan.get("transition_sfx")
        has_bgm = bool(bgm and bgm.get("source") and os.path.exists(bgm["source"]))
        has_sfx = bool(sfx and sfx.get("source") and os.path.exists(sfx["source"]) and cut_points)

        cmd = ["ffmpeg", "-y", "-hide_banner", "-loglevel", "error", "-i", stitched_path]
        input_idx = 1
        filter_parts = ["[0:a]aresample=48000,aformat=channel_layouts=stereo[voice_base]"]
        mix_inputs = []

        if has_bgm:
            bgm_vol = float(bgm.get("volume", 0.16))
            bgm_start = float(bgm.get("start", 0.0))
            fade_st = max(0.0, total_dur - 1.2)
            cmd += ["-stream_loop", "-1", "-ss", f"{bgm_start:.3f}", "-t", f"{total_dur:.3f}", "-i", bgm["source"]]
            filter_parts.append(
                f"[{input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                f"volume={bgm_vol:.3f},afade=t=out:st={fade_st:.2f}:d=1.2[bgm_raw]"
            )
            if bgm.get("duck_under_voice", True):
                filter_parts.append("[voice_base]asplit=2[v_main][v_sc]")
                filter_parts.append(
                    "[bgm_raw][v_sc]sidechaincompress=threshold=0.04:ratio=6:attack=35:release=280[bgm_ready]"
                )
                mix_inputs += ["[v_main]", "[bgm_ready]"]
            else:
                mix_inputs += ["[voice_base]", "[bgm_raw]"]
            input_idx += 1
        else:
            mix_inputs.append("[voice_base]")

        if has_sfx:
            sfx_vol = float(sfx.get("volume", 0.45))
            for c_idx, cp in enumerate(cut_points):
                delay_ms = max(0, int(round((cp - 0.05) * 1000)))
                cmd += ["-i", sfx["source"]]
                lbl = f"[sfx_{c_idx}]"
                filter_parts.append(
                    f"[{input_idx}:a]aresample=48000,aformat=channel_layouts=stereo,"
                    f"volume={sfx_vol:.3f},adelay={delay_ms}|{delay_ms}{lbl}"
                )
                mix_inputs.append(lbl)
                input_idx += 1

        if len(mix_inputs) > 1:
            filter_parts.append(
                f"{''.join(mix_inputs)}amix=inputs={len(mix_inputs)}:duration=first:normalize=0,"
                f"loudnorm=I=-14:TP=-1.5:LRA=11[aout]"
            )
        else:
            filter_parts.append(f"{mix_inputs[0]}loudnorm=I=-14:TP=-1.5:LRA=11[aout]")

        cmd += [
            "-filter_complex", ";".join(filter_parts),
            "-map", "0:v:0", "-map", "[aout]",
            "-t", f"{total_dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "19", "-pix_fmt", "yuv420p",
            "-movflags", "+faststart",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
            output_path,
        ]
        run_cmd(cmd)

    # Verify final output via ffprobe
    verify_out, _ = run_cmd([
        "ffprobe", "-v", "error", "-show_format", "-show_streams", "-of", "json", output_path,
    ])
    vdata = json.loads(verify_out)
    vs = next((s for s in vdata.get("streams", []) if s.get("codec_type") == "video"), {})
    as_ = next((s for s in vdata.get("streams", []) if s.get("codec_type") == "audio"), None)

    result = {
        "output": output_path,
        "filename": os.path.basename(output_path),
        "duration": round(float(vdata.get("format", {}).get("duration", 0.0)), 2),
        "width": vs.get("width"),
        "height": vs.get("height"),
        "has_audio": as_ is not None,
        "cut_points": cut_points,
    }

    if args.qa_sheet:
        qa_abs = os.path.abspath(args.qa_sheet)
        Path(qa_abs).parent.mkdir(parents=True, exist_ok=True)
        build_qa_sheet(output_path, qa_abs)
        result["qa_sheet"] = qa_abs

    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
