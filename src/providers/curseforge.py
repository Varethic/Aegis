from src.core import Upstream, curseforge, _get, _link

source = "curseforge"
base = "https://api.curseforge.com/v1"
game = 432
classes = {"mod": 6, "plugin": 5}
names = {1: "forge", 2: "cauldron", 3: "liteloader", 4: "fabric", 5: "quilt", 6: "neoforge"}
engines = {"forge": 1, "cauldron": 2, "liteloader": 3, "fabric": 4, "quilt": 5, "neoforge": 6}


def _headers() -> dict:
    if not curseforge:
        raise Upstream(source, "CurseForge API key is missing (Curseforge)")
    return {"x-api-key": curseforge}


async def _search(query: str, loader: str | None, version: str | None, limit: int, offset: int, kind: str) -> tuple[int, list[dict]]:
    params = {
        "gameId": game,
        "classId": classes.get(kind, 6),
        "searchFilter": query,
        "index": offset,
        "pageSize": min(limit, 50),
        "sortField": 6,
        "sortOrder": "desc",
    }
    if kind == "mod" and loader in engines:
        params["modLoaderType"] = engines[loader]
    if version:
        params["gameVersion"] = version
    data = await _get(source, base, "/mods/search", params=params, headers=_headers())
    return (data.get("pagination") or {}).get("totalCount") or 0, [_full(item) for item in data.get("data") or []]


def _full(item: dict) -> dict:
    indexes = item.get("latestFilesIndexes") or []
    kind = "plugin" if item.get("classId") == classes["plugin"] else "mod"
    pid = str(item.get("id") or "")
    return {
        "id": pid,
        "source": source,
        "type": kind,
        "url": _link(source, kind, pid, item.get("slug") or ""),
        "slug": item.get("slug") or "",
        "name": item.get("name") or "",
        "summary": item.get("summary") or "",
        "icon": (item.get("logo") or {}).get("thumbnailUrl"),
        "downloads": item.get("downloadCount") or 0,
        "loaders": sorted({names[key] for key in (row.get("modLoader") for row in indexes) if key in names}),
        "versions": sorted({row["gameVersion"] for row in indexes if row.get("gameVersion")}, reverse=True),
    }
