"""Repo-wide shared FX registry.

The engine loads this module automatically for every episode (see
``engine/film.py::_shared``), so a single ``film.json`` can reference these
``fx`` types without per-episode boilerplate.  An episode's own ``custom.py``
is loaded afterwards and may override any name here.
"""
from .backdrop import backdrop_plate
from .camera_moves import dutch_tilt, handheld, hit_shake, punch_zoom, whip_pan
from .card_draw import dossier_cards
from .char_sprites import char_portrait
from .concept_fx import mirror_crack, rose_dagger, seesaw_power
from .fx_grade import cinema_grade, light_beam, spot_glow
from .rig_actors import rig_actor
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
    # cinema camera moves library
    "punch_zoom": punch_zoom,
    "hit_shake": hit_shake,
    "whip_pan": whip_pan,
    "dutch_tilt": dutch_tilt,
    "handheld": handheld,
    # grading & light
    "cinema_grade": cinema_grade,
    "light_beam": light_beam,
    "spot_glow": spot_glow,
}
