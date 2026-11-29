"""Model serving.

``ml/nhanes_mapping.py`` at the repository root is the single source of truth for
features, questions and encoding conventions. Rather than vendor a second copy
here (which would be free to drift), we put that directory on ``sys.path`` once
and import it. The Dockerfile copies ``ml/`` for the same reason.
"""

from __future__ import annotations

import sys

from app.config import ROOT

_ML_DIR = ROOT / "ml"
if _ML_DIR.is_dir() and str(_ML_DIR) not in sys.path:
    sys.path.insert(0, str(_ML_DIR))
