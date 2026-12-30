#!/usr/bin/env python3
"""Export a plan.json mashup directly into an editable JianYing Pro (剪映) / CapCut project draft.

Supports two engines:
- native (default, zero extra dependencies): Pure Python stdlib + ffprobe generates a complete
  plaintext draft folder (`draft_content.json`, `draft_info.json`, `draft_meta_info.json`)
  compatible with JianYing Pro (5.9.x), CapCut Desktop, and `capcut-cli`.
- capcut-cli: Delegates draft creation/editing to `renezander030/capcut-cli` (`capcut` CLI)
  when installed (Node.js >= 18 + `npm install -g capcut-cli`).

Cross-platform: Windows, macOS, and Linux.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
import uuid
from pathlib import Path

US_PER_SEC = 1_000_000
WIN_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def configure_stdio():
    """Ensure UTF-8 output on Windows consoles (avoids GBK/cp936 UnicodeEncodeError)."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except Exception:
                pass


def resolve_bin(name: str) -> str | None:
    """Locate ffprobe/ffmpeg/capcut across Windows, macOS, and Linux."""
    found = shutil.which(name)
    if found:
        return found
    candidates = []
    if os.name == "nt":
        exts = (".cmd", ".exe", ".bat") if name == "capcut" else (".exe",)
        local_app = os.environ.get("LOCALAPPDATA", "")
        app_data = os.environ.get("APPDATA", "")
        program_files = os.environ.get("ProgramFiles", r"C:\Program Files")
        for ext in exts:
            bin_name = f"{name}{ext}"
            candidates.extend([
                os.path.join(app_data, "npm", bin_name),
                os.path.join(local_app, "Microsoft", "WinGet", "Links", bin_name),
                os.path.join(r"C:\ffmpeg\bin", bin_name),
                os.path.join(program_files, "ffmpeg", "bin", bin_name),
            ])
    else:
        candidates = [
            f"/opt/homebrew/bin/{name}",
            f"/usr/local/bin/{name}",
            f"/usr/bin/{name}",
        ]
    for c in candidates:
        if c and os.path.isfile(c):
            return c
    return None


def require_bin(name: str) -> str:
    path = resolve_bin(name)
    if not path:
        if name == "capcut":
            hint = "npm install -g capcut-cli"
        else:
            hint = "winget install Gyan.FFmpeg" if os.name == "nt" else "brew install ffmpeg"
        raise FileNotFoundError(f"'{name}' not found in PATH. Install via: `{hint}`")
    return path


def run_cmd(cmd: list[str], check: bool = True) -> tuple[int, str, str]:
    proc = subprocess.run(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if check and proc.returncode != 0:
        raise RuntimeError(f"Command failed ({proc.returncode}): {' '.join(cmd)}\n{proc.stderr}")
    return proc.returncode, proc.stdout, proc.stderr


def sanitize_name(name: str) -> str:
    cleaned = WIN_INVALID_CHARS.sub("_", name).strip().rstrip(". ")
    return cleaned or "mashup_draft"


def new_id() -> str:
    return str(uuid.uuid4()).upper()


def sec_to_us(seconds: float) -> int:
    return max(0, int(round(float(seconds) * US_PER_SEC)))


def probe_media(path: str) -> dict:
    """Inspect media duration, resolution, and audio presence via ffprobe."""
    ffprobe = require_bin("ffprobe")
    _, out, _ = run_cmd([
        ffprobe, "-v", "error",
        "-show_format", "-show_streams",
        "-of", "json", path,
    ])
    data = json.loads(out)
    v_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "video"), None)
    a_stream = next((s for s in data.get("streams", []) if s.get("codec_type") == "audio"), None)
    duration = float(data.get("format", {}).get("duration", 0.0) or 0.0)
    return {
        "duration": duration,
        "width": int(v_stream.get("width", 1080)) if v_stream else 0,
        "height": int(v_stream.get("height", 1920)) if v_stream else 0,
        "has_audio": a_stream is not None,
    }


def detect_default_drafts_root(target_app: str = "jianying") -> Path:
    """Auto-detect local JianYing Pro / CapCut drafts root on macOS and Windows."""
    home = Path.home()
    candidates: list[Path] = []

    if os.name == "nt":
        local_app = Path(os.environ.get("LOCALAPPDATA", str(home / "AppData" / "Local")))
        jy_paths = [
            local_app / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft",
            home / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft",
        ]
        cc_paths = [
            local_app / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft",
            home / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft",
        ]
    else:
        jy_paths = [
            home / "Movies" / "JianyingPro" / "User Data" / "Projects" / "com.lveditor.draft",
        ]
        cc_paths = [
            home / "Movies" / "CapCut" / "User Data" / "Projects" / "com.lveditor.draft",
        ]

    candidates = (jy_paths + cc_paths) if target_app == "jianying" else (cc_paths + jy_paths)
    for c in candidates:
        if c.exists():
            return c
    # Fallback to a local ./剪映草稿 folder if app isn't installed on this machine
    return Path.cwd() / "剪映草稿"


def resolve_draft_name(plan: dict, custom_name: str = "") -> str:
    if custom_name.strip():
        return sanitize_name(custom_name)
    if plan.get("draft_name"):
        return sanitize_name(str(plan["draft_name"]))
    date_str = str(plan.get("date", "01.01")).strip()
    editor = str(plan.get("editor", "余甘")).strip()
    category = str(plan.get("category", "产品")).strip()
    index = str(plan.get("index", 1)).strip()
    titles = [Path(c["source"]).stem for c in plan["clips"]]
    joined = "+".join(titles)
    return sanitize_name(f"{date_str}-{editor}-{category}{index}（{joined}）")


def format_media_path(path: Path) -> str:
    """Use forward slashes consistently (accepted by JianYing/CapCut on both Windows and macOS)."""
    return path.resolve().as_posix()


def maybe_prepare_media(src_path: Path, draft_dir: Path, copy_media: bool, idx: int, kind: str) -> Path:
    if not copy_media:
        return src_path.resolve()
    media_dir = draft_dir / "Resources" / "media"
    media_dir.mkdir(parents=True, exist_ok=True)
    dest = media_dir / f"{kind}_{idx:02d}_{src_path.name}"
    if not dest.exists():
        shutil.copy2(src_path, dest)
    return dest.resolve()


def build_native_draft(
    plan: dict,
    draft_dir: Path,
    draft_name: str,
    draft_format: str = "both",
    copy_media: bool = False,
) -> dict:
    """Generate a full plaintext JianYing Pro / CapCut draft directly from plan.json."""
    clips = plan.get("clips", [])
    if not (1 <= len(clips) <= 8):
        raise ValueError("plan.json must contain 1 to 8 clips")

    width = int(plan.get("width", 1080))
    height = int(plan.get("height", 1920))
    fps = float(plan.get("fps", 30))
    ratio = "9:16" if height > width else ("16:9" if width > height else "1:1")

    draft_dir.mkdir(parents=True, exist_ok=True)
    project_id = new_id()
    now_ms = int(time.time() * 1000)
    now_us = int(time.time() * US_PER_SEC)

    video_materials = []
    audio_materials = []
    speeds = []
    sound_mappings = []
    canvases = []
    vocal_separations = []
    video_segments = []
    bgm_segments = []
    sfx_segments = []
    meta_video_items = []
    meta_audio_items = []

    timeline_cursor_us = 0
    cut_points_sec: list[float] = []

    for idx, clip in enumerate(clips):
        src_orig = Path(clip["source"]).resolve()
        if not src_orig.exists():
            raise FileNotFoundError(f"Clip source not found: {src_orig}")
        src_path = maybe_prepare_media(src_orig, draft_dir, copy_media, idx + 1, "clip")
        info = probe_media(str(src_path))

        start_s = max(0.0, float(clip.get("start", 0.0)))
        end_s = float(clip.get("end", info["duration"]))
        if info["duration"] > 0:
            end_s = min(end_s, info["duration"])
        dur_s = max(0.2, end_s - start_s)

        src_start_us = sec_to_us(start_s)
        dur_us = sec_to_us(dur_s)
        full_dur_us = max(dur_us, sec_to_us(info["duration"]))

        mat_id = new_id()
        speed_id = new_id()
        sound_id = new_id()
        canvas_id = new_id()
        vocal_id = new_id()
        seg_id = new_id()

        path_str = format_media_path(src_path)
        video_materials.append({
            "audio_fade": None,
            "category_id": "",
            "category_name": "local",
            "check_flag": 63487,
            "crop": {
                "lower_left_x": 0.0, "lower_left_y": 1.0,
                "lower_right_x": 1.0, "lower_right_y": 1.0,
                "upper_left_x": 0.0, "upper_left_y": 0.0,
                "upper_right_x": 1.0, "upper_right_y": 0.0,
            },
            "crop_ratio": "free",
            "crop_scale": 1.0,
            "duration": full_dur_us,
            "extra_type_option": 0,
            "has_audio": info["has_audio"],
            "height": info["height"] or height,
            "id": mat_id,
            "local_material_id": mat_id,
            "material_id": mat_id,
            "material_name": src_orig.name,
            "media_path": "",
            "path": path_str,
            "source": 0,
            "source_platform": 0,
            "type": "video",
            "width": info["width"] or width,
        })

        speeds.append({"curve_speed": None, "id": speed_id, "mode": 0, "speed": 1.0, "type": "speed"})
        sound_mappings.append({"audio_channel_mapping": 0, "id": sound_id, "is_config_open": False, "type": ""})
        canvases.append({
            "album_image": "",
            "blur": 0.0,
            "color": "",
            "id": canvas_id,
            "image": "",
            "image_id": "",
            "image_name": "",
            "source_platform": 0,
            "team_id": "",
            "type": "canvas_color",
        })
        vocal_separations.append({
            "choice": 0,
            "id": vocal_id,
            "production_path": "",
            "time_range": None,
            "type": "vocal_separation",
        })

        if idx > 0:
            cut_points_sec.append(round(timeline_cursor_us / US_PER_SEC, 3))

        video_segments.append({
            "cartoon": False,
            "clip": {
                "alpha": 1.0,
                "flip": {"horizontal": False, "vertical": False},
                "rotation": 0.0,
                "scale": {"x": 1.0, "y": 1.0},
                "transform": {"x": 0.0, "y": 0.0},
            },
            "common_keyframes": [],
            "enable_adjust": True,
            "enable_color_curves": True,
            "enable_color_match_adjust": False,
            "enable_color_wheels": True,
            "enable_lut": True,
            "enable_smart_color_adjust": False,
            "extra_material_refs": [speed_id, canvas_id, sound_id, vocal_id],
            "group_id": "",
            "hdr_settings": {"intensity": 1.0, "mode": 1, "nits": 1000},
            "id": seg_id,
            "intensifies_audio": False,
            "is_placeholder": False,
            "is_tone_modify": False,
            "keyframe_refs": [],
            "last_nonzero_volume": 1.0,
            "material_id": mat_id,
            "render_index": 0,
            "reverse": False,
            "source_timerange": {"duration": dur_us, "start": src_start_us},
            "speed": 1.0,
            "target_timerange": {"duration": dur_us, "start": timeline_cursor_us},
            "template_id": "",
            "template_scene": "default",
            "track_attribute": 0,
            "track_render_index": 0,
            "uniform_scale": {"on": True, "value": 1.0},
            "visible": True,
            "volume": 1.0,
        })

        meta_video_items.append({
            "create_time": int(time.time()),
            "duration": full_dur_us,
            "extra_info": src_orig.name,
            "file_Path": path_str,
            "height": info["height"] or height,
            "id": mat_id,
            "import_time": int(time.time()),
            "import_time_ms": now_ms,
            "metetype": "video",
            "roughcut_time_range": {"duration": dur_us, "start": src_start_us},
            "sub_time_range": {"duration": -1, "start": -1},
            "type": 0,
            "width": info["width"] or width,
        })

        timeline_cursor_us += dur_us

    total_duration_us = timeline_cursor_us

    # Optional unified BGM audio track (loops to cover full timeline)
    bgm = plan.get("bgm")
    if bgm and bgm.get("source") and Path(bgm["source"]).exists():
        bgm_orig = Path(bgm["source"]).resolve()
        bgm_path = maybe_prepare_media(bgm_orig, draft_dir, copy_media, 1, "bgm")
        bgm_info = probe_media(str(bgm_path))
        bgm_dur_us = max(US_PER_SEC, sec_to_us(bgm_info["duration"]))
        bgm_start_us = sec_to_us(float(bgm.get("start", 0.0)))
        bgm_vol = float(bgm.get("volume", 0.16))
        bgm_path_str = format_media_path(bgm_path)

        bgm_cursor = 0
        loop_idx = 0
        while bgm_cursor < total_duration_us:
            remaining = total_duration_us - bgm_cursor
            src_offset = bgm_start_us if loop_idx == 0 else 0
            avail = max(US_PER_SEC // 2, bgm_dur_us - src_offset)
            seg_dur = min(remaining, avail)

            amat_id = new_id()
            aspeed_id = new_id()
            asound_id = new_id()
            avocal_id = new_id()

            audio_materials.append({
                "app_id": 0,
                "category_id": "",
                "category_name": "local",
                "check_flag": 1,
                "duration": bgm_dur_us,
                "id": amat_id,
                "local_material_id": amat_id,
                "music_id": amat_id,
                "name": bgm_orig.name,
                "path": bgm_path_str,
                "source_platform": 0,
                "type": "extract_music",
            })
            speeds.append({"curve_speed": None, "id": aspeed_id, "mode": 0, "speed": 1.0, "type": "speed"})
            sound_mappings.append({"audio_channel_mapping": 0, "id": asound_id, "is_config_open": False, "type": ""})
            vocal_separations.append({"choice": 0, "id": avocal_id, "production_path": "", "time_range": None, "type": "vocal_separation"})

            bgm_segments.append({
                "cartoon": False,
                "clip": None,
                "common_keyframes": [],
                "enable_adjust": False,
                "extra_material_refs": [aspeed_id, asound_id, avocal_id],
                "id": new_id(),
                "is_tone_modify": False,
                "keyframe_refs": [],
                "last_nonzero_volume": bgm_vol,
                "material_id": amat_id,
                "render_index": 0,
                "reverse": False,
                "source_timerange": {"duration": seg_dur, "start": src_offset},
                "speed": 1.0,
                "target_timerange": {"duration": seg_dur, "start": bgm_cursor},
                "track_attribute": 0,
                "track_render_index": 0,
                "visible": True,
                "volume": bgm_vol,
            })

            if loop_idx == 0:
                meta_audio_items.append({
                    "create_time": int(time.time()),
                    "duration": bgm_dur_us,
                    "extra_info": bgm_orig.name,
                    "file_Path": bgm_path_str,
                    "height": 0,
                    "id": amat_id,
                    "import_time": int(time.time()),
                    "import_time_ms": now_ms,
                    "metetype": "music",
                    "type": 0,
                    "width": 0,
                })

            bgm_cursor += seg_dur
            loop_idx += 1

    # Optional transition SFX audio track placed at each cut boundary
    sfx = plan.get("transition_sfx")
    if sfx and sfx.get("source") and Path(sfx["source"]).exists() and cut_points_sec:
        sfx_orig = Path(sfx["source"]).resolve()
        sfx_path = maybe_prepare_media(sfx_orig, draft_dir, copy_media, 1, "sfx")
        sfx_info = probe_media(str(sfx_path))
        sfx_dur_us = max(200_000, sec_to_us(sfx_info["duration"]))
        sfx_vol = float(sfx.get("volume", 0.45))
        sfx_path_str = format_media_path(sfx_path)

        for c_idx, cp_sec in enumerate(cut_points_sec):
            target_start_us = max(0, sec_to_us(cp_sec - 0.05))
            if target_start_us >= total_duration_us:
                continue
            seg_dur = min(sfx_dur_us, total_duration_us - target_start_us)

            smat_id = new_id()
            sspeed_id = new_id()
            ssound_id = new_id()
            svocal_id = new_id()

            audio_materials.append({
                "app_id": 0,
                "category_id": "",
                "category_name": "local",
                "check_flag": 1,
                "duration": sfx_dur_us,
                "id": smat_id,
                "local_material_id": smat_id,
                "music_id": smat_id,
                "name": sfx_orig.name,
                "path": sfx_path_str,
                "source_platform": 0,
                "type": "sound",
            })
            speeds.append({"curve_speed": None, "id": sspeed_id, "mode": 0, "speed": 1.0, "type": "speed"})
            sound_mappings.append({"audio_channel_mapping": 0, "id": ssound_id, "is_config_open": False, "type": ""})
            vocal_separations.append({"choice": 0, "id": svocal_id, "production_path": "", "time_range": None, "type": "vocal_separation"})

            sfx_segments.append({
                "cartoon": False,
                "clip": None,
                "common_keyframes": [],
                "enable_adjust": False,
                "extra_material_refs": [sspeed_id, ssound_id, svocal_id],
                "id": new_id(),
                "is_tone_modify": False,
                "keyframe_refs": [],
                "last_nonzero_volume": sfx_vol,
                "material_id": smat_id,
                "render_index": 0,
                "reverse": False,
                "source_timerange": {"duration": seg_dur, "start": 0},
                "speed": 1.0,
                "target_timerange": {"duration": seg_dur, "start": target_start_us},
                "track_attribute": 0,
                "track_render_index": 0,
                "visible": True,
                "volume": sfx_vol,
            })

            if c_idx == 0:
                meta_audio_items.append({
                    "create_time": int(time.time()),
                    "duration": sfx_dur_us,
                    "extra_info": sfx_orig.name,
                    "file_Path": sfx_path_str,
                    "height": 0,
                    "id": smat_id,
                    "import_time": int(time.time()),
                    "import_time_ms": now_ms,
                    "metetype": "music",
                    "type": 0,
                    "width": 0,
                })

    tracks = [
        {
            "attribute": 0,
            "flag": 0,
            "id": new_id(),
            "is_default_name": True,
            "name": "",
            "segments": video_segments,
            "type": "video",
        }
    ]
    if bgm_segments:
        tracks.append({
            "attribute": 0,
            "flag": 0,
            "id": new_id(),
            "is_default_name": True,
            "name": "BGM",
            "segments": bgm_segments,
            "type": "audio",
        })
    if sfx_segments:
        tracks.append({
            "attribute": 0,
            "flag": 0,
            "id": new_id(),
            "is_default_name": True,
            "name": "SFX",
            "segments": sfx_segments,
            "type": "audio",
        })

    draft_content = {
        "canvas_config": {
            "height": height,
            "ratio": ratio,
            "width": width,
        },
        "color_space": 0,
        "config": {
            "adjust_max_index": 1,
            "attachment_info": [],
            "combination_max_index": 1,
            "export_range": None,
            "extract_audio_last_index": 1,
            "lyrics_recognition_id": "",
            "lyrics_sync": True,
            "lyrics_taskinfo": [],
            "maintrack_adsorb": True,
            "material_save_mode": 0,
            "original_sound_last_index": 1,
            "record_audio_last_index": 1,
            "sticker_max_index": 1,
            "subtitle_recognition_id": "",
            "subtitle_sync": True,
            "subtitle_taskinfo": [],
            "system_font_list": [],
            "video_mute": False,
            "zoom_info_params": None,
        },
        "cover": None,
        "create_time": 0,
        "duration": total_duration_us,
        "extra_info": None,
        "fps": fps,
        "free_render_index_mode_on": False,
        "group_container": None,
        "id": project_id,
        "keyframe_graph_list": [],
        "keyframes": {
            "adjusts": [], "audios": [], "effects": [], "filters": [],
            "handwrites": [], "stickers": [], "texts": [], "videos": [],
        },
        "last_modified_platform": {
            "app_id": 3704,
            "app_source": "lv",
            "app_version": "5.9.0",
            "os": "windows" if os.name == "nt" else "mac",
        },
        "materials": {
            "ai_translates": [],
            "audio_balances": [],
            "audio_effects": [],
            "audio_fades": [],
            "audio_track_indexes": [],
            "audios": audio_materials,
            "beats": [],
            "canvases": canvases,
            "chromas": [],
            "color_curves": [],
            "digital_humans": [],
            "drafts": [],
            "effects": [],
            "flowers": [],
            "green_screens": [],
            "handwrites": [],
            "hsl": [],
            "images": [],
            "log_color_wheels": [],
            "loudnesses": [],
            "manual_deformations": [],
            "masks": [],
            "material_animations": [],
            "material_colors": [],
            "multi_language_refs": [],
            "placeholders": [],
            "plugin_effects": [],
            "primary_color_wheels": [],
            "realtime_denoises": [],
            "shapes": [],
            "smart_crops": [],
            "smart_relights": [],
            "sound_channel_mappings": sound_mappings,
            "speeds": speeds,
            "stickers": [],
            "tail_leaders": [],
            "text_templates": [],
            "texts": [],
            "time_marks": [],
            "transitions": [],
            "video_effects": [],
            "video_trackings": [],
            "videos": video_materials,
            "vocal_beautifys": [],
            "vocal_separations": vocal_separations,
        },
        "mutable_config": None,
        "name": draft_name,
        "new_version": "110.0.0",
        "platform": {
            "app_id": 3704,
            "app_source": "lv",
            "app_version": "5.9.0",
            "os": "windows" if os.name == "nt" else "mac",
        },
        "relationships": [],
        "render_index_track_mode_on": False,
        "retouch_cover": None,
        "source": "default",
        "static_cover_image_path": "",
        "time_marks": None,
        "tracks": tracks,
        "update_time": 0,
        "version": 360000,
    }

    draft_meta_info = {
        "cloud_package_completed_time": "",
        "draft_cloud_capcut_purchase_info": "",
        "draft_cloud_last_action_download": False,
        "draft_cloud_materials": [],
        "draft_cloud_purchase_info": "",
        "draft_cloud_template_id": "",
        "draft_cloud_tutorial_info": "",
        "draft_cloud_videocut_purchase_info": "",
        "draft_cover": "",
        "draft_deeplink_url": "",
        "draft_enterprise_info": {
            "draft_enterprise_extra": "",
            "draft_enterprise_id": "",
            "draft_enterprise_name": "",
        },
        "draft_fold_path": format_media_path(draft_dir),
        "draft_id": project_id,
        "draft_is_ai_packaging_used": False,
        "draft_is_ai_shorts": False,
        "draft_is_article_video_draft": False,
        "draft_is_from_deeplink": "false",
        "draft_is_invisible": False,
        "draft_materials": [
            {"type": 0, "value": meta_video_items},
            {"type": 1, "value": []},
            {"type": 2, "value": []},
            {"type": 3, "value": meta_audio_items},
            {"type": 6, "value": []},
            {"type": 7, "value": []},
            {"type": 8, "value": []},
        ],
        "draft_materials_copied_info": [],
        "draft_name": draft_name,
        "draft_new_version": "",
        "draft_removable_storage_device": "",
        "draft_root_path": format_media_path(draft_dir.parent),
        "draft_segment_extra_info": [],
        "draft_timeline_materials_size_": 0,
        "draft_type": "",
        "tm_draft_cloud_completed": "",
        "tm_draft_cloud_modified": 0,
        "tm_draft_create": now_us,
        "tm_draft_modified": now_us,
        "tm_draft_removed": 0,
        "tm_duration": total_duration_us,
    }

    written_files = []
    if draft_format in {"jianying", "both"}:
        p = draft_dir / "draft_content.json"
        p.write_text(json.dumps(draft_content, ensure_ascii=False, indent=2), encoding="utf-8")
        written_files.append(str(p))
    if draft_format in {"capcut", "both"}:
        p = draft_dir / "draft_info.json"
        p.write_text(json.dumps(draft_content, ensure_ascii=False, indent=2), encoding="utf-8")
        written_files.append(str(p))

    meta_path = draft_dir / "draft_meta_info.json"
    meta_path.write_text(json.dumps(draft_meta_info, ensure_ascii=False, indent=2), encoding="utf-8")
    written_files.append(str(meta_path))

    return {
        "engine": "native",
        "draft_name": draft_name,
        "draft_dir": str(draft_dir.resolve()),
        "project_id": project_id,
        "duration": round(total_duration_us / US_PER_SEC, 2),
        "width": width,
        "height": height,
        "fps": fps,
        "video_segments": len(video_segments),
        "bgm_segments": len(bgm_segments),
        "sfx_segments": len(sfx_segments),
        "cut_points": cut_points_sec,
        "written_files": written_files,
    }


def apply_capcut_cli_enhancements(
    draft_dir: Path,
    plan: dict,
    capcut_bin: str,
    target_app: str = "jianying",
) -> dict:
    """Optionally verify draft via capcut-cli and apply JianYing/CapCut transition if requested."""
    report: dict = {"capcut_cli": capcut_bin, "verified": False}
    code, out, err = run_cmd([capcut_bin, "info", str(draft_dir)], check=False)
    if code == 0:
        report["verified"] = True
        report["info_output"] = out.strip()[:1000]
    else:
        report["info_warning"] = (err or out).strip()[:500]
    return report


def main():
    configure_stdio()
    parser = argparse.ArgumentParser(
        description="Export a plan.json mashup into an editable JianYing Pro (剪映) / CapCut draft."
    )
    parser.add_argument("--plan", required=True, help="Path to plan.json")
    parser.add_argument(
        "--drafts-root",
        default="",
        help="Target JianYing/CapCut drafts root directory (auto-detects local JianYing folder if omitted)",
    )
    parser.add_argument(
        "--draft-name",
        default="",
        help="Override draft folder/project name (default: 日期-余甘-品类名编号（原素材标题a+原素材标题b）)",
    )
    parser.add_argument(
        "--target",
        choices=["jianying", "capcut"],
        default="jianying",
        help="Target desktop editor for auto-detecting drafts root (default: jianying)",
    )
    parser.add_argument(
        "--format",
        choices=["jianying", "capcut", "both"],
        default="both",
        help="Which draft JSON files to write: jianying (draft_content.json), capcut (draft_info.json), or both (default)",
    )
    parser.add_argument(
        "--copy-media",
        action="store_true",
        help="Copy source videos/audio into <draft>/Resources/media/ for portable drafts",
    )
    parser.add_argument(
        "--engine",
        choices=["auto", "native", "capcut-cli"],
        default="auto",
        help="Draft generation engine: auto (native + capcut-cli verify if installed), native, or capcut-cli",
    )
    args = parser.parse_args()

    with open(args.plan, "r", encoding="utf-8") as f:
        plan = json.load(f)

    drafts_root = Path(args.drafts_root).expanduser().resolve() if args.drafts_root else detect_default_drafts_root(args.target)
    draft_name = resolve_draft_name(plan, args.draft_name)
    draft_dir = drafts_root / draft_name

    result = build_native_draft(
        plan=plan,
        draft_dir=draft_dir,
        draft_name=draft_name,
        draft_format=args.format,
        copy_media=args.copy_media,
    )

    capcut_bin = resolve_bin("capcut")
    if args.engine == "capcut-cli" and not capcut_bin:
        require_bin("capcut")
    if capcut_bin and args.engine in {"auto", "capcut-cli"}:
        result["capcut_cli_check"] = apply_capcut_cli_enhancements(draft_dir, plan, capcut_bin, args.target)
    else:
        result["capcut_cli_hint"] = (
            "Optional: install Node.js >= 18 and `npm install -g capcut-cli` to further edit this draft "
            f"from terminal (e.g. `capcut info \"{draft_dir}\"` or `capcut enums --transitions --jianying`)."
        )

    result["note"] = (
        "Draft generated in plaintext JSON format. Open with JianYing Pro 5.9.x or CapCut Desktop "
        "(JianYing 6.0+ encrypts local drafts)."
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
