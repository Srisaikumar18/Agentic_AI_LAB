"""
hitl_photo_curator.py
AI Photo Album & Memory Curator — Human-in-the-Loop CLI workflow
Zero external dependencies (stdlib only). Reuses llm.py if present.

Stages:
  1. Triage      — group by day/location, flag blurry/low-light & duplicates
  2. AI Draft    — LLM assigns chapters, picks covers, drafts captions
  3. HITL Pause  — user resolves conflicts, approves/edits captions
  4. Export      — write curated_album.html + curated_album.md
"""

import io
import json
import os
import sys
import textwrap
from datetime import datetime
from pathlib import Path

# Ensure stdout handles Unicode on Windows (cp1252 → utf-8)
if sys.stdout.encoding and sys.stdout.encoding.lower().replace("-", "") != "utf8":
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace")
    sys.stdin  = io.TextIOWrapper(sys.stdin.buffer,  encoding="utf-8", errors="replace")

# ─────────────────────────────────────────────
# LLM LAYER  (reuse llm.py; mock fallback)
# ─────────────────────────────────────────────

def _mock_call_llm(prompt: str, system: str = "") -> str:
    """
    Deterministic mock used when GEMINI_API_KEY is absent or the API fails.
    Inspects keywords in the prompt and returns structured fake answers.
    """
    p = prompt.lower()

    if "chapter" in p or "group" in p:
        return json.dumps({
            "chapters": [
                {
                    "chapter_title": "Paris — City of Light",
                    "day": "Day 1",
                    "location": "Paris",
                    "cover_photo": "paris_day1_eiffel_003.jpg",
                    "kept_photos": [
                        "paris_day1_eiffel_001.jpg",
                        "paris_day1_eiffel_003.jpg",
                        "paris_day1_cafe_004.jpg"
                    ],
                    "dropped_photos": [
                        "paris_day1_eiffel_002.jpg",
                        "paris_day1_louvre_005.jpg"
                    ],
                    "subjective_flags": [
                        "paris_day1_eiffel_001.jpg vs paris_day1_eiffel_003.jpg — both sharp; cover choice is subjective"
                    ]
                },
                {
                    "chapter_title": "Swiss Alps — Into the Heights",
                    "day": "Day 2",
                    "location": "Swiss Alps",
                    "cover_photo": "alps_day2_summit_007.jpg",
                    "kept_photos": [
                        "alps_day2_hike_006.jpg",
                        "alps_day2_summit_007.jpg",
                        "alps_day2_lake_008.jpg"
                    ],
                    "dropped_photos": [
                        "alps_day2_lake_009.jpg"
                    ],
                    "subjective_flags": [
                        "alps_day2_lake_008.jpg vs alps_day2_lake_009.jpg — lake_008 is sharper; keeping it"
                    ]
                },
                {
                    "chapter_title": "Venice — Drifting Through Time",
                    "day": "Day 3",
                    "location": "Venice",
                    "cover_photo": "venice_day3_sunset_012.jpg",
                    "kept_photos": [
                        "venice_day3_canal_010.jpg",
                        "venice_day3_piazza_011.jpg",
                        "venice_day3_sunset_012.jpg"
                    ],
                    "dropped_photos": [],
                    "subjective_flags": [
                        "venice_day3_sunset_012.jpg chosen as cover for emotional impact — subjective"
                    ]
                }
            ]
        })

    if "caption" in p:
        captions = {
            "paris_day1_eiffel_001.jpg":  "First glimpse of the iron lady — hearts full, cameras ready.",
            "paris_day1_eiffel_003.jpg":  "Golden hour at the Eiffel Tower. Some moments just land perfectly.",
            "paris_day1_cafe_004.jpg":    "An espresso, a croissant, and absolutely nowhere else to be.",
            "alps_day2_hike_006.jpg":     "Dawn on the trail. The Alps said hello with every breath of cold air.",
            "alps_day2_summit_007.jpg":   "Top of the world. Every step was worth it.",
            "alps_day2_lake_008.jpg":     "Still waters, still mind. The glacial lake held the whole sky.",
            "venice_day3_canal_010.jpg":  "Venice by gondola — the city that moves at the pace of water.",
            "venice_day3_piazza_011.jpg": "San Marco at its grandest. Even the pigeons felt the occasion.",
            "venice_day3_sunset_012.jpg": "The last light over the Rialto. Some trips don't end — they linger."
        }
        # pull filename from prompt
        for fname, cap in captions.items():
            if fname.replace(".jpg", "") in p:
                return cap
        return "A moment worth keeping, quietly perfect in its own way."

    return "Great memories captured — a journey to remember."


def _make_llm():
    """Return a call_llm function: real if llm.py + API key exist, mock otherwise."""
    script_dir = Path(__file__).parent
    llm_path = script_dir / "llm.py"

    if llm_path.exists() and os.environ.get("GEMINI_API_KEY"):
        sys.path.insert(0, str(script_dir))
        try:
            from llm import call_llm as _real
            # quick connectivity probe
            _real("ping", system="reply ok")
            print("  [LLM] Using live Gemini API.")
            return _real
        except Exception as e:
            print(f"  [LLM] API probe failed ({e}). Falling back to mock.")
    else:
        if not llm_path.exists():
            print("  [LLM] llm.py not found — using mock.")
        else:
            print("  [LLM] GEMINI_API_KEY not set — using mock.")

    return _mock_call_llm


# ─────────────────────────────────────────────
# HELPERS
# ─────────────────────────────────────────────

BLUR_THRESHOLD       = 50   # below → flagged as blurry
BRIGHTNESS_THRESHOLD = 35   # below → flagged as low-light
PHOTOS_FILE          = Path(__file__).parent / "sample_photos.json"
DECISIONS_FILE       = Path(__file__).parent / "human_decisions.json"
HTML_OUT             = Path(__file__).parent / "curated_album.html"
MD_OUT               = Path(__file__).parent / "curated_album.md"


def banner(title: str) -> None:
    width = 64
    print("\n" + "═" * width)
    print(f"  {title}")
    print("═" * width)


def sub_banner(title: str) -> None:
    print(f"\n  ── {title} ──")


def load_photos() -> list:
    with open(PHOTOS_FILE, encoding="utf-8") as f:
        return json.load(f)


def ask(prompt: str, default: str = "") -> str:
    """Prompt user; return stripped input or default on blank."""
    try:
        val = input(f"  {prompt} ").strip()
        return val if val else default
    except (EOFError, KeyboardInterrupt):
        print("\n  [interrupted — using default]")
        return default


def wrap(text: str, indent: int = 6) -> str:
    return textwrap.fill(text, width=72, initial_indent=" " * indent,
                         subsequent_indent=" " * indent)


# ─────────────────────────────────────────────
# STAGE 1 — TRIAGE
# ─────────────────────────────────────────────

def stage_triage(photos: list) -> dict:
    """
    Group photos by day+location.
    Flag blurry, low-light, and near-duplicate photos.
    Returns a triage_report dict.
    """
    banner("STAGE 1 — TRIAGE: Grouping & Flagging Photos")

    groups: dict = {}
    for p in photos:
        key = f"{p['day']} | {p['location']}"
        groups.setdefault(key, []).append(p)

    blurry      = [p for p in photos if p["blur_score"]       < BLUR_THRESHOLD]
    low_light   = [p for p in photos if p["brightness_score"] < BRIGHTNESS_THRESHOLD]
    dup_groups: dict = {}
    for p in photos:
        gid = p.get("duplicate_group_id")
        if gid:
            dup_groups.setdefault(gid, []).append(p)

    print(f"\n  Photos loaded     : {len(photos)}")
    print(f"  Groups found      : {len(groups)}")
    print(f"  Blurry shots      : {len(blurry)}  (blur_score < {BLUR_THRESHOLD})")
    print(f"  Low-light shots   : {len(low_light)}  (brightness < {BRIGHTNESS_THRESHOLD})")
    print(f"  Duplicate pairs   : {len(dup_groups)}")

    for key, members in groups.items():
        sub_banner(key)
        for p in members:
            flags = []
            if p["blur_score"]       < BLUR_THRESHOLD:       flags.append("⚠ BLURRY")
            if p["brightness_score"] < BRIGHTNESS_THRESHOLD: flags.append("⚠ LOW-LIGHT")
            if p.get("duplicate_group_id"):                   flags.append(f"⚠ DUP:{p['duplicate_group_id']}")
            flag_str = "  " + "  ".join(flags) if flags else ""
            print(f"    {p['filename']:45s}  blur={p['blur_score']:3d}  bright={p['brightness_score']:3d}{flag_str}")

    if dup_groups:
        print("\n  Duplicate groups detail:")
        for gid, members in dup_groups.items():
            print(f"    {gid}:")
            for p in members:
                print(f"      {p['filename']}  blur={p['blur_score']}")

    return {
        "groups": groups,
        "blurry": [p["filename"] for p in blurry],
        "low_light": [p["filename"] for p in low_light],
        "dup_groups": {gid: [p["filename"] for p in ms] for gid, ms in dup_groups.items()},
    }


# ─────────────────────────────────────────────
# STAGE 2 — AI DRAFT
# ─────────────────────────────────────────────

def stage_ai_draft(photos: list, triage: dict, call_llm) -> dict:
    """
    Ask the LLM to:
      - assign photos to named chapters
      - pick cover photo per chapter
      - decide kept vs. dropped
      - flag subjective choices
    Then ask the LLM for individual captions.
    """
    banner("STAGE 2 — AI DRAFT: LLM Curates Chapters & Captions")

    # Build a compact photo summary for the LLM prompt
    photo_summaries = []
    for p in photos:
        flags = []
        if p["filename"] in triage["blurry"]:     flags.append("BLURRY")
        if p["filename"] in triage["low_light"]:  flags.append("LOW-LIGHT")
        for gid, members in triage["dup_groups"].items():
            if p["filename"] in members:
                flags.append(f"DUPLICATE_GROUP:{gid}")
        flag_str = " [" + ", ".join(flags) + "]" if flags else ""
        photo_summaries.append(
            f"- {p['filename']} | {p['day']} | {p['location']} | "
            f"blur={p['blur_score']} | bright={p['brightness_score']} | "
            f"people={p['people_detected']} | scene={p['scene_description']}{flag_str}"
        )

    chapter_prompt = (
        "You are a photo album curator. Given these vacation photos, "
        "group them into chapters by day and location, pick the best cover photo "
        "for each chapter, decide which photos to keep vs drop (drop blurry, "
        "low-light, and worst duplicate), and flag any subjective choices.\n\n"
        "Photos:\n" + "\n".join(photo_summaries) + "\n\n"
        "Return ONLY valid JSON matching this schema exactly:\n"
        '{"chapters": [{"chapter_title": str, "day": str, "location": str, '
        '"cover_photo": str, "kept_photos": [str], "dropped_photos": [str], '
        '"subjective_flags": [str]}]}'
    )

    print("\n  Asking LLM to plan chapters and pick covers...")
    raw = call_llm(chapter_prompt, system="You are a precise photo album curator. Output valid JSON only.")

    # Parse JSON — handle markdown code fences the LLM sometimes adds
    cleaned = raw.strip()
    if cleaned.startswith("```"):
        lines = cleaned.splitlines()
        cleaned = "\n".join(
            l for l in lines if not l.strip().startswith("```")
        ).strip()

    try:
        chapter_data = json.loads(cleaned)
    except json.JSONDecodeError:
        print("  [warn] LLM returned non-JSON for chapters; using mock fallback.")
        chapter_data = json.loads(_mock_call_llm(chapter_prompt))

    chapters = chapter_data["chapters"]
    print(f"  LLM planned {len(chapters)} chapter(s).")

    # Build filename → photo lookup
    photo_map = {p["filename"]: p for p in photos}

    # Generate captions for ALL kept photos in parallel
    print("\n  Asking LLM to draft captions for kept photos (parallel)...")
    all_kept = [fn for ch in chapters for fn in ch["kept_photos"]]

    def fetch_caption(filename: str) -> tuple:
        photo = photo_map.get(filename, {})
        cap_prompt = (
            f"Write a single warm, vivid caption (max 20 words) for this travel photo.\n"
            f"Filename: {filename}\n"
            f"Scene: {photo.get('scene_description', '')}\n"
            f"Mood hint: {photo.get('emotional_note_hint', '')}\n"
            f"Return only the caption text, no quotes."
        )
        caption = call_llm(cap_prompt, system="You are a warm, creative travel writer.").strip()
        print(f"    {filename}: {caption[:60]}{'...' if len(caption) > 60 else ''}")
        return filename, caption

    from concurrent.futures import ThreadPoolExecutor
    draft_captions: dict = {}
    with ThreadPoolExecutor(max_workers=min(len(all_kept), 5)) as executor:
        for filename, caption in executor.map(fetch_caption, all_kept):
            draft_captions[filename] = caption

    # Print chapter summary
    print("\n  Chapter plan summary:")
    for ch in chapters:
        sub_banner(ch["chapter_title"])
        print(f"    Cover  : {ch['cover_photo']}")
        print(f"    Kept   : {', '.join(ch['kept_photos'])}")
        if ch["dropped_photos"]:
            print(f"    Dropped: {', '.join(ch['dropped_photos'])}")
        if ch["subjective_flags"]:
            for flag in ch["subjective_flags"]:
                print(f"    ⚑ Subjective: {flag}")

    return {
        "chapters": chapters,
        "draft_captions": draft_captions,
        "photo_map": photo_map,
    }


# ─────────────────────────────────────────────
# STAGE 3 — HITL PAUSE
# ─────────────────────────────────────────────

def stage_hitl(draft: dict, triage: dict) -> dict:
    """
    Interactive terminal session:
      (a) Let user pick cover photo per chapter
      (b) Resolve duplicate/flagged conflicts
      (c) Approve or edit each caption
    Save all choices to human_decisions.json.
    """
    banner("STAGE 3 — HITL PAUSE: Your Decisions Required")

    chapters       = draft["chapters"]
    draft_captions = draft["draft_captions"]
    photo_map      = draft["photo_map"]

    human_decisions = {
        "timestamp": datetime.now().isoformat(),
        "chapters": []
    }

    for ch in chapters:
        sub_banner(f"Chapter: {ch['chapter_title']}")

        # ── (a) Cover photo ──────────────────────────────────────
        print(f"\n  AI suggested cover: {ch['cover_photo']}")
        print(f"  Kept photos: {ch['kept_photos']}")
        if ch["subjective_flags"]:
            print("  Subjective flags from AI:")
            for flag in ch["subjective_flags"]:
                print(f"    ⚑ {flag}")

        cover_choice = ask(
            f"  Press ENTER to accept cover [{ch['cover_photo']}], or type another filename:"
        )
        if not cover_choice:
            cover_choice = ch["cover_photo"]
        print(f"  ✔ Cover set to: {cover_choice}")

        # ── (b) Duplicate/flagged conflicts ──────────────────────
        resolved_kept = list(ch["kept_photos"])

        # Find duplicates within this chapter
        chapter_dup_groups: dict = {}
        for fn in ch["kept_photos"] + ch.get("dropped_photos", []):
            p = photo_map.get(fn, {})
            gid = p.get("duplicate_group_id")
            if gid:
                chapter_dup_groups.setdefault(gid, []).append(fn)

        for gid, pair in chapter_dup_groups.items():
            if len(pair) < 2:
                continue
            print(f"\n  Duplicate conflict [{gid}]:")
            for i, fn in enumerate(pair):
                p = photo_map.get(fn, {})
                print(f"    [{i+1}] {fn}  blur={p.get('blur_score','?')}  bright={p.get('brightness_score','?')}")
                print(wrap(p.get("scene_description", ""), indent=8))

            choice = ask(f"  Keep which? Enter 1 or 2 (default: 1):", default="1")
            keep_idx = (int(choice) - 1) if choice in ("1", "2") else 0
            keep_fn  = pair[keep_idx]
            drop_fn  = pair[1 - keep_idx]

            if drop_fn in resolved_kept:
                resolved_kept.remove(drop_fn)
            if keep_fn not in resolved_kept:
                resolved_kept.append(keep_fn)
            print(f"  ✔ Keeping: {keep_fn}  |  Dropping: {drop_fn}")

        # Show flagged (blurry/low-light) that are still in kept list
        problem_in_kept = [
            fn for fn in resolved_kept
            if fn in triage["blurry"] or fn in triage["low_light"]
        ]
        for fn in problem_in_kept:
            issues = []
            if fn in triage["blurry"]:     issues.append("BLURRY")
            if fn in triage["low_light"]:  issues.append("LOW-LIGHT")
            print(f"\n  ⚠ '{fn}' is flagged [{', '.join(issues)}].")
            choice = ask("  Keep it anyway? (y/n, default: n):", default="n")
            if choice.lower() != "y":
                resolved_kept.remove(fn)
                print(f"  ✔ Removed {fn} from album.")
            else:
                print(f"  ✔ Keeping {fn} as requested.")

        # ── (c) Caption review ───────────────────────────────────
        print(f"\n  Review captions for kept photos:")
        approved_captions: dict = {}

        for fn in resolved_kept:
            draft_cap = draft_captions.get(fn, "A moment worth keeping.")
            print(f"\n    Photo : {fn}")
            print(f"    Draft : {draft_cap}")
            edit = ask("    Press ENTER to approve, or type a new caption:")
            approved_captions[fn] = edit if edit else draft_cap
            status = "edited" if edit else "approved"
            print(f"    ✔ Caption {status}.")

        human_decisions["chapters"].append({
            "chapter_title": ch["chapter_title"],
            "day":           ch.get("day", ""),
            "location":      ch.get("location", ""),
            "cover_photo":   cover_choice,
            "kept_photos":   resolved_kept,
            "captions":      approved_captions,
        })

    # Save to file
    with open(DECISIONS_FILE, "w", encoding="utf-8") as f:
        json.dump(human_decisions, f, indent=2, ensure_ascii=False)

    print(f"\n  ✔ All decisions saved to {DECISIONS_FILE.name}")
    return human_decisions


# ─────────────────────────────────────────────
# STAGE 4 — EXPORT
# ─────────────────────────────────────────────

def stage_export(decisions: dict, photo_map: dict) -> None:
    """Generate curated_album.html and curated_album.md from approved decisions."""
    banner("STAGE 4 — EXPORT: Generating Album Files")

    chapters   = decisions["chapters"]
    generated  = decisions.get("timestamp", datetime.now().isoformat())[:19].replace("T", " ")
    total_kept = sum(len(ch["kept_photos"]) for ch in chapters)

    # ── HTML ─────────────────────────────────────────────────────
    html_parts = [
        "<!DOCTYPE html>",
        '<html lang="en">',
        "<head>",
        '  <meta charset="UTF-8">',
        '  <meta name="viewport" content="width=device-width, initial-scale=1.0">',
        "  <title>Curated Photo Album</title>",
        "  <style>",
        "    body { font-family: Georgia, serif; max-width: 860px; margin: 0 auto; "
        "           padding: 2rem; background: #faf9f7; color: #2c2c2c; }",
        "    h1   { text-align: center; font-size: 2rem; letter-spacing: .05em; }",
        "    .meta { text-align: center; color: #888; font-size: .85rem; "
        "            margin-bottom: 2rem; }",
        "    h2   { border-bottom: 2px solid #d4a96a; padding-bottom: .3rem; "
        "           color: #5a3e28; }",
        "    .chapter { margin-bottom: 3rem; }",
        "    .cover-label { font-size: .75rem; font-weight: bold; color: #d4a96a; "
        "                   text-transform: uppercase; letter-spacing: .1em; }",
        "    .photo-card { border: 1px solid #e0d9d0; border-radius: 8px; "
        "                  padding: 1rem; margin: 1rem 0; background: #fff; }",
        "    .photo-card.cover { border-color: #d4a96a; border-width: 2px; }",
        "    .filename { font-family: monospace; font-size: .8rem; color: #999; }",
        "    .caption { margin-top: .5rem; font-style: italic; color: #444; }",
        "    .scene { font-size: .85rem; color: #777; margin-top: .4rem; }",
        "    footer { text-align: center; color: #aaa; font-size: .8rem; "
        "             margin-top: 3rem; border-top: 1px solid #e0d9d0; "
        "             padding-top: 1rem; }",
        "  </style>",
        "</head>",
        "<body>",
        "  <h1>✦ Curated Photo Album ✦</h1>",
        f'  <p class="meta">Generated {generated} &nbsp;|&nbsp; '
        f"{len(chapters)} chapters &nbsp;|&nbsp; {total_kept} photos</p>",
    ]

    for ch in chapters:
        html_parts += [
            '  <div class="chapter">',
            f"    <h2>{ch['chapter_title']}</h2>",
        ]
        for fn in ch["kept_photos"]:
            is_cover = fn == ch["cover_photo"]
            card_cls = "photo-card cover" if is_cover else "photo-card"
            caption  = ch["captions"].get(fn, "")
            scene    = photo_map.get(fn, {}).get("scene_description", "")
            cover_lbl = '<span class="cover-label">★ Cover Photo</span><br>' if is_cover else ""
            html_parts += [
                f'    <div class="{card_cls}">',
                f"      {cover_lbl}",
                f'      <div class="filename">{fn}</div>',
                f'      <div class="caption">{caption}</div>',
                f'      <div class="scene">{scene}</div>',
                "    </div>",
            ]
        html_parts.append("  </div>")

    html_parts += [
        "  <footer>AI Photo Album &amp; Memory Curator — HITL Workflow</footer>",
        "</body>",
        "</html>",
    ]

    html_text = "\n".join(html_parts)
    with open(HTML_OUT, "w", encoding="utf-8") as f:
        f.write(html_text)
    print(f"  ✔ HTML written  → {HTML_OUT.name}")

    # ── Markdown ─────────────────────────────────────────────────
    md_lines = [
        "# ✦ Curated Photo Album ✦",
        "",
        f"_Generated: {generated} | {len(chapters)} chapters | {total_kept} photos_",
        "",
    ]

    for ch in chapters:
        md_lines += [
            f"## {ch['chapter_title']}",
            "",
        ]
        for fn in ch["kept_photos"]:
            is_cover = fn == ch["cover_photo"]
            caption  = ch["captions"].get(fn, "")
            scene    = photo_map.get(fn, {}).get("scene_description", "")
            cover_tag = " ⭐ **Cover**" if is_cover else ""
            md_lines += [
                f"### `{fn}`{cover_tag}",
                "",
                f"_{caption}_",
                "",
                f"> {scene}",
                "",
            ]

    md_lines += [
        "---",
        "_AI Photo Album & Memory Curator — HITL Workflow_",
    ]

    md_text = "\n".join(md_lines)
    with open(MD_OUT, "w", encoding="utf-8") as f:
        f.write(md_text)
    print(f"  ✔ Markdown written → {MD_OUT.name}")

    print(f"\n  Album summary: {len(chapters)} chapters, {total_kept} photos kept.")
    print("  Open curated_album.html in a browser to view your album.")


# ─────────────────────────────────────────────
# MAIN
# ─────────────────────────────────────────────

def main() -> None:
    banner("AI PHOTO ALBUM & MEMORY CURATOR  —  HITL Workflow")
    print("  Zero-dependency CLI | stdlib only | Gemini + mock fallback")

    if not PHOTOS_FILE.exists():
        print(f"\n  ERROR: {PHOTOS_FILE} not found. Run from the project directory.")
        sys.exit(1)

    call_llm = _make_llm()
    photos   = load_photos()

    # Stage 1
    triage = stage_triage(photos)

    # Stage 2
    draft = stage_ai_draft(photos, triage, call_llm)

    # Stage 3
    decisions = stage_hitl(draft, triage)

    # Stage 4
    stage_export(decisions, draft["photo_map"])

    banner("WORKFLOW COMPLETE")
    print("  Files written:")
    print(f"    {DECISIONS_FILE.name}")
    print(f"    {HTML_OUT.name}")
    print(f"    {MD_OUT.name}")
    print()


if __name__ == "__main__":
    main()
