#!/usr/bin/env python3
"""Cross-host episode quality & portability checker (AGENTS.md gatekeeper).

Usage:
    .venv/bin/python scripts/check_episode.py episodes/triangulation
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from shared.fonts import font_status  # noqa: E402

NON_REAL_SETS = {"phone_cu", "plain"}
HARDCODED_PATH_RE = re.compile(r"(/Users/|/home/[a-zA-Z0-9_-]+|[A-Za-z]:\\)")


def is_card_shot(shot: dict) -> bool:
    for fx in shot.get("fx", []):
        if fx.get("type") in {"card_draw", "dossier_cards"}:
            return True
    return False


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: check_episode.py <episode_dir>")
        return 2
    ep = Path(sys.argv[1]).resolve()
    film_path = ep / "film.json"
    if not film_path.is_file():
        print(f"ERROR: missing {film_path}")
        return 1

    film = json.loads(film_path.read_text(encoding="utf-8"))
    duration = float(film.get("music", {}).get("seconds", 0))
    fps = float(film.get("fps", 60))
    shots = film.get("shots", [])

    # Approximate shot ranges using cue pos if timing.json isn't present.
    cue_pos = {c["id"]: float(c.get("pos", 0.0)) for c in film.get("cues", [])}
    timing_file = ep / "runs"
    cue_frames = {}
    if timing_file.is_dir():
        runs = sorted(p for p in timing_file.iterdir() if p.is_dir() and (p / "cues.csv").is_file())
        if runs:
            lines = (runs[-1] / "cues.csv").read_text(encoding="utf-8").splitlines()[1:]
            for ln in lines:
                parts = ln.split(",")
                if len(parts) >= 4:
                    cue_frames[parts[3]] = float(parts[2])

    def shot_start_s(s: dict) -> float:
        fr = s.get("from", "open")
        if fr in cue_frames:
            return cue_frames[fr]
        return cue_pos.get(fr, 0.0) * duration

    real_dur = {}
    real_total = 0.0
    for idx, s in enumerate(shots):
        t0 = shot_start_s(s)
        t1 = shot_start_s(shots[idx + 1]) if idx + 1 < len(shots) else duration
        span = max(0.0, t1 - t0)
        set_name = s.get("set", "")
        if set_name in NON_REAL_SETS or is_card_shot(s):
            continue
        real_dur[set_name] = real_dur.get(set_name, 0.0) + span
        real_total += span

    print(f"Episode: {ep.name} | duration: {duration:.1f}s | shots: {len(shots)} | fps: {int(fps)}")
    print(f"Real sets ({len(real_dur)}): " + ", ".join(f"{k}={v:.2f}s ({v / max(duration, 1e-6) * 100:.1f}%)" for k, v in real_dur.items()))
    print(f"Font resolver: {font_status()}")

    errors = []
    min_sets = 5 if duration >= 120 else 3
    if len(real_dur) < min_sets:
        errors.append(f"Real scenes {len(real_dur)} < required {min_sets} (phone_cu/plain/card_draw excluded).")

    for k, v in real_dur.items():
        share = v / max(duration, 1e-6)
        if share > 0.40:
            errors.append(f"Set '{k}' occupies {share * 100:.1f}% (> 40% cap).")

    # Portability scan on film.json and custom.py
    for fname in ("film.json", "custom.py"):
        fpath = ep / fname
        if fpath.is_file():
            txt = fpath.read_text(encoding="utf-8")
            if HARDCODED_PATH_RE.search(txt):
                errors.append(f"Hardcoded host path found in {fname}.")

    if errors:
        print("FAIL:")
        for e in errors:
            print("  -", e)
        return 1

    print("PASS: scene richness, duration balance, and cross-host portability checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
