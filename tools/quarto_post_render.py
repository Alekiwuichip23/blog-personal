"""Publish the legacy /assets URL alongside resources in Quarto's output."""

import os
from pathlib import Path
import shutil


PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = Path(os.environ.get("QUARTO_PROJECT_OUTPUT_DIR", "docs"))
if not OUTPUT_DIR.is_absolute():
    OUTPUT_DIR = PROJECT_ROOT / OUTPUT_DIR

resources = OUTPUT_DIR / "content" / "recursos"
if resources.is_dir():
    shutil.copytree(resources, OUTPUT_DIR / "assets", dirs_exist_ok=True)
