"""Vercel entrypoint for the Chakravyuh API.

Vercel's Python runtime looks for an ASGI `app` object in a root-level
main.py, so this file just re-exports the FastAPI app from mock_api/app.py.
It mirrors the old Railway start command
(`uvicorn app:app --app-dir mock_api`), which also put mock_api/ on the path.

Local dev is unchanged: `PYTHONPATH=. uvicorn mock_api.app:app --port 8000`
(or ./start.sh) still works, and `uvicorn main:app` works too.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "mock_api"))

from app import app  # noqa: E402,F401
