"""Import the production estimate from backend/app/services/eta.py.

The simulator must measure the code that ships, not a copy of it, so it puts the backend folder
on the import path. eta.py has no imports outside the standard library.
"""

import sys
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2] / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.services import eta  # noqa: E402

__all__ = ["eta"]
