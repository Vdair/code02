#!/usr/bin/env python3
"""Cross-host episode quality & portability checker (AGENTS.md gatekeeper).

Gate 1: >=3 real scenes (5 for >=120s), each <=40% of runtime, phone_cu/plain excluded.
Gate 2: mandatory card-draw segment (fx.type == dossier_cards, shared/card_draw.py).
Gate 3: rhythm — every non-card shot <=8s; median shot length is reported and warned above 4s.
Gate 4: cross-host portability (no hardcoded host paths in film.json/custom.py).
Cast-library usage is reported, not required.

Usage:
    .venv/bin/python scripts/check_episode.py episodes/<name>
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
    spans = []
    for idx, s in enumerate(shots):
        t0 = shot_start_s(s)
        t1 = shot_start_s(shots[idx + 1]) if idx + 1 < len(shots) else duration
        span = max(0.0, t1 - t0)
        set_name = s.get("set", "")
        card = is_card_shot(s)
        spans.append((s.get("id", f"#{idx + 1}"), span, card))
        if set_name in NON_REAL_SETS or card:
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

    # Gate 2: mandatory card-draw segment (new shared parameterised FX).
    card_spans = [(sid, sp) for sid, sp, card in spans if card]
    new_card = any(
        fx.get("type") == "dossier_cards"
        for s in shots for fx in s.get("fx", [])
    )
    if not card_spans:
        errors.append("Missing card-draw segment: add a shot with fx.type='dossier_cards' (shared/card_draw.py).")
    elif not new_card:
        errors.append("Card-draw segment uses the legacy prototype; switch to fx.type='dossier_cards' (shared/card_draw.py).")

    # Gate 3: rhythm.
    non_card = [(sid, sp) for sid, sp, card in spans if not card]
    long_shots = [(sid, sp) for sid, sp in non_card if sp > 8.0]
    for sid, sp in long_shots:
        errors.append(f"Shot '{sid}' runs {sp:.1f}s (> 8s cap, AGENTS.md visual-change rule).")
    warnings = []
    if non_card:
        ordered = sorted(sp for _, sp in non_card)
        mid = len(ordered) // 2
        median = ordered[mid] if len(ordered) % 2 else (ordered[mid - 1] + ordered[mid]) / 2
        print(f"Rhythm: median non-card shot {median:.2f}s, longest {max(ordered):.2f}s")
        if median > 4.0:
            warnings.append(f"Median non-card shot {median:.2f}s > 4.0s — consider shorter cuts.")
    else:
        print("Rhythm: no non-card shots")
    print("Card-draw: " + (", ".join(f"{sid}={sp:.1f}s" for sid, sp in card_spans) if card_spans else "none"))

    # Cast library usage (reported, not enforced: custom cast is allowed).
    cast = film.get("cast") or {}
    lib_path = REPO_ROOT / "characters" / "cast.json"
    if isinstance(cast, dict) and cast and lib_path.is_file():
        try:
            lib = json.loads(lib_path.read_text(encoding="utf-8"))
        except Exception:
            lib = {}
        matched = 0
        for look in cast.values():
            if not isinstance(look, dict):
                continue
            keys = [k for k in look.keys() if k not in ("name", "note")]
            if any(all(lib.get(cid, {}).get(k) == look[k] for k in keys) for cid in lib if isinstance(lib.get(cid), dict)):
                matched += 1
        print(f"Cast library: {matched}/{len(cast)} cast members match characters/cast.json (not required)")

    # Portability scan on film.json and custom.py
    for fname in ("film.json", "custom.py"):
        fpath = ep / fname
        if fpath.is_file():
            txt = fpath.read_text(encoding="utf-8")
            if HARDCODED_PATH_RE.search(txt):
                errors.append(f"Hardcoded host path found in {fname}.")

    for w in warnings:
        print("WARN:", w)

    if errors:
        print("FAIL:")
        for e in errors:
            print("  -", e)
        return 1

    print("PASS: scene richness, card-draw segment, rhythm, duration balance, and cross-host portability checks passed.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
