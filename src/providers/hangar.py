from src.core import _get, _link

source = "hangar"
base = "https://hangar.papermc.io/api/v1"
platforms = ("PAPER", "WATERFALL", "VELOCITY")


def _platform(loader: str | None, version: str | None) -> str | None:
    if loader and loader.upper() in platforms:
        return loader.upper()
    if version:
        return "PAPER"
    return None


async def _search(query: str, loader: str | None, version: str | None, limit: int, offset: int, kind: str) -> tuple[int, list[dict]]:
    params = {"q": query, "limit": limit, "offset": offset}
    spot = _platform(loader, version)
    if spot:
        params["platform"] = spot
    if version:
        params["version"] = version
    data = await _get(source, base, "/projects", params=params)
    total = (data.get("pagination") or {}).get("count") or 0
    return total, [_full(item) for item in data.get("result") or []]


def _full(item: dict) -> dict:
    space = item.get("namespace") or {}
    stats = item.get("stats") or {}
    supported = item.get("supportedPlatforms") or {}
    owner = space.get("owner") or ""
    slug = space.get("slug") or ""
    return {
        "id": f"{owner}/{slug}".strip("/"),
        "source": source,
        "type": "plugin",
        "slug": slug,
        "name": item.get("name") or "",
        "summary": item.get("description") or "",
        "icon": item.get("avatarUrl"),
        "url": _link(source, "plugin", f"{owner}/{slug}".strip("/")),
        "downloads": stats.get("downloads") or 0,
        "loaders": sorted(supported),
        "versions": sorted({value for group in supported.values() for value in group or []}, reverse=True),
    }
