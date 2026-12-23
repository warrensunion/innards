"""Which implementation of each stage the pipeline uses.

To put a better version into service, change its line here. The simple versions stay as the baseline to beat.
"""

from .simple.advise import advise
from .simple.dynamics import fit_dynamics, measure_dynamics
from .simple.generate import make_clip
from .simple.listen import listen
from .simple.search import candidates
from .simple.sound import synthesize
from .simple.track import track
from .simple.twin import build
from .simple.weigh import weigh

__all__ = [
    "advise",
    "build",
    "candidates",
    "fit_dynamics",
    "listen",
    "make_clip",
    "measure_dynamics",
    "synthesize",
    "track",
    "weigh",
]
