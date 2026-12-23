"""Scene composition and export.

VScene manages elements and renders frames for animation:
- BaseVScene: What every scene offers; base class of the three below
- VScene: Container for VElements with rendering and frame generation
- VSceneExporter: Exports scenes to SVG, PNG, PDF, MP4, GIF
- VSceneSequence: Sequence multiple VScenes with transitions
- VSceneComposite: Spatial composition of multiple scenes (horizontal/vertical stacking)
- RenderSession: Saves drawing the same thing again in the frames of one run
- CameraState: State for animated scene-level camera transforms
"""

from svan2d.core.enums import Origin

from .base_vscene import BaseVScene
from .camera_state import CameraState
from .render_session import RenderSession
from .vscene import VScene
from .vscene_composite import VSceneComposite
from .vscene_exporter import VSceneExporter
from .vscene_sequence import VSceneSequence

__all__ = [
    "Origin",
    "BaseVScene",
    "VScene",
    "VSceneExporter",
    "VSceneSequence",
    "VSceneComposite",
    "CameraState",
    "RenderSession",
]
