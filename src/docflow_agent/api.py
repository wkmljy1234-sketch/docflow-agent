from __future__ import annotations

import asyncio
import json
from contextlib import asynccontextmanager
from io import BytesIO
from pathlib import Path
from typing import Any

from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from pypdf import PdfReader

from .cache import DashboardCache
from .config import Settings, get_settings
from .db import Database, WorkflowStateError
from .mcp_client import BusinessToolClient
from .schemas import DecisionRequest
from .services import WorkflowService


def extract_document_text(filename: str, data: bytes) -> str:
    suffix = Path(filename).suffix.lower()
    if suffix == ".pdf":
        try:
            reader = PdfReader(BytesIO(data))
            text = "\n\n".join((page.extract_text() or "").strip() for page in reader.pages).strip()
        except Exception as error:
            raise ValueError(f"could not read PDF: {error}") from error
        if not text:
            raise ValueError("the PDF has no extractable text; scanned-image OCR is not enabled in this demo")
        return text
    if suffix in {".txt", ".md"}:
        try:
            return data.decode("utf-8-sig").strip()
        except UnicodeDecodeError as error:
            raise ValueError("text documents must be UTF-8 encoded") from error
    raise ValueError("unsupported file type; upload a text-based PDF, TXT, or Markdown file")


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    db = Database(settings.database_url)
    cache = DashboardCache(settings.redis_url)
    mcp = BusinessToolClient()
    await mcp.__aenter__()
    app.state.settings = settings
    app.state.db = db
    app.state.cache = cache
    app.state.mcp = mcp
    app.state.service = WorkflowService(settings, db, cache, mcp)
    try:
        yield
    finally:
        await mcp.__aexit__(None, None, None)
        await cache.close()


app = FastAPI(
    title="DocFlow Agent API",
    version="0.1.0",
    description="Invoice extraction, policy RAG, deterministic checks, and approval-gated ERP posting.",
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=get_settings().cors_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _service(request: Request) -> WorkflowService:
    return request.app.state.service


def _settings(request: Request) -> Settings:
    return request.app.state.settings


def _db(request: Request) -> Database:
    return request.app.state.db


@app.get("/api/health")
async def health(request: Request) -> dict[str, Any]:
    db_ok = await asyncio.to_thread(_db(request).ping)
    redis_ok = await request.app.state.cache.ping()
    return {
        "status": "ok" if db_ok and redis_ok else "degraded",
        "postgres": db_ok,
        "redis": redis_ok,
        "mcp_tools": request.app.state.mcp.tool_names,
        "chat_model": _settings(request).deepseek_chat_model,
        "embedding_model": _settings(request).embedding_model,
    }


@app.get("/api/dashboard")
async def dashboard(request: Request) -> dict[str, Any]:
    cached = await request.app.state.cache.get_json("docflow:dashboard")
    if cached is not None:
        recent = await asyncio.to_thread(_db(request).list_workflows, 12)
        return {**cached, "recent_workflows": recent, "cache_hit": True}
    db = _db(request)
    summary = await asyncio.to_thread(db.dashboard)
    recent = await asyncio.to_thread(db.list_workflows, 12)
    payload = {**summary, "recent_workflows": recent}
    await request.app.state.cache.set_json("docflow:dashboard", payload, ttl_seconds=15)
    return {**payload, "cache_hit": False}


@app.get("/api/workflows")
async def workflows(request: Request) -> dict[str, Any]:
    return {"workflows": await asyncio.to_thread(_db(request).list_workflows, 100)}


@app.get("/api/workflows/{workflow_id}")
async def workflow_detail(workflow_id: str, request: Request) -> dict[str, Any]:
    detail = await asyncio.to_thread(_db(request).get_workflow_detail, workflow_id)
    if detail is None:
        raise HTTPException(status_code=404, detail="workflow not found")
    return detail


@app.post("/api/workflows/process")
async def process_upload(request: Request, file: UploadFile = File(...)) -> dict[str, Any]:
    settings = _settings(request)
    filename = Path(file.filename or "upload.txt").name
    data = await file.read(settings.max_upload_bytes + 1)
    if len(data) > settings.max_upload_bytes:
        raise HTTPException(status_code=413, detail="file exceeds the 5 MB demo limit")
    try:
        text = extract_document_text(filename, data)
        if not text:
            raise ValueError("document is empty")
        return await _service(request).analyze(filename, text, data)
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"document analysis failed: {error}") from error


@app.get("/api/samples")
async def samples(request: Request) -> dict[str, Any]:
    manifest = json.loads((_settings(request).data_dir / "sample_manifest.json").read_text(encoding="utf-8"))
    return {"samples": [{"id": key, **value} for key, value in manifest.items()]}


@app.post("/api/workflows/demo/{sample_id}")
async def process_sample(sample_id: str, request: Request) -> dict[str, Any]:
    settings = _settings(request)
    manifest = json.loads((settings.data_dir / "sample_manifest.json").read_text(encoding="utf-8"))
    if sample_id not in manifest:
        raise HTTPException(status_code=404, detail="sample not found")
    item = manifest[sample_id]
    data = (settings.data_dir / "sample_invoices" / item["filename"]).read_bytes()
    try:
        return await _service(request).analyze(item["filename"], data.decode("utf-8"), data)
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"document analysis failed: {error}") from error


@app.post("/api/workflows/{workflow_id}/decision")
async def decide(workflow_id: str, body: DecisionRequest, request: Request) -> dict[str, Any]:
    try:
        return await _service(request).decide(workflow_id, body.decision, body.reviewer.strip(), body.comment.strip())
    except WorkflowStateError as error:
        raise HTTPException(status_code=409, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=502, detail=f"decision could not be completed: {error}") from error
