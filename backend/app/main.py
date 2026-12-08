from contextlib import asynccontextmanager
from pathlib import Path
from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from .db import Base, engine
from . import models
from .api import router

@asynccontextmanager
async def lifespan(app: FastAPI):
    Base.metadata.create_all(bind=engine)
    yield

app = FastAPI(title="LDCoin 2.0 API", version="2.0.0", lifespan=lifespan)
app.include_router(router)
web_dir = Path("/app/miniapp")
if not web_dir.exists():
    web_dir = Path(__file__).resolve().parents[2] / "miniapp"
if web_dir.exists():
    app.mount("/assets", StaticFiles(directory=web_dir), name="assets")

@app.get("/")
def index():
    page = web_dir / "index.html"
    if page.exists():
        return FileResponse(page)
    return {"service": "LDCoin 2.0", "docs": "/docs"}
