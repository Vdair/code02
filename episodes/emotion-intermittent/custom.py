"""Episode-local FX: borrow the standalone card-burst renderer.

The card sequence is drawn as a complete 1920x1080 frame and pasted onto the
engine canvas, so the engine only has to give it a shot window and a music cue.
"""
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from card_render import Renderer

_renderer = None


def card_draw(ctx, f, spec):
    global _renderer
    if _renderer is None:
        _renderer = Renderer()
    # The prototype's burst is at t=5.17.  Pin that to the reveal cue so the
    # burst stays on the musical drop even if the shot start moves a little.
    t = 5.17 + (f - ctx.t(spec.get('at', 'reveal'))) / ctx.fps
    if t < 1.13 or t > 9.98:
        return
    frame = _renderer.frame(float(t)).convert('RGB')
    if frame.size != ctx.im.size:
        frame = frame.resize(ctx.im.size, Image.Resampling.LANCZOS)
    ctx.im.paste(frame, (0, 0))


card_draw.phase = 'post'
FX = {'card_draw': card_draw}
# v2: card copy uses “他使用的心理学技巧是”; bump custom.py so the shot cache re-renders.
