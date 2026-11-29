import gzip
import logging
from contextlib import asynccontextmanager
from time import monotonic

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse, Response

from src import database
from src.core import Invalid, Missing, Page, Upstream, _stop, platform, version
from src.providers import sources
from src.service import _search, stored

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s %(message)s")
logger = logging.getLogger("aegis")
logging.getLogger("httpx").setLevel(logging.WARNING)
open_paths = {"/v1/health", "/openapi.json", "/docs", "/redoc", "/docs/oauth2-redirect"}
tags = [
    {"name": "System", "description": "Health and database status"},
    {"name": "Mods", "description": "Search mods from Modrinth and CurseForge"},
    {"name": "Plugins", "description": "Search plugins from Modrinth, CurseForge, Hangar and SpigotMC"},
]


@asynccontextmanager
async def _life(app: FastAPI):
    try:
        await database._connect()
        await database._prune(sorted(stored))
    except Exception as error:
        logging.warning("database unavailable, serving live results: %s", error)
    yield
    await _stop()
    await database._disconnect()


app = FastAPI(
    title="Aegis",
    version=version,
    summary="Minecraft mods and plugins search API",
    description="Unified search for Minecraft mods and plugins from Modrinth, CurseForge, Hangar and SpigotMC. Results are served from our own PostgreSQL index with live upstream fallback, and every request must include a User-Agent header. Aegis is an unofficial project, not affiliated with any provider, and is provided without warranty or liability; see DISCLAIMER.md.",
    contact={"name": "Aegis", "url": platform},
    openapi_tags=tags,
    lifespan=_life,
)


@app.middleware("http")
async def _agent(request: Request, call_next):
    label = (request.headers.get("user-agent") or "").strip()
    if not label and request.url.path.rstrip("/") not in open_paths:
        return JSONResponse({"error": "invalid", "detail": "User-Agent header is required"}, status_code=400)
    request.state.agent = label or "unknown"
    start = monotonic()
    reply = await call_next(request)
    reply.headers["X-Agent"] = request.state.agent
    if request.method == "GET" and reply.status_code == 200 and reply.headers.get("content-type", "").startswith("application/json"):
        reply.headers["Cache-Control"] = "public, max-age=60"
    logger.info("%s %s %s %.0fms %s", request.method, request.url.path, reply.status_code, (monotonic() - start) * 1000, request.state.agent)
    return reply


@app.middleware("http")
async def _zip(request: Request, call_next):
    reply = await call_next(request)
    kind = reply.headers.get("content-type", "")
    if reply.status_code != 200 or not kind.startswith("application/json") or "gzip" not in (request.headers.get("accept-encoding") or ""):
        return reply
    body = b"".join([chunk async for chunk in reply.body_iterator])
    if len(body) < 700:
        return Response(body, status_code=200, headers=dict(reply.headers), media_type=kind)
    headers = dict(reply.headers)
    headers.pop("content-length", None)
    headers.pop("content-type", None)
    headers["content-encoding"] = "gzip"
    headers["vary"] = "Accept-Encoding"
    return Response(gzip.compress(body, 6), status_code=200, headers=headers, media_type=kind)


def _json(data) -> JSONResponse:
    return JSONResponse(content=data)


@app.exception_handler(Upstream)
async def _upstream(request: Request, error: Upstream) -> JSONResponse:
    return JSONResponse({"error": "upstream", "source": error.source, "detail": str(error)}, status_code=502)


@app.exception_handler(Invalid)
async def _invalid(request: Request, error: Invalid) -> JSONResponse:
    return JSONResponse({"error": "invalid", "detail": str(error)}, status_code=400)


@app.exception_handler(Missing)
async def _missing(request: Request, error: Missing) -> JSONResponse:
    return JSONResponse({"error": "notfound", "detail": str(error)}, status_code=404)


@app.get("/v1/health", tags=["System"], summary="Health check", response_description="Database connectivity status")
async def _health():
    try:
        await database._ping()
    except Exception as error:
        return JSONResponse({"status": "unhealthy", "database": str(error), "cached": sorted(stored), "sources": sorted(sources)}, status_code=503)
    return _json({"status": "healthy", "database": "ok", "cached": sorted(stored), "sources": sorted(sources)})


@app.get("/v1/mods/search", response_model=Page, tags=["Mods"], summary="Search mods", response_description="Matching mods")
async def _modsearch(
    q: str = Query("", description="Search text, empty for popular projects"),
    loader: str | None = Query(None, description="Mod loader such as fabric, forge, neoforge, quilt"),
    version: str | None = Query(None, description="Game version such as 1.21.1"),
    source: str | None = Query(None, description="Limit to one source: modrinth or curseforge"),
    limit: int = Query(20, ge=1, le=50, description="Results per page (1-50)"),
    offset: int = Query(0, ge=0, description="Result offset"),
) -> dict:
    return _json(await _search("mod", q, loader, version, source, limit, offset))


@app.get("/v1/plugin/search", response_model=Page, tags=["Plugins"], summary="Search plugins", response_description="Matching plugins")
async def _pluginsearch(
    q: str = Query("", description="Search text, empty for popular projects"),
    platform: str | None = Query(None, description="Platform such as paper, velocity, bungeecord, waterfall"),
    version: str | None = Query(None, description="Game version such as 1.21.1"),
    source: str | None = Query(None, description="Limit to one source: modrinth, curseforge, hangar or spiget"),
    limit: int = Query(20, ge=1, le=50, description="Results per page (1-50)"),
    offset: int = Query(0, ge=0, description="Result offset"),
) -> dict:
    return _json(await _search("plugin", q, platform, version, source, limit, offset))
