"""
Centralized configuration for FocusTrack AI.

Loads environment variables from `.env` (if present) and defines default
settings for monitoring, idle detection, split-screen heuristics, focus
scoring, application categories, database storage, and Groq AI integration.
"""

from __future__ import annotations

import os
from pathlib import Path
from dotenv import load_dotenv

# Base directories
BASE_DIR: Path = Path(__file__).resolve().parent
DATA_DIR: Path = BASE_DIR / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)

# Load environment variables from .env file if it exists
load_dotenv(dotenv_path=BASE_DIR / ".env")

# Database configuration
DB_PATH: Path = Path(
    os.getenv("FOCUSTRACK_DB_PATH", str(DATA_DIR / "focustrack.db"))
)
if not DB_PATH.is_absolute():
    DB_PATH = BASE_DIR / DB_PATH

# Monitoring configuration
POLL_INTERVAL_SECONDS: float = 1.0
# Privacy-first default: do not persist full window titles unless explicitly enabled
STORE_WINDOW_TITLES: bool = False

# Idle detection configuration
DEFAULT_IDLE_THRESHOLD_SECONDS: int = 180

# Application switching configuration
RAPID_SWITCH_WINDOW_SECONDS: int = 60
RAPID_SWITCH_THRESHOLD: int = 6

# Split-screen detection geometric thresholds (ratios relative to screen dimensions)
SPLIT_SCREEN_MIN_WIDTH_RATIO: float = 0.25
SPLIT_SCREEN_MIN_HEIGHT_RATIO: float = 0.40
SPLIT_SCREEN_MIN_AREA_RATIO: float = 0.15
SPLIT_SCREEN_MAX_OVERLAP_RATIO: float = 0.25
SPLIT_SCREEN_HALF_WIDTH_MIN_RATIO: float = 0.38
SPLIT_SCREEN_HALF_WIDTH_MAX_RATIO: float = 0.62

# Focus score configuration (transparent weights, 0-100 scale)
FOCUS_BASE_SCORE: float = 50.0
FOCUS_MAX_SCORE: float = 100.0
FOCUS_MIN_SCORE: float = 0.0
FOCUS_DEEP_WORK_SESSION_SECONDS: int = 900  # 15 minutes continuous productive work
FOCUS_ACCEPTABLE_SWITCHES_PER_HOUR: float = 20.0

# Default application categories (executable name lowercase -> category)
# Categories: "Productive", "Communication", "Entertainment", "Neutral"
DEFAULT_APP_CATEGORIES: dict[str, str] = {
    "code.exe": "Productive",
    "pycharm64.exe": "Productive",
    "devenv.exe": "Productive",
    "winword.exe": "Productive",
    "excel.exe": "Productive",
    "powerpnt.exe": "Productive",
    "notepad++.exe": "Productive",
    "windowsterminal.exe": "Productive",
    "cmd.exe": "Productive",
    "powershell.exe": "Productive",
    "ms-teams.exe": "Communication",
    "teams.exe": "Communication",
    "slack.exe": "Communication",
    "zoom.exe": "Communication",
    "outlook.exe": "Communication",
    "discord.exe": "Communication",
    "spotify.exe": "Entertainment",
    "vlc.exe": "Entertainment",
}

VALID_CATEGORIES: tuple[str, ...] = (
    "Productive",
    "Communication",
    "Entertainment",
    "Neutral",
)

# Groq AI configuration (never hardcode API keys)
GROQ_API_KEY: str = os.getenv("GROQ_API_KEY", "").strip()
GROQ_MODEL: str = os.getenv("GROQ_MODEL", "openai/gpt-oss-20b").strip()
GROQ_TIMEOUT_SECONDS: int = 30
GROQ_MAX_TOKENS: int = 1024

# Localhost Browser Telemetry Receiver configuration (bind loopback only)
RECEIVER_HOST: str = "127.0.0.1"
RECEIVER_PORT: int = int(os.getenv("FOCUSTRACK_RECEIVER_PORT", "8765"))
PAIRING_TOKEN_PATH: Path = DATA_DIR / ".pairing_token"
ALLOWED_EXTENSION_ID: str = os.getenv("FOCUSTRACK_ALLOWED_EXTENSION_ID", "").strip()
