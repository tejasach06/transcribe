import os
from pathlib import Path

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
UPLOAD_DIR = BASE_DIR / "uploads"
EXPORT_DIR = BASE_DIR / "exports"
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "transcriber.sqlite3"
BIN_DIR = DATA_DIR / "bin"
STATIC_DIR = BASE_DIR / "static"
TEMPLATES_DIR = BASE_DIR / "templates"
TOOLS_DIR = BASE_DIR / ".tools"
SESSION_TTL_SECONDS = 12 * 60 * 60
MAX_TRANSCRIPTION_CONCURRENCY = 8
MAX_UPLOAD_FILES = int(os.getenv("MAX_UPLOAD_FILES", "20"))
MAX_UPLOAD_BYTES = int(os.getenv("MAX_UPLOAD_BYTES", str(2 * 1024 * 1024 * 1024)))
UPLOAD_CHUNK_BYTES = 1024 * 1024
ALLOWED_VIDEO_EXTENSIONS = {
    ".3gp",
    ".avi",
    ".flv",
    ".m4v",
    ".mkv",
    ".mov",
    ".mp4",
    ".mpeg",
    ".mpg",
    ".webm",
    ".wmv",
}
SESSION_COOKIE_SECURE = os.getenv("SESSION_COOKIE_SECURE", "").lower() in {
    "1",
    "true",
    "yes",
}
ENABLE_API_DOCS = os.getenv("ENABLE_API_DOCS", "").lower() in {"1", "true", "yes"}
ALLOWED_HOSTS = [
    host.strip()
    for host in os.getenv(
        "ALLOWED_HOSTS", "localhost,127.0.0.1,[::1],testserver"
    ).split(",")
    if host.strip()
]

# Create directories if they don't exist
UPLOAD_DIR.mkdir(exist_ok=True)
EXPORT_DIR.mkdir(exist_ok=True)
DATA_DIR.mkdir(exist_ok=True)
BIN_DIR.mkdir(exist_ok=True)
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
        return

    try:
        import imageio_ffmpeg
    except ImportError:
        return

    ffmpeg_path = Path(imageio_ffmpeg.get_ffmpeg_exe())
    if ffmpeg_path.exists():
        ffmpeg_link = BIN_DIR / ("ffmpeg.exe" if IS_WINDOWS else "ffmpeg")
        if not ffmpeg_link.exists():
            try:
                ffmpeg_link.symlink_to(ffmpeg_path)
            except OSError:
                ffmpeg_link.write_bytes(ffmpeg_path.read_bytes())
                ffmpeg_link.chmod(0o755)
        os.environ["PATH"] = (
            str(BIN_DIR)
            + os.pathsep
            + os.environ.get("PATH", "")
        )
