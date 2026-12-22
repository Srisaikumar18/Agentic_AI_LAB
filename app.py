"""
app.py — MemoryLens: AI Photo Album & Memory Curator
Flask web interface for the HITL curation workflow.

Run:  python app.py
Then open: http://127.0.0.1:5000
"""

import json
import os
import threading
from datetime import datetime
from pathlib import Path

from flask import Flask, render_template, request, redirect, url_for, session, send_file, send_from_directory

# ── Import curator logic ──────────────────────────────────────────────────────
import sys
sys.path.insert(0, str(Path(__file__).parent))

from hitl_photo_curator import (
    _make_llm,
    _mock_call_llm,
    load_photos,
    stage_triage,
    stage_ai_draft,
    stage_export,
    BLUR_THRESHOLD,
    BRIGHTNESS_THRESHOLD,
    DECISIONS_FILE,
    HTML_OUT,
    MD_OUT,
)

# ── App setup ─────────────────────────────────────────────────────────────────
app = Flask(__name__)
app.secret_key = "memorylens-hitl-secret-2024"

BASE_DIR = Path(__file__).parent

# In-memory state (single-user demo; sufficient for a staff demo)
STATE: dict = {}

# Background job tracker: {"status": "running"|"done"|"error", "error": str}
JOB: dict = {"status": "idle"}


def get_llm():
    """Resolve LLM once and cache in STATE."""
    if "llm" not in STATE:
        STATE["llm"] = _make_llm()
    return STATE["llm"]


def llm_mode_label() -> str:
    api_key = os.environ.get("GEMINI_API_KEY", "")
    return "live" if api_key else "mock"


def photos_available() -> set:
    """Return set of filenames that exist in the photos/ folder."""
    folder = BASE_DIR / "photos"
    if not folder.exists():
        return set()
    return {f.name for f in folder.iterdir() if f.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")}


# ── Routes ────────────────────────────────────────────────────────────────────

@app.route("/")
def index():
    photos = load_photos()
    return render_template(
        "index.html",
        stage=0,
        photo_count=len(photos),
        llm_mode=llm_mode_label(),
        available_photos=photos_available(),
    )


# ── Stage 1: Triage ───────────────────────────────────────────────────────────

@app.route("/run-triage", methods=["POST"])
def run_triage():
    photos = load_photos()

    def _job():
        JOB["status"] = "running"
        JOB["message"] = "Grouping photos and detecting issues..."
        try:
            triage = stage_triage(photos)
            STATE["photos"] = photos
            STATE["triage"] = triage
            for p in photos:
                p["dup_id"] = p.get("duplicate_group_id") or ""
            JOB["status"] = "done"
            JOB["redirect"] = "/triage"
        except Exception as e:
            JOB["status"] = "error"
            JOB["error"] = str(e)

    JOB.clear()
    t = threading.Thread(target=_job, daemon=True)
    t.start()
    return render_template("loading.html", stage=1,
                           message="Analysing your photos...",
                           detail="Grouping by day, detecting blurry and duplicate shots.",
                           poll_url="/job-status")


@app.route("/triage")
def triage_page():
    """Re-render triage from cached state (back-button support)."""
    if "triage" not in STATE:
        return redirect(url_for("index"))
    triage = STATE["triage"]
    photos = STATE["photos"]
    for p in photos:
        p["dup_id"] = p.get("duplicate_group_id") or ""
    return render_template(
        "triage.html",
        stage=1,
        groups=triage["groups"],
        blurry=triage["blurry"],
        low_light=triage["low_light"],
        available_photos=photos_available(),
        stats={
            "total":     len(photos),
            "groups":    len(triage["groups"]),
            "blurry":    len(triage["blurry"]),
            "low_light": len(triage["low_light"]),
            "dup_pairs": len(triage["dup_groups"]),
        },
    )


# ── Stage 2: AI Draft ─────────────────────────────────────────────────────────

@app.route("/run-ai-draft", methods=["POST"])
def run_ai_draft():
    if "photos" not in STATE or "triage" not in STATE:
        return redirect(url_for("index"))

    def _job():
        JOB["status"] = "running"
        JOB["message"] = "AI is planning chapters and writing captions..."
        try:
            call_llm = get_llm()
            draft = stage_ai_draft(STATE["photos"], STATE["triage"], call_llm)
            STATE["draft"] = draft
            JOB["status"] = "done"
            JOB["redirect"] = "/ai-draft"
        except Exception as e:
            JOB["status"] = "error"
            JOB["error"] = str(e)

    JOB.clear()
    t = threading.Thread(target=_job, daemon=True)
    t.start()
    return render_template("loading.html", stage=2,
                           message="AI is curating your album...",
                           detail="Planning chapters, selecting covers, and writing captions for all photos in parallel.",
                           poll_url="/job-status")


@app.route("/job-status")
def job_status():
    """Polled by the loading page every second."""
    from flask import jsonify
    return jsonify({
        "status":   JOB.get("status", "idle"),
        "redirect": JOB.get("redirect", ""),
        "error":    JOB.get("error", ""),
    })


@app.route("/ai-draft")
def ai_draft_page():
    if "draft" not in STATE:
        return redirect(url_for("index"))
    draft = STATE["draft"]
    return render_template(
        "ai_draft.html",
        stage=2,
        chapters=draft["chapters"],
        draft_captions=draft["draft_captions"],
        available_photos=photos_available(),
    )


# ── Stage 3: Review (HITL) ────────────────────────────────────────────────────

@app.route("/review")
def review_page():
    if "draft" not in STATE or "triage" not in STATE:
        return redirect(url_for("index"))

    draft   = STATE["draft"]
    triage  = STATE["triage"]
    chapters = draft["chapters"]
    photo_map = draft["photo_map"]

    # Build per-chapter duplicate conflict and flagged lists for the template
    enriched = []
    for ch in chapters:
        all_fns = ch["kept_photos"] + ch.get("dropped_photos", [])

        # Duplicate pairs that span kept+dropped within this chapter
        seen_gids: set = set()
        dup_conflicts = []
        for fn in all_fns:
            p   = photo_map.get(fn, {})
            gid = p.get("duplicate_group_id")
            if gid and gid not in seen_gids:
                pair = triage["dup_groups"].get(gid, [])
                if len(pair) >= 2:
                    dup_conflicts.append({"gid": gid, "pair": pair})
                seen_gids.add(gid)

        # Flagged photos currently in the kept list
        flagged_in_kept = [
            fn for fn in ch["kept_photos"]
            if fn in triage["blurry"] or fn in triage["low_light"]
        ]

        enriched.append({**ch,
                         "dup_conflicts":    dup_conflicts,
                         "flagged_in_kept":  flagged_in_kept})

    return render_template(
        "review.html",
        stage=3,
        chapters=enriched,
        draft_captions=draft["draft_captions"],
        photo_map=photo_map,
        blurry=triage["blurry"],
        low_light=triage["low_light"],
        available_photos=photos_available(),
    )


# ── Stage 4: Save decisions & Export ─────────────────────────────────────────

@app.route("/save-decisions", methods=["POST"])
def save_decisions():
    if "draft" not in STATE:
        return redirect(url_for("index"))

    f        = request.form
    draft    = STATE["draft"]
    triage   = STATE["triage"]
    photo_map = draft["photo_map"]

    chapter_count = int(f.get("chapter_count", 0))
    decisions_chapters = []

    for ci in range(chapter_count):
        title    = f.get(f"chapter_title_{ci}", "")
        day      = f.get(f"chapter_day_{ci}", "")
        location = f.get(f"chapter_location_{ci}", "")
        cover    = f.get(f"cover_{ci}", "")

        # Start from the AI-suggested kept list for this chapter
        kept_raw = f.get(f"kept_photos_{ci}", "")
        kept     = [fn for fn in kept_raw.split(",") if fn]

        # ── Resolve duplicate choices ────────────────────────────
        dup_gids_raw = f.get(f"dup_gids_{ci}", "")
        dup_gids     = [g for g in dup_gids_raw.split(",") if g]

        for gid in dup_gids:
            pair_raw = f.get(f"dup_pair_{ci}_{gid}", "")
            pair     = [fn for fn in pair_raw.split(",") if fn]
            chosen   = f.get(f"dup_{ci}_{gid}", pair[0] if pair else "")
            # Drop every pair member except the chosen one
            for fn in pair:
                if fn != chosen and fn in kept:
                    kept.remove(fn)
            if chosen and chosen not in kept:
                kept.append(chosen)

        # ── Resolve flagged keep/remove choices ──────────────────
        flag_count = int(f.get(f"flag_count_{ci}", 0))
        for fi in range(flag_count):
            fn     = f.get(f"flag_fn_{ci}_{fi}", "")
            choice = f.get(f"flag_{ci}_{fi}", "remove")
            if choice == "remove" and fn in kept:
                kept.remove(fn)

        # ── Collect captions ─────────────────────────────────────
        captions: dict = {}
        for fn in kept:
            cap = f.get(f"caption_{ci}_{fn}", "").strip()
            captions[fn] = cap if cap else draft["draft_captions"].get(fn, "")

        # Fallback cover if chosen cover was removed
        if cover not in kept and kept:
            cover = kept[0]

        decisions_chapters.append({
            "chapter_title": title,
            "day":           day,
            "location":      location,
            "cover_photo":   cover,
            "kept_photos":   kept,
            "captions":      captions,
        })

    human_decisions = {
        "timestamp": datetime.now().isoformat(),
        "chapters":  decisions_chapters,
    }

    # Save JSON
    with open(DECISIONS_FILE, "w", encoding="utf-8") as fh:
        json.dump(human_decisions, fh, indent=2, ensure_ascii=False)

    # Run export (HTML + MD)
    stage_export(human_decisions, photo_map)

    STATE["decisions"] = human_decisions

    return redirect(url_for("album_page"))


@app.route("/album")
def album_page():
    if "decisions" not in STATE:
        return redirect(url_for("index"))

    decisions = STATE["decisions"]
    photo_map = STATE["draft"]["photo_map"]
    total_kept = sum(len(ch["kept_photos"]) for ch in decisions["chapters"])

    return render_template(
        "album.html",
        stage=4,
        chapters=decisions["chapters"],
        photo_map=photo_map,
        total_kept=total_kept,
        timestamp=decisions.get("timestamp", ""),
        available_photos=photos_available(),
    )


@app.route("/photos/<path:filename>")
def serve_photo(filename):
    """Serve real images from the photos/ folder."""
    photos_dir = BASE_DIR / "photos"
    return send_from_directory(photos_dir, filename)


@app.route("/download-html")
def download_html():
    if not HTML_OUT.exists():
        return "Album not generated yet.", 404
    return send_file(HTML_OUT, as_attachment=True, download_name="curated_album.html")


# ── Entry point ───────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("\n  MemoryLens — AI Photo Album Curator")
    print("  ─────────────────────────────────────")
    print(f"  LLM mode : {'Live Gemini API' if os.environ.get('GEMINI_API_KEY') else 'Mock (set GEMINI_API_KEY for live)'}")
    print(f"  Photos   : {BASE_DIR / 'sample_photos.json'}")
    print("  Open     : http://127.0.0.1:5000\n")
    app.run(debug=True, port=5000)
