"""Stable project paths shared by the host-neutral runtime and UI."""
from pathlib import Path

PROJECT_ROOT=Path(__file__).resolve().parents[1]
CONFIG_ROOT=PROJECT_ROOT/"config"/"workflow_studio"
