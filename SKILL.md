---
name: viral-product-mashup
description: Remix two to four high-performing short videos from the same author and same product category into a cohesive 9:16 vertical short video (1080x1920, 30fps) with zero extra ML model dependencies. Use whenever the user asks to mash up, splice, or batch-remix Qianchuan or WeChat Shop product videos (混剪, 双爆款拼接, 千川混剪, 微信小店混剪, 素材分类归档, 爆款素材融合), organize raw footage by author and category, or render linear A+B / A+B+C remixes with vocal-focused audio, unified BGM, and transition SFX.
---
# Viral Product Mashup

Remix 2 to 4 high-performing product short videos from the **same author and same product category** into a single cohesive 9:16 vertical short video (`1080x1920`, `30fps`), preserving original baked-in subtitles and bottom compliance disclaimers while keeping audio continuous with vocal-focused cleanup, unified BGM, and transition SFX.

This skill uses only Python 3 standard library plus `ffmpeg`/`ffprobe` (zero extra ML model dependencies) and works across **Windows, macOS, and Linux** in Antigravity, Codex, Claude Code, Gemini, and any agent supporting `SKILL.md`.

> **Cross-platform command note**: Use `python` (or `py -3`) on **Windows**, and `python3` on **macOS / Linux**. Forward-slash paths (`./素材分类/...`) work identically on all platforms.

## Hard Rules (Non-Negotiable)

- **Same author + same category only**: Never mix videos from different authors/creators or different product categories (for example, `青菀-中焦贴` may only pair with `青菀-中焦贴`, never with `叶下红-中焦贴` or `青菀-八髎贴`).
- **Preserve original titles when organizing**: Keep every source video's original filename verbatim when classifying into folders so manual edits remain effortless.
- **Linear structure without content overlap**: Use linear `A+B` (or `A+C`, `B+C`), and optionally 3-4 segments (`A+B+C` / `A+B+C+D`) when footage allows. Do **not** use sandwich structures (`A1+B+A2`). Never repeat the same selling point, pitch line, or product B-roll across stitched segments.
- **Protect baked-in subtitles and compliance disclaimers**: Source videos already carry bold subtitles and bottom legal/medical disclaimers. Never crop away the bottom disclaimer and never burn a second overlapping subtitle layer on top.
- **No deduplication at output**: Output clean master MP4s only. Do not generate `_去重输出` folders, MD5 tail padding, mirror flips, or forced speed/zoom dedup passes.
- **Exact output naming**: Name every output file as `日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4` (adding `+原素材标题c` for 3-4 segments).

## When to Use

- The user wants to organize raw product footage into clear `作者-品类` folders while preserving original filenames.
- The user wants to remix 2-4 viral videos from the same author and category into new 9:16 ad creatives.
- The user wants to strip conflicting background audio, preserve original voiceover, and lay a unified BGM plus transition SFX across stitched segments.

## Steps

### 1. Organize Source Footage and Build Valid Pairings

Before selecting clips, run `scripts/organize_and_group.py` on the raw footage directory to classify videos into clean `<author>-<category>/` folders (preserving original filenames) and list valid same-author, same-category combinations:

```bash
# macOS / Linux
python3 scripts/organize_and_group.py --src-dir ./原素材 --out-dir ./素材分类 --mode copy --group-size 2

# Windows (PowerShell / CMD)
python scripts/organize_and_group.py --src-dir ./原素材 --out-dir ./素材分类 --mode copy --group-size 2
```

- Use `--mode report` to inspect grouping without copying files, `--mode copy` (safe default) to copy into classified folders, or `--mode move` if the user wants in-place tidying.
- Use `--group-size 2` for standard `A+B` pairs, or `3`/`4` for multi-segment mixes.
- Review `grouping_manifest.json` and confirm every pair shares the exact same `author` and `category`.

### 2. Probe Videos, Detect Silence/Scenes, and Extract Contact Sheets

Run `scripts/probe_and_scenes.py` on the selected source videos (2 to 4 files from the same `author` + `category` folder):

```bash
# macOS / Linux
python3 scripts/probe_and_scenes.py --inputs "source_a.mp4" "source_b.mp4" --out-dir ./mashup_work/probe

# Windows (PowerShell / CMD)
python scripts/probe_and_scenes.py --inputs "source_a.mp4" "source_b.mp4" --out-dir ./mashup_work/probe
```

This outputs:

- `probe_summary.json`: duration, resolution, fps, audio info, `scene_cuts` timestamps, and `silence_pauses` intervals (`silencedetect`).
- `contact_<index>.jpg`: 1-second timestamped thumbnail grids showing every shot and its baked-in Chinese subtitles.

Visually inspect every `contact_<index>.jpg` image to understand each video's narrative arc (hook, pain point, product demo, social proof, CTA) and locate exact non-overlapping cut boundaries that align with both `silence_pauses` and `scene_cuts`.

### 3. Design the Linear Non-Overlapping Edit Plan (`plan.json`)

Select 1 clean segment from each source video in linear order (`A -> B`, or `A -> B -> C` / `A -> B -> C -> D`) targeting **20-32 seconds** total:

- **Segment A (Hook / Attention)**: Take the strongest opening hook or story/pain-point segment from Video A, cutting cleanly at a natural sentence pause before A's repetitive product tail or CTA.
- **Segment B (Proof / Selling Points / CTA)**: Take the complementary body + closing conversion segment from Video B whose content does **not** repeat what Segment A already said or showed.
- **Optional Segments C / D**: Only add a 3rd or 4th source when each adds a distinct angle (for example, A = hook, B = ingredient/demo, C = offline proof + CTA) without bloating past ~35s.

Configure audio continuity in `plan.json`:

- Set `"vocal_mode": "clean_voice"` to apply ffmpeg voice-band focus and noise reduction (`highpass`/`lowpass`/`afftdn`/`acompressor`) on each segment's original audio so spoken narration stays clear and consistent. If clean pre-separated vocal tracks exist (`vocal_source`), reference them directly.
- Supply a unified `"bgm"` track (with `"duck_under_voice": true`) spanning the entire edit so segment joints feel seamless.
- Supply an optional `"transition_sfx"` audio file (such as a short whoosh or pop) to trigger automatically at every segment cut point alongside a `0.25s` visual blur/dissolve transition (`"transition": "fade"` or `"smoothleft"`).

Write `plan.json`:

```json
{
  "output_dir": "./混剪输出",
  "date": "12.29",
  "editor": "余甘",
  "category": "中焦贴",
  "index": 1,
  "width": 1080,
  "height": 1920,
  "fps": 30,
  "transition": "fade",
  "transition_duration": 0.25,
  "vocal_mode": "clean_voice",
  "clips": [
    {
      "source": "./素材分类/青菀-中焦贴/11.20-微-青菀-中焦贴5.mp4",
      "start": 0.0,
      "end": 9.6
    },
    {
      "source": "./素材分类/青菀-中焦贴/12.11-青菀-中焦贴7（3）.mp4",
      "start": 0.0,
      "end": 13.6
    }
  ],
  "bgm": {
    "source": "./audio_assets/bgm_upbeat.mp3",
    "volume": 0.16,
    "duck_under_voice": true
  },
  "transition_sfx": {
    "source": "./audio_assets/whoosh.wav",
    "volume": 0.45
  }
}
```

### 4. Render the 9:16 Master Video

Run `scripts/render_mashup.py`:

```bash
# macOS / Linux
python3 scripts/render_mashup.py --plan ./mashup_work/plan.json --qa-sheet ./mashup_work/qa_contact.jpg

# Windows (PowerShell / CMD)
python scripts/render_mashup.py --plan ./mashup_work/plan.json --qa-sheet ./mashup_work/qa_contact.jpg
```

The script automatically:

- Validates that all clips are present and constructs the exact filename `日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4` (unless `"output"` is explicitly overridden).
- Normalizes all clips (regardless of mixed `540x960 60fps`, `720x1280 50fps`, or `1080x1920 30fps` inputs) to `1080x1920`, `30fps`, `yuv420p`, `H.264`, `AAC 48kHz stereo` without cropping away bottom compliance disclaimers.
- Applies short transitions at segment boundaries, cleans/levels original voiceover, mixes unified BGM with sidechain ducking, triggers transition SFX at each cut point, and normalizes final loudness to `-14 LUFS`.
- Exports a 6-frame QA sheet (`qa_contact.jpg`) and prints `ffprobe` verification JSON.

### 5. Run Visual and Technical QA

Before handing off the rendered MP4:

1. Check the JSON summary printed by `render_mashup.py` to confirm `1080x1920`, `30fps`, expected duration, and active stereo audio.
2. Visually inspect `qa_contact.jpg` to confirm:
   - Smooth visual flow from Segment A to Segment B (and C/D) with no duplicated content.
   - Bottom compliance disclaimers and original subtitles remain intact and unclipped.
   - Output filename strictly matches `日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4`.

## Gotchas

- **Never cut mid-sentence**: Always align `start` and `end` with timestamps from `silence_pauses` and `contact_*.jpg` subtitle transitions.
- **No heavy-BGM separation magic in pure ffmpeg**: `vocal_mode: "clean_voice"` uses ffmpeg EQ and denoising to emphasize speech and reduce light background music while keeping zero extra ML dependencies. If a source video has very loud baked-in music, keep the new BGM subtle (`volume: 0.12-0.16`) or pass pre-separated vocal stems via `clip.vocal_source`.
- **Cross-author leakage**: If filenames do not follow standard `日期-作者-品类` conventions, verify the author and product visually on the contact sheets before approving any pairing.
- **Keep bottom safe**: Always use aspect-preserving scaling (`1080x1920`) without aggressive zoom/crop so the mandatory bottom legal disclaimer stays 100% readable.
- **Windows compatibility**: All scripts force UTF-8 I/O (preventing GBK/cp936 crashes on Chinese filenames), sanitize Windows-illegal filename characters (`<>:"/\|?*`), convert concat paths to POSIX slashes, and auto-detect `ffmpeg.exe` / Windows system fonts for contact sheets. If `ffmpeg` is not installed on Windows, run `winget install Gyan.FFmpeg` and reopen the terminal.
