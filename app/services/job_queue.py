import asyncio
import contextlib
import re
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from pathlib import Path

from app.config import EXPORT_DIR, MAX_TRANSCRIPTION_CONCURRENCY, UPLOAD_DIR
from app.services.job_store import job_store, to_iso
from app.services.transcriber import transcriber_service


def safe_filename(value: str) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9._-]+", "_", value).strip("._")
    return cleaned or "video"


class TranscriptionQueue:
    def __init__(self):
        self._queue: asyncio.Queue[str] = asyncio.Queue()
        self._executor = ThreadPoolExecutor(max_workers=MAX_TRANSCRIPTION_CONCURRENCY)
        self._running: dict[str, asyncio.Task] = {}
        self._scheduler_task: asyncio.Task | None = None
        self._cleanup_task: asyncio.Task | None = None
        self._started = False

    async def start(self) -> None:
        if self._started:
            return
        self._started = True
        job_store.mark_stale_active_jobs_failed()
        job_store.cleanup_expired_uploads()
        self._scheduler_task = asyncio.create_task(self._scheduler_loop())
        self._cleanup_task = asyncio.create_task(self._cleanup_loop())

    async def stop(self) -> None:
        for task in [self._scheduler_task, self._cleanup_task, *self._running.values()]:
            if task:
                task.cancel()
        self._executor.shutdown(wait=False, cancel_futures=True)

    def enqueue_many(self, job_ids: list[str]) -> None:
        for job_id in job_ids:
            job_store.update_job(job_id, status="queued", progress=20, error=None)
            self._queue.put_nowait(job_id)

    async def _scheduler_loop(self) -> None:
        while True:
            limit = job_store.get_concurrency_limit()
            while len(self._running) < limit and not self._queue.empty():
                job_id = await self._queue.get()
                job = job_store.get_job(job_id)
                if not job or job["status"] != "queued":
                    self._queue.task_done()
                    continue
                job_store.update_job(job_id, status="transcribing", progress=35, error=None)
                task = asyncio.create_task(self._run_job(job_id))
                self._running[job_id] = task
                task.add_done_callback(lambda done, jid=job_id: self._finish_task(jid, done))
            await asyncio.sleep(0.5)

    async def _cleanup_loop(self) -> None:
        while True:
            job_store.cleanup_expired_uploads()
            await asyncio.sleep(15 * 60)

    async def _run_job(self, job_id: str) -> None:
        job = job_store.get_job(job_id)
        if not job:
            return
        upload_path = Path(job["upload_path"])
        if not upload_path.exists():
            job_store.update_job(
                job_id,
                status="failed",
                progress=100,
                error="Uploaded video is no longer available.",
                completed_at=to_iso(),
            )
            return

        wav_path = UPLOAD_DIR / f"{job_id}.wav"
        job_store.update_job(job_id, status="transcribing", progress=35, error=None)
        progress_task = asyncio.create_task(self._progress_while_transcribing(job_id))
        loop = asyncio.get_running_loop()
        try:
            transcript_text = await loop.run_in_executor(
                self._executor, transcriber_service.transcribe, upload_path, wav_path
            )
            if not job_store.get_job(job_id):
                return
            job_store.update_job(job_id, status="writing_markdown", progress=95)
            markdown_path = self._write_markdown(job, transcript_text)
            job_store.update_job(
                job_id,
                status="completed",
                progress=100,
                markdown_path=str(markdown_path),
                error=None,
                completed_at=to_iso(),
            )
        except Exception as exc:
            job_store.update_job(
                job_id,
                status="failed",
                progress=100,
                error=str(exc),
                completed_at=to_iso(),
            )
        finally:
            progress_task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await progress_task
            self._remove_temp_files(wav_path)

    async def _progress_while_transcribing(self, job_id: str) -> None:
        while True:
            await asyncio.sleep(4)
            job = job_store.get_job(job_id)
            if not job or job["status"] != "transcribing":
                return
            progress = max(35, int(job["progress"]))
            if progress < 90:
                job_store.update_job(job_id, progress=min(90, progress + 2))

    def _write_markdown(self, job: dict, transcript_text: str) -> Path:
        source_name = job["original_filename"]
        md_name = f"{job['id']}_{safe_filename(source_name)}.md"
        md_path = EXPORT_DIR / md_name
        created_at = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
        md_content = (
            f"# {source_name}\n\n"
            f"Source video: {source_name}\n\n"
            f"Transcribed at: {created_at}\n\n"
            "## Transcript\n\n"
            f"{transcript_text}\n"
        )
        md_path.write_text(md_content, encoding="utf-8")
        return md_path

    def _remove_temp_files(self, wav_path: Path) -> None:
        for path in [wav_path, Path(str(wav_path) + ".txt")]:
            if path.exists():
                path.unlink()

    def _finish_task(self, job_id: str, task: asyncio.Task) -> None:
        self._running.pop(job_id, None)
        self._queue.task_done()
        if task.cancelled():
            return
        try:
            task.result()
        except Exception as exc:
            job_store.update_job(
                job_id,
                status="failed",
                progress=100,
                error=str(exc),
                completed_at=to_iso(),
            )


transcription_queue = TranscriptionQueue()
