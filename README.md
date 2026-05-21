# Video Transcriber

A modern, fast, and OS-independent web application to automatically transcribe videos and export them to Markdown using Whisper.

## Features
- Drag-and-drop video upload interface
- Beautiful, modern UI with dark mode and glassmorphism
- Cross-platform support (Windows, macOS, Linux)
- High-performance transcription using `openai-whisper` (GPU support where available)

## Requirements
- Python 3.9+
- `ffmpeg` installed on your system (Required for video audio extraction)

### Installing FFmpeg
- **Windows**: `winget install ffmpeg` (or use a package manager like Chocolatey: `choco install ffmpeg`)
- **macOS**: `brew install ffmpeg`
- **Linux (Debian/Ubuntu)**: `sudo apt update && sudo apt install ffmpeg`

## Installation

1. Clone the repository:
   ```bash
   git clone <repository_url>
   cd <repository_name>
   ```

2. Create and activate a virtual environment:
   ```bash
   python -m venv venv
   source venv/bin/activate  # On Windows use: .\venv\Scripts\activate
   ```

3. Install the dependencies:
   ```bash
   pip install -r requirements.txt
   ```

## Running the Application

Start the FastAPI server using Uvicorn:
```bash
uvicorn app.main:app --reload
```

Then open your web browser and navigate to `http://127.0.0.1:8000`.
