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

---

## Installation & Setup

### 1. Clone the Repository
```bash
git clone https://github.com/tejasach06/transcribe.git
cd transcribe
```

### 2. Install FFmpeg
The application requires `ffmpeg` to extract audio from your videos.
- **Windows**:
  ```powershell
  winget install ffmpeg
  ```
  *(Alternatively, use Chocolatey: `choco install ffmpeg`)*
- **macOS**:
  ```bash
  brew install ffmpeg
  ```
- **Linux (Debian/Ubuntu)**:
  ```bash
  sudo apt update && sudo apt install ffmpeg
  ```

### 3. Create a Virtual Environment & Install Dependencies

**Windows:**
```powershell
python -m venv venv
.\venv\Scripts\activate
pip install -r requirements.txt
```

**macOS & Linux:**
```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

---

## Running the Application

Once your virtual environment is activated and dependencies are installed, start the FastAPI server:

```bash
uvicorn app.main:app --reload
```

Open your web browser and navigate to `http://127.0.0.1:8000`. You can now upload videos and transcribe them seamlessly!
