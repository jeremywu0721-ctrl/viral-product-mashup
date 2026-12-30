---
name: viral-product-mashup
description: Fetch high-spend Qianchuan and WeChat Shop product videos by single-video ad spend (highest to lowest), organize them into same-author and same-category folders preserving original titles, and remix two to four videos into either a rendered 9:16 vertical short video (1080x1920, 30fps) or an editable JianYing Pro (剪映) / CapCut project draft with zero extra ML model dependencies. Use whenever the user asks to scrape or fetch top-spending footage (按消耗扒素材, 千川扒素材, 微信小店扒素材), mash up, splice, or batch-remix product videos (混剪, 双爆款拼接, 千川混剪, 微信小店混剪, 素材分类归档, 爆款素材融合), export JianYing/CapCut drafts (导出剪映草稿, 剪映协同, 剪映工程, capcut-cli), organize raw footage by author and category, or render linear A+B / A+B+C remixes with vocal-focused audio, unified BGM, and transition SFX.
---
# Viral Product Mashup

Fetch high-performing product videos by single-video ad spend (highest to lowest) and remix 2 to 4 videos from the **same author and same product category** into a single cohesive 9:16 vertical short video (`1080x1920`, `30fps`), preserving original baked-in subtitles and bottom compliance disclaimers while keeping audio continuous with vocal-focused cleanup, unified BGM, and transition SFX.

This skill uses only Python 3 standard library plus `ffmpeg`/`ffprobe` (zero extra ML model dependencies) and works across **Windows, macOS, and Linux** in Antigravity, Codex, Claude Code, Gemini, and any agent supporting `SKILL.md`.

> **Cross-platform command note**: Use `python` (or `py -3`) on **Windows**, and `python3` on **macOS / Linux**. Forward-slash paths (`./素材分类/...`) work identically on all platforms.

## Hard Rules (Non-Negotiable)

- **Same author + same category only**: Never mix videos from different authors/creators or different product categories (for example, `青菀-中焦贴` may only pair with `青菀-中焦贴`, never with `叶下红-中焦贴` or `青菀-八髎贴`).
- **Spend-first footage fetching (no fixed boundary)**: When fetching footage from Qianchuan (千川) or WeChat Shop (微信小店), sort strictly by **single-video ad spend descending (单条视频消耗金额从高到低)**. Do not hardcode a fixed date range, Top-N cap, or minimum spend threshold; follow whatever range or count the user specifies for that run (or use the currently active dashboard view).
- **Preserve original titles when fetching and organizing**: Keep every source video's original material title verbatim as its filename when downloading and classifying into folders so manual edits remain effortless.
- **Linear structure without content overlap**: Use linear `A+B` (or `A+C`, `B+C`), and optionally 3-4 segments (`A+B+C` / `A+B+C+D`) when footage allows. Do **not** use sandwich structures (`A1+B+A2`). Never repeat the same selling point, pitch line, or product B-roll across stitched segments.
- **Protect baked-in subtitles and compliance disclaimers**: Source videos already carry bold subtitles and bottom legal/medical disclaimers. Never crop away the bottom disclaimer and never burn a second overlapping subtitle layer on top.
- **No deduplication at output**: Output clean master MP4s only. Do not generate `_去重输出` folders, MD5 tail padding, mirror flips, or forced speed/zoom dedup passes.
- **Exact output naming**: Name every output file as `日期-余甘-品类名编号（原素材标题a+原素材标题b）.mp4` (adding `+原素材标题c` for 3-4 segments).

## When to Use

- The user wants to fetch top-spending videos from Qianchuan or WeChat Shop dashboards sorted by single-video spend descending.
- The user wants to organize raw product footage into clear `作者-品类` folders while preserving original filenames.
- The user wants to remix 2-4 viral videos from the same author and category into new 9:16 ad creatives.
- The user wants to strip conflicting background audio, preserve original voiceover, and lay a unified BGM plus transition SFX across stitched segments.
- The user wants to export the planned mashup as an editable **JianYing Pro (剪映) / CapCut draft** (optionally working alongside `capcut-cli`) for manual fine-tuning in the desktop editor.

## Steps

### 0. Optional: Fetch Top-Spending Footage (Qianchuan & WeChat Shop)

Skip this step if the raw videos are already downloaded locally. When the user asks to automatically fetch/scrape footage (扒素材) in a browser-capable agent (such as Antigravity using the user's logged-in Chrome session):

1. Open the **巨量千川** and/or **微信小店** ad material report page and apply whatever date range or product filter the user wants (no fixed boundary).
2. Sort the video table by **single-video ad spend descending (消耗 / 消耗金额从高到低)**.
3. Download the selected videos into `./原素材/千川/` or `./原素材/微信小店/`, renaming each downloaded file to its **exact original material title** from the dashboard (sanitizing only OS-illegal characters).
4. Record the spend metadata in `./原素材/spend_rank.json` (or save the dashboard's exported CSV report):
   ```json
   [
     {"title": "12.11-青菀-中焦贴7（3）", "spend": 18520.5, "channel": "千川"},
     {"title": "11.20-微-青菀-中焦贴5", "spend": 14200.0, "channel": "微信小店"}
   ]
   ```
5. Run Step 1 immediately afterward and **pause for user review** of the classified `<author>-<category>/` folders before rendering so the user can easily delete or swap any clips.

### 1. Organize Source Footage and Build Valid Pairings

Before selecting clips, run `scripts/organize_and_group.py` on the raw footage directory to classify videos into clean `<author>-<category>/` folders (preserving original filenames) and list valid same-author, same-category combinations:

```bash
# macOS / Linux (add --spend-file ./原素材/spend_rank.json or exported .csv to prioritize highest-spend pairs)
python3 scripts/organize_and_group.py --src-dir ./原素材 --out-dir ./素材分类 --mode copy --group-size 2

# Windows (PowerShell / CMD)
python scripts/organize_and_group.py --src-dir ./原素材 --out-dir ./素材分类 --mode copy --group-size 2
```

- Use `--mode report` to inspect grouping without copying files, `--mode copy` (safe default) to copy into classified folders, or `--mode move` if the user wants in-place tidying.
- Pass `--spend-file <path.json|path.csv>` when spend data is available to sort files and `valid_combinations` by highest spend first. Optional `--min-spend` and `--top-n` flags are supported only when explicitly requested.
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

### 4. Render the 9:16 Master Video **or** Export an Editable JianYing / CapCut Draft

From the same `plan.json`, choose direct MP4 rendering, editable JianYing/CapCut draft export, or both:

#### Option 4A: Direct 9:16 MP4 Render (`scripts/render_mashup.py`)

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

#### Option 4B: JianYing / CapCut Editable Draft Export (`scripts/export_jianying_draft.py`)

When the user wants to open the timeline in **剪映专业版 (JianYing Pro)** or **CapCut** for manual polishing (subtitles, stickers, filters, volume tweaks) before exporting:

```bash
# macOS / Linux (auto-detects ~/Movies/JianyingPro/.../com.lveditor.draft or falls back to ./剪映草稿)
python3 scripts/export_jianying_draft.py --plan ./mashup_work/plan.json

# Windows (PowerShell / CMD; auto-detects %LOCALAPPDATA%\JianyingPro\...\com.lveditor.draft)
python scripts/export_jianying_draft.py --plan ./mashup_work/plan.json

# Portable draft (copies source media into <draft>/Resources/media/) to a custom folder
python3 scripts/export_jianying_draft.py --plan ./mashup_work/plan.json --drafts-root ./剪映草稿 --copy-media
```

- Writes `draft_content.json` (JianYing), `draft_info.json` (CapCut), and `draft_meta_info.json` with exact microsecond `source_timerange`/`target_timerange`, 9:16 `1080x1920 30fps` canvas, main video track, separate BGM audio track, and cut-point SFX track — **zero extra dependencies**.
- If [`capcut-cli`](https://github.com/renezander030/capcut-cli) (`npm install -g capcut-cli`) is installed, automatically runs `capcut info` to verify interoperability so the user or agent can continue editing via `capcut transition --jianying`, `capcut audio-fade`, `capcut texts`, etc.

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
- **JianYing 6.0+ draft encryption**: Domestic JianYing Pro 6.0+ encrypts local `draft_content.json` files. Plaintext drafts generated by `export_jianying_draft.py` and `capcut-cli` work best with **JianYing Pro 5.9.x** or **international CapCut Desktop**.
