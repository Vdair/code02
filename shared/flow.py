"""Repo-wide shared FX registry.

The engine loads this module automatically for every episode (see
``engine/film.py::_shared``), so a single ``film.json`` can reference these
``fx`` types without per-episode boilerplate.  An episode's own ``custom.py``
is loaded afterwards and may override any name here.
"""
from .backdrop import backdrop_plate
from .camera_moves import (
    crash_zoom_punch,
    dutch_tilt,
    freeze_pulse,
    glitch_jolt,
    handheld,
    hit_shake,
    iris_focus,
    letterbox_snap,
    pullback_reveal,
    punch_zoom,
    rack_focus,
    slow_creep,
    split_flash,
    whip_pan,
)
from .card_draw import dossier_cards
from .char_sprites import char_portrait
from .concept_fx import mirror_crack, rose_dagger, seesaw_power
from .fx_grade import cinema_grade, light_beam, spot_glow
from .hoover_fx import calendar_loop, vortex_pull
from .rig_actors import rig_actor
from .shotcraft_fx import (
    before_after_slider,
    circle_match_iris,
    doc_typewriter,
    grain_dissolve,
    scan_bracket_sweep,
    spotlight_sweep,
)
from .ui_chat import compare_cards, dark_chat

FX = {
    # card-draw: chest burst -> fan -> sweep -> zoom -> concept title
    "dossier_cards": dossier_cards,
    # character layer
    "rig_actor": rig_actor,
    "char_portrait": char_portrait,
    # background plate (bg phase)
    "backdrop_plate": backdrop_plate,
    # chat / comparison cards
    "dark_chat": dark_chat,
    "compare_cards": compare_cards,
    # visual metaphor story FX
    "rose_dagger": rose_dagger,
    "seesaw_power": seesaw_power,
    "mirror_crack": mirror_crack,
    # cinema camera moves library (14 recipes; catalog: shared/camera_recipes.json)
    "punch_zoom": punch_zoom,
    "crash_zoom_punch": crash_zoom_punch,
    "slow_creep": slow_creep,
    "pullback_reveal": pullback_reveal,
    "hit_shake": hit_shake,
    "whip_pan": whip_pan,
    "dutch_tilt": dutch_tilt,
    "handheld": handheld,
    "rack_focus": rack_focus,
    "iris_focus": iris_focus,
    "split_flash": split_flash,
    "glitch_jolt": glitch_jolt,
    "letterbox_snap": letterbox_snap,
    "freeze_pulse": freeze_pulse,
    # Shotcraft-ported storytelling FX (6 recipes)
    "spotlight_sweep": spotlight_sweep,
    "scan_bracket_sweep": scan_bracket_sweep,
    "circle_match_iris": circle_match_iris,
    "before_after_slider": before_after_slider,
    "doc_typewriter": doc_typewriter,
    "grain_dissolve": grain_dissolve,
    # Hoovering / emotional reset metaphors
    "vortex_pull": vortex_pull,
    "calendar_loop": calendar_loop,
    # grading & light
    "cinema_grade": cinema_grade,
    "light_beam": light_beam,
    "spot_glow": spot_glow,
}
