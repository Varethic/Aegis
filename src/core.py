import asyncio
import os
from time import monotonic

import httpx
from dotenv import load_dotenv
from pydantic import BaseModel, Field

load_dotenv()

version = "1.56.0"
platform = "https://github.com/Varethic/Aegis"
database = os.getenv("Database")
curseforge = os.getenv("Curseforge")
agent = os.getenv("UserAgent") or f"Varethic/Aegis/{version} ({platform})"
timeout = float(os.getenv("Timeout", "20"))
limits = {"modrinth": 300, "curseforge": 120, "hangar": 120, "spiget": 120}

clients: dict[str, httpx.AsyncClient] = {}
stamps: dict[str, list[float]] = {}


class Upstream(Exception):
    def __init__(self, source: str, detail: str):
        super().__init__(detail)
        self.source = source


class Invalid(Exception):
    pass


class Missing(Exception):
    pass


class Project(BaseModel):
    id: str = Field(description="Project id from the source")
    source: str = Field(description="Source: modrinth, curseforge, hangar or spiget")
    type: str = Field(default="mod", description="Type: mod or plugin")
    slug: str = Field(default="", description="URL slug")
    name: str = Field(default="", description="Project name")
    summary: str = Field(default="", description="Short description")
    icon: str | None = Field(default=None, description="Icon URL")
    url: str = Field(default="", description="Upstream project page")
    downloads: int = Field(default=0, description="Download count")
    loaders: list[str] = Field(default_factory=list, description="Supported loaders")
    versions: list[str] = Field(default_factory=list, description="Supported game versions")


class Page(BaseModel):
    source: str = Field(description="Sources searched for this request")
    count: int = Field(description="Items in this page")
    total: int = Field(description="Total items found")
    limit: int = Field(description="Page size limit")
    offset: int = Field(description="Result offset")
    failed: list[str] = Field(default_factory=list, description="Sources that failed")
    items: list[Project] = Field(default_factory=list, description="Projects")


def _link(source: str, kind: str, pid: str, slug: str = "") -> str:
    key = slug or pid
    if source == "modrinth":
        return f"https://modrinth.com/{'plugin' if kind == 'plugin' else 'mod'}/{key}"
    if source == "curseforge":
        return f"https://www.curseforge.com/minecraft/{'bukkit-plugins' if kind == 'plugin' else 'mc-mods'}/{key}"
    if source == "hangar":
        return f"https://hangar.papermc.io/{pid}"
    if source == "spiget":
        return f"https://www.spigotmc.org/resources/{pid}"
    return ""


def _client(source: str, base: str, headers: dict | None = None) -> httpx.AsyncClient:
    client = clients.get(source)
    if client is None:
        client = httpx.AsyncClient(
            base_url=base,
            timeout=timeout,
            follow_redirects=True,
            limits=httpx.Limits(max_connections=50, max_keepalive_connections=20, keepalive_expiry=60),
            headers={"User-Agent": agent, "Accept": "application/json", **(headers or {})},
        )
        clients[source] = client
    return client


async def _hold(source: str) -> None:
    cap = limits.get(source) or 120
    while True:
        now = monotonic()
        marks = [stamp for stamp in stamps.get(source, []) if now - stamp < 60]
        stamps[source] = marks
        if len(marks) < cap:
            marks.append(now)
            return
        await asyncio.sleep(max(60 - (now - marks[0]), 0.05))


async def _send(source: str, method: str, base: str, path: str, params: dict | None = None, body: dict | None = None, headers: dict | None = None):
    client = _client(source, base, headers)
    extra = {"User-Agent": agent, **(headers or {})}
    tries = 0
    while True:
        await _hold(source)
        reply = await client.request(method, path, params=params, json=body, headers=extra)
        if reply.status_code == 429 and tries < 2:
            wait = float(reply.headers.get("retry-after") or 0) or 2.0
            await asyncio.sleep(min(wait, 10))
            tries += 1
            continue
        if reply.status_code == 404:
            raise Missing(f"{source} has no such item")
        if reply.status_code >= 400:
            raise Upstream(source, f"{source} responded with {reply.status_code}")
        return reply.json()


async def _stop() -> None:
    for client in clients.values():
        await client.aclose()
    clients.clear()


async def _get(source: str, base: str, path: str, params: dict | None = None, headers: dict | None = None):
    try:
        return await _send(source, "GET", base, path, params=params, headers=headers)
    except (httpx.HTTPError, ValueError) as error:
        raise Upstream(source, f"{source} request failed: {error}") from error
