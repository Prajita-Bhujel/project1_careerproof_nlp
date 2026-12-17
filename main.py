"""Vercel entry point.

Vercel's FastAPI preset looks for a FastAPI instance named ``app`` in a
root ``main.py``. The application itself lives in ``backend/careerproof``;
this file only puts ``backend`` on the import path and re-exports it.

Locally you do not need this file: run ``python -m careerproof`` from
``backend/`` instead.
"""

import sys
from pathlib import Path

_BACKEND = Path(__file__).resolve().parent / "backend"
if str(_BACKEND) not in sys.path:
    sys.path.insert(0, str(_BACKEND))

from careerproof.main import app  # noqa: E402

__all__ = ["app"]
