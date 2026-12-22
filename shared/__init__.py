"""Shared, portable Beat Story visual upgrade modules.

All paths resolve relative to the repository root so episodes work identically
across macOS, Linux, and Windows machines after ``git clone``.
"""
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = Path(__file__).resolve().parent
ASSETS_DIR = REPO_ROOT / "assets"
