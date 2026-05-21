import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
EXPORT_DIR = BASE_DIR / "exports"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
TOOLS_DIR = BASE_DIR / ".tools"

# Create directories if they don't exist
UPLOAD_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)
STATIC_DIR.mkdir(exist_ok=True)
TEMPLATES_DIR.mkdir(exist_ok=True)

# OS specifics
IS_WINDOWS = os.name == 'nt'

# Offline binaries (Windows only)
FFMPEG_BIN_DIR = TOOLS_DIR / "ffmpeg" / "ffmpeg-8.1.1-essentials_build" / "bin"
FFMPEG_EXE = FFMPEG_BIN_DIR / "ffmpeg.exe"
WHISPER_CLI_EXE = TOOLS_DIR / "whisper" / "Release" / "whisper-cli.exe"
WHISPER_CLI_MODEL = TOOLS_DIR / "ggml-base.en.bin"

def setup_environment():
    """Setup any necessary environment variables."""
    if IS_WINDOWS and FFMPEG_BIN_DIR.exists():
        os.environ["PATH"] = str(FFMPEG_BIN_DIR) + os.pathsep + os.environ.get("PATH", "")
