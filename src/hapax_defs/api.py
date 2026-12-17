"""REST + MCP entrypoint on one port.

REST under /v1 (OpenAPI at /docs); MCP over streamable HTTP at /mcp with the
same operations as tools; /healthz and /metrics for probes and Prometheus.
"""
from __future__ import annotations

import contextlib
import time
from typing import Any

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import PlainTextResponse
from prometheus_client import CONTENT_TYPE_LATEST, Counter, Gauge, Histogram, generate_latest
from pydantic import BaseModel

from . import __version__, service
from .mcp_tools import build_mcp

REQUESTS = Counter("hapax_defs_requests_total", "Requests by operation and outcome.",
                   ["op", "outcome"])
LATENCY = Histogram("hapax_defs_request_seconds", "Request latency by operation.", ["op"])
CATALOG = Gauge("hapax_defs_catalog_devices", "Devices in the catalog by source.", ["source"])
LIBRARY = Gauge("hapax_defs_library_definitions", "Community definitions served.")


class TextIn(BaseModel):
    text: str


class RenderIn(BaseModel):
    definition: dict[str, Any]
    header_comment: str | None = None
    map_id: str | None = None


def _run(op: str, fn, *args, **kwargs):
    start = time.perf_counter()
    try:
        result = fn(*args, **kwargs)
    except KeyError as exc:
        REQUESTS.labels(op, "not_found").inc()
        raise HTTPException(status_code=404, detail=f"not found: {exc.args[0]}") from exc
    except (TypeError, ValueError) as exc:
        REQUESTS.labels(op, "invalid").inc()
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    REQUESTS.labels(op, "ok").inc()
    LATENCY.labels(op).observe(time.perf_counter() - start)
    return result


def create_app() -> FastAPI:
    mcp = build_mcp()
    mcp_app = mcp.streamable_http_app()

    @contextlib.asynccontextmanager
    async def lifespan(_app):
        async with mcp.session_manager.run():
            yield

    app = FastAPI(title="hapax-defs", version=__version__, lifespan=lifespan)

    @app.get("/healthz")
    def healthz():
        n = len(service.catalog())
        return {"status": "ok" if n else "degraded", "version": __version__, "catalog_devices": n}

    @app.get("/metrics")
    def metrics():
        cat = service.catalog()
        for source in ("midi.guide", "local"):
            CATALOG.labels(source).set(sum(1 for d in cat.search(None, 100000)
                                           if d.source == source))
        LIBRARY.set(service.library(None, 100000)["count"])
        return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)

    @app.post("/v1/validate")
    def validate(body: TextIn):
        return _run("validate", service.validate_text, body.text)

    @app.post("/v1/parse")
    def parse(body: TextIn):
        return _run("parse", service.parse_text, body.text)

    @app.post("/v1/render")
    def render(body: RenderIn):
        return _run("render", service.render, body.definition, body.header_comment, body.map_id)

    @app.get("/v1/devices")
    def devices(q: str | None = None, limit: int = 50):
        return _run("devices", service.search_devices, q, min(limit, 500))

    @app.get("/v1/devices/{manufacturer}/{device}/definition")
    def device_definition(manufacturer: str, device: str, request: Request,
                          outport: str | None = None, outchan: int | None = None,
                          type: str | None = None, trackname: str | None = None,
                          map_id: str | None = None):
        result = _run("device_definition", service.device_definition, f"{manufacturer}/{device}",
                      outport, outchan, type, trackname, map_id)
        if "text/plain" in request.headers.get("accept", ""):
            return PlainTextResponse(result["text"], headers={
                "Content-Disposition": f'attachment; filename="{result["filename"]}"'})
        return result

    @app.get("/v1/library")
    def library(q: str | None = None, limit: int = 50):
        return _run("library", service.library, q, min(limit, 500))

    @app.get("/v1/library/{def_id:path}")
    def library_definition(def_id: str):
        return _run("library_definition", service.library_definition, def_id)

    app.mount("/mcp", mcp_app)
    return app


def app_from_env() -> FastAPI:  # pragma: no cover - uvicorn --factory entry
    return create_app()
