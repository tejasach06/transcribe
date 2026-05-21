from fastapi import FastAPI, Request
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates

from app.config import setup_environment, STATIC_DIR, TEMPLATES_DIR
from app.routers import transcribe

# Setup environment (e.g., PATH for ffmpeg) before initializing routers
setup_environment()

app = FastAPI(title="Video Transcriber")

# Mount static files and templates
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

# Include API Routers
app.include_router(transcribe.router)

@app.get("/", response_class=HTMLResponse)
async def read_index(request: Request):
    return templates.TemplateResponse(
        request=request, name="index.html"
    )
