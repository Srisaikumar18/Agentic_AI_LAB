"""
main.py — Entry point for the AI Photo Album & Memory Curator
Run with:  python main.py
"""

import os
import sys
from pathlib import Path

# ── Pre-flight checks ────────────────────────────────────────────────────────

REQUIRED_FILES = ["sample_photos.json", "hitl_photo_curator.py", "llm.py"]

def preflight() -> None:
    base = Path(__file__).parent
    missing = [f for f in REQUIRED_FILES if not (base / f).exists()]
    if missing:
        print("[ERROR] Missing required files:")
        for f in missing:
            print(f"  - {f}")
        sys.exit(1)

    api_key = os.environ.get("GEMINI_API_KEY")
    print("=" * 64)
    print("  AI Photo Album & Memory Curator")
    print("=" * 64)
    print(f"  GEMINI_API_KEY : {'SET (live Gemini API)' if api_key else 'NOT SET (mock LLM will be used)'}")
    print(f"  Photos file    : sample_photos.json")
    print(f"  Working dir    : {base}")
    print("=" * 64)
    print()

# ── Run ──────────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    preflight()
    from hitl_photo_curator import main
    main()
