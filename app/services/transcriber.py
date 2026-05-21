import subprocess
from pathlib import Path
import whisper
import torch
from app.config import (
    IS_WINDOWS,
    WHISPER_CLI_EXE,
    WHISPER_CLI_MODEL,
    FFMPEG_EXE
)

class TranscriberService:
    def __init__(self):
        self.use_cli = IS_WINDOWS and WHISPER_CLI_EXE.exists() and WHISPER_CLI_MODEL.exists()
        self.model = None
        
        if not self.use_cli:
            print("Initializing standard Python Whisper model...")
            device = "cuda" if torch.cuda.is_available() else "cpu"
            print(f"Loading Whisper model (base) on {device}...")
            self.model = whisper.load_model("base", device=device)
            print("Whisper model loaded.")
        else:
            print("Initialized offline whisper-cli (GPU enabled) backend.")

    def transcribe(self, file_path: Path, wav_path: Path) -> str:
        """Transcribe video file and return transcript text."""
        if self.use_cli:
            return self._transcribe_cli(file_path, wav_path)
        else:
            return self._transcribe_python(file_path)
            
    def _transcribe_cli(self, file_path: Path, wav_path: Path) -> str:
        # Determine ffmpeg executable (use offline if available, else system)
        ffmpeg_cmd = str(FFMPEG_EXE) if FFMPEG_EXE.exists() else "ffmpeg"
        
        # 1. Convert video to 16kHz wav using ffmpeg
        subprocess.run([
            ffmpeg_cmd, "-y", "-i", str(file_path),
            "-ar", "16000", "-ac", "1", "-c:a", "pcm_s16le", str(wav_path)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # 2. Transcribe using whisper-cli
        subprocess.run([
            str(WHISPER_CLI_EXE), 
            "-m", str(WHISPER_CLI_MODEL), 
            "-f", str(wav_path), 
            "-otxt", "-of", str(wav_path)
        ], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        
        # Read the generated text
        output_txt = str(wav_path) + ".txt"
        with open(output_txt, "r", encoding="utf-8") as f:
            transcript_text = f.read().strip()
            
        return transcript_text

    def _transcribe_python(self, file_path: Path) -> str:
        result = self.model.transcribe(str(file_path))
        return result["text"].strip()

# Global singleton
transcriber_service = TranscriberService()
