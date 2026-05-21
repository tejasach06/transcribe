import shutil
from pathlib import Path
from fastapi import APIRouter, File, UploadFile
from fastapi.responses import FileResponse
from app.config import UPLOAD_DIR, EXPORT_DIR
from app.services.transcriber import transcriber_service

router = APIRouter(prefix="/api")

@router.post("/transcribe")
async def transcribe_video(file: UploadFile = File(...)):
    # Save uploaded file
    file_path = UPLOAD_DIR / file.filename
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    wav_path = UPLOAD_DIR / (file.filename + ".wav")
    
    try:
        # Delegate transcription to the OS-independent service
        transcript_text = transcriber_service.transcribe(file_path, wav_path)
    except Exception as e:
        return {"error": str(e)}
    finally:
        # Cleanup temp files
        if wav_path.exists():
            wav_path.unlink()
        if Path(str(wav_path) + ".txt").exists():
            Path(str(wav_path) + ".txt").unlink()
    
    # Generate Markdown
    md_content = f"# {file.filename}\n\nSource video: {file.filename}\n\n## Transcript\n\n{transcript_text}\n"
    
    md_filename = f"{file.filename}.md"
    md_path = EXPORT_DIR / md_filename
    
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(md_content)
        
    return {
        "filename": file.filename,
        "transcript": transcript_text,
        "export_url": f"/api/export/{md_filename}"
    }

@router.get("/export/{filename}")
async def export_file(filename: str):
    file_path = EXPORT_DIR / filename
    if file_path.exists():
        return FileResponse(path=file_path, filename=filename, media_type='text/markdown')
    return {"error": "File not found"}
