from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse
import shutil
from pathlib import Path
from typing import List
from app.config import UPLOAD_DIR, EXPORT_DIR
from app.services.transcriber import transcriber_service

router = APIRouter(prefix="/api")

@router.post("/transcribe")
async def transcribe_videos(files: List[UploadFile] = File(...)):
    results = []
    for file in files:
        # Save uploaded file
        file_path = UPLOAD_DIR / file.filename
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
        
        wav_path = UPLOAD_DIR / (file.filename + ".wav")
        try:
            transcript_text = transcriber_service.transcribe(file_path, wav_path)
        except Exception as e:
            results.append({"filename": file.filename, "error": str(e)})
            continue
        finally:
            if wav_path.exists():
                wav_path.unlink()
            if Path(str(wav_path) + ".txt").exists():
                Path(str(wav_path) + ".txt").unlink()
        
        md_content = f"# {file.filename}\n\nSource video: {file.filename}\n\n## Transcript\n\n{transcript_text}\n"
        md_filename = f"{file.filename}.md"
        md_path = EXPORT_DIR / md_filename
        with open(md_path, "w", encoding="utf-8") as f:
            f.write(md_content)
        
        results.append({
            "filename": file.filename,
            "transcript": transcript_text,
            "export_url": f"/api/export/{md_filename}"
        })
    return results

@router.get("/export/{filename}")
async def export_file(filename: str):
    file_path = EXPORT_DIR / filename
    if file_path.exists():
        return FileResponse(path=file_path, filename=filename, media_type='text/markdown')
    return {"error": "File not found"}
