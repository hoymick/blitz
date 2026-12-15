"""Compatibility shim: `uvicorn app:app` keeps working from the repo root."""

from blitz.web import app  # noqa: F401
