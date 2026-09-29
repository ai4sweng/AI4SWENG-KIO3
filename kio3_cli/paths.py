from datetime import datetime
from pathlib import Path

# the repository: main.py, .env, docker/, alembic/
ROOT = Path(__file__).resolve().parents[1]

# per-machine CLI state (git-ignored)
STATE_DIR = ROOT / ".kio3"
RECORDINGS_DIR = STATE_DIR / "recordings"
SERVER_LOG = STATE_DIR / "server.log"
HISTORY_FILE = STATE_DIR / "history"


def new_recording_path() -> Path:
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    return RECORDINGS_DIR / f"session-{stamp}.jsonl"
