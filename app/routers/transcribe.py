from hmac import compare_digest
from io import BytesIO
from pathlib import Path
from typing import Annotated
from uuid import uuid4
from zipfile import ZIP_DEFLATED, ZipFile

from fastapi import APIRouter, Cookie, File, Header, HTTPException, Response, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from app.config import (
    ALLOWED_VIDEO_EXTENSIONS,
    MAX_TRANSCRIPTION_CONCURRENCY,
    MAX_UPLOAD_BYTES,
    MAX_UPLOAD_FILES,
    SESSION_COOKIE_SECURE,
    SESSION_TTL_SECONDS,
    UPLOAD_CHUNK_BYTES,
    UPLOAD_DIR,
)
from app.services.job_queue import safe_filename, transcription_queue
from app.services.job_store import from_iso, job_store, utc_now


SESSION_COOKIE = "transcriber_session"
CSRF_HEADER = "X-CSRF-Token"

router = APIRouter(prefix="/api")


class ConcurrencyPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    concurrency_limit: int = Field(ge=1, le=MAX_TRANSCRIPTION_CONCURRENCY)


def ensure_session(response: Response, session_id: str | None) -> dict:
    session = job_store.get_active_session(session_id)
    if not session:
        session_id = uuid4().hex
        session = job_store.create_session(session_id)
    expires_at = from_iso(session["expires_at"])
    max_age = SESSION_TTL_SECONDS
    if expires_at:
        max_age = max(1, int((expires_at - utc_now()).total_seconds()))
    response.set_cookie(
        SESSION_COOKIE,
        session["id"],
        max_age=max_age,
        httponly=True,
        samesite="lax",
        secure=SESSION_COOKIE_SECURE,
    )
    response.headers[CSRF_HEADER] = session["csrf_token"]
    return session


def require_csrf(session: dict, csrf_token: str | None) -> None:
    expected = session.get("csrf_token") or ""
    provided = csrf_token or ""
    if not expected or not provided or not compare_digest(expected, provided):
        raise HTTPException(status_code=403, detail="Invalid CSRF token.")


def validate_upload_metadata(file: UploadFile) -> str:
    original_filename = Path(file.filename or "video").name or "video"
    suffix = Path(original_filename).suffix.lower()
    content_type = (file.content_type or "").split(";")[0].strip().lower()
    has_video_type = content_type.startswith("video/")
    has_known_extension = suffix in ALLOWED_VIDEO_EXTENSIONS
    has_generic_type = content_type in {"", "application/octet-stream"}

    if not has_known_extension and not has_video_type:
        raise HTTPException(
            status_code=400,
            detail=f"{original_filename} is not an allowed video file.",
        )
    if content_type and not (has_video_type or has_generic_type):
        raise HTTPException(
            status_code=400,
            detail=f"{original_filename} has an unsupported content type.",
        )
    return original_filename


async def save_upload_file(file: UploadFile, upload_path: Path) -> int:
    size = 0
    try:
        with upload_path.open("wb") as buffer:
            while True:
                chunk = await file.read(UPLOAD_CHUNK_BYTES)
                if not chunk:
                    break
                size += len(chunk)
                if size > MAX_UPLOAD_BYTES:
                    raise HTTPException(
                        status_code=413,
                        detail=(
                            f"Upload exceeds the {MAX_UPLOAD_BYTES // (1024 * 1024)} MB "
                            "per-file limit."
                        ),
                    )
                buffer.write(chunk)
    finally:
        await file.close()

    if size == 0:
        raise HTTPException(status_code=400, detail="Uploaded files cannot be empty.")
    return size


def validate_saved_video(upload_path: Path, original_filename: str) -> None:
    with upload_path.open("rb") as video_file:
        header = video_file.read(64)
    if (
        header[4:8] == b"ftyp"
        or header.startswith(b"\x1a\x45\xdf\xa3")
        or (header.startswith(b"RIFF") and header[8:12] == b"AVI ")
        or header.startswith(b"FLV")
        or header.startswith(b"\x30\x26\xb2\x75")
        or header.startswith(b"\x00\x00\x01\xba")
        or header.startswith(b"\x00\x00\x01\xb3")
    ):
        return
    raise HTTPException(
        status_code=400,
        detail=f"{original_filename} does not look like a supported video file.",
    )


def cleanup_created_jobs(job_ids: list[str], session_id: str) -> None:
    for job_id in job_ids:
        job = job_store.delete_job(job_id, session_id)
        if not job:
            continue
        for path_value in [job.get("markdown_path"), job.get("upload_path")]:
            if not path_value:
                continue
            path = Path(path_value)
            if path.exists():
                path.unlink()


def public_job(job: dict) -> dict:
    download_url = None
    if job["status"] == "completed" and job["markdown_path"]:
        download_url = f"/api/jobs/{job['id']}/download"
    return {
        "id": job["id"],
        "filename": job["original_filename"],
        "status": job["status"],
        "progress": job["progress"],
        "error": job["error"],
        "created_at": job["created_at"],
        "updated_at": job["updated_at"],
        "completed_at": job["completed_at"],
        "expires_at": job["expires_at"],
        "upload_deleted": job["upload_deleted"],
        "download_url": download_url,
    }


@router.post("/jobs")
async def create_jobs(
    response: Response,
    files: Annotated[list[UploadFile], File(...)],
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
):
    session = ensure_session(response, session_id)
    require_csrf(session, csrf_token)
    current_session = session["id"]
    created_ids: list[str] = []

    if not files:
        raise HTTPException(status_code=400, detail="At least one video is required.")
    if len(files) > MAX_UPLOAD_FILES:
        raise HTTPException(
            status_code=413,
            detail=f"Upload no more than {MAX_UPLOAD_FILES} videos at once.",
        )

    try:
        for file in files:
            original_filename = validate_upload_metadata(file)
            job_id = uuid4().hex
            upload_path = UPLOAD_DIR / f"{job_id}_{safe_filename(original_filename)}"
            job_store.create_job(
                job_id=job_id,
                session_id=current_session,
                original_filename=original_filename,
                upload_path=upload_path,
            )
            created_ids.append(job_id)
            await save_upload_file(file, upload_path)
            validate_saved_video(upload_path, original_filename)
    except HTTPException:
        cleanup_created_jobs(created_ids, current_session)
        raise
    except Exception as exc:
        cleanup_created_jobs(created_ids, current_session)
        raise HTTPException(status_code=500, detail="Upload failed.") from exc

    transcription_queue.enqueue_many(created_ids)
    return {"jobs": [public_job(job_store.get_job(job_id)) for job_id in created_ids]}


@router.get("/jobs")
async def list_jobs(
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    current_session = ensure_session(response, session_id)["id"]
    return {"jobs": [public_job(job) for job in job_store.list_jobs(current_session)]}


@router.get("/jobs/download-all")
async def download_all_jobs(
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    current_session = ensure_session(response, session_id)["id"]
    jobs = job_store.existing_markdown_jobs(current_session)
    if not jobs:
        raise HTTPException(status_code=404, detail="No completed markdown files found.")

    archive = BytesIO()
    with ZipFile(archive, mode="w", compression=ZIP_DEFLATED) as zf:
        for job in jobs:
            markdown_path = Path(job["markdown_path"])
            zf.write(markdown_path, arcname=markdown_path.name)
    archive.seek(0)
    headers = {"Content-Disposition": 'attachment; filename="transcripts.zip"'}
    return StreamingResponse(archive, media_type="application/zip", headers=headers)


@router.get("/jobs/{job_id}")
async def get_job(
    job_id: str,
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    current_session = ensure_session(response, session_id)["id"]
    job = job_store.get_job(job_id, current_session)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    return public_job(job)


@router.get("/jobs/{job_id}/download")
async def download_job(
    job_id: str,
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    current_session = ensure_session(response, session_id)["id"]
    job = job_store.get_job(job_id, current_session)
    if not job or job["status"] != "completed" or not job["markdown_path"]:
        raise HTTPException(status_code=404, detail="Markdown file not found.")
    markdown_path = Path(job["markdown_path"])
    if not markdown_path.exists():
        raise HTTPException(status_code=404, detail="Markdown file not found.")
    return FileResponse(
        path=markdown_path,
        filename=markdown_path.name,
        media_type="text/markdown",
    )


@router.delete("/jobs/{job_id}")
async def delete_job(
    job_id: str,
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
):
    session = ensure_session(response, session_id)
    require_csrf(session, csrf_token)
    current_session = session["id"]
    job = job_store.delete_job(job_id, current_session)
    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")
    for path_value in [job.get("markdown_path"), job.get("upload_path")]:
        if not path_value:
            continue
        path = Path(path_value)
        if path.exists():
            path.unlink()
    return {"deleted": True, "job_id": job_id}


@router.get("/session")
async def get_session(
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
):
    session = ensure_session(response, session_id)
    return {"csrf_token": session["csrf_token"], "expires_at": session["expires_at"]}


@router.get("/settings/concurrency")
async def get_concurrency_setting():
    return {
        "concurrency_limit": job_store.get_concurrency_limit(),
        "max_concurrency": MAX_TRANSCRIPTION_CONCURRENCY,
    }


@router.post("/settings/concurrency")
async def set_concurrency_setting(
    payload: ConcurrencyPayload,
    response: Response,
    session_id: Annotated[str | None, Cookie(alias=SESSION_COOKIE)] = None,
    csrf_token: Annotated[str | None, Header(alias=CSRF_HEADER)] = None,
):
    session = ensure_session(response, session_id)
    require_csrf(session, csrf_token)
    limit = job_store.set_concurrency_limit(payload.concurrency_limit)
    return {
        "concurrency_limit": limit,
        "max_concurrency": MAX_TRANSCRIPTION_CONCURRENCY,
    }
