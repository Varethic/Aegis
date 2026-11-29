from urllib.parse import quote

from src.core import _get, _link

source = "spiget"
base = "https://api.spiget.org/v2"


async def _search(query: str, loader: str | None, version: str | None, limit: int, offset: int, kind: str) -> tuple[int, list[dict]]:
    if query:
        path = f"/search/resources/{quote(query, safe='')}"
        params = {"field": "name", "limit": limit, "offset": offset, "sort": "-downloads"}
    else:
        path = "/resources"
        params = {"sort": "-downloads", "size": limit, "page": offset // limit + 1}
    data = await _get(source, base, path, params=params)
    rows = [_full(item) for item in data or []]
    if version:
        rows = [item for item in rows if version in item["versions"]]
    return offset + len(rows), rows


def _icon(item: dict) -> str | None:
    value = (item.get("icon") or {}).get("url")
    if not value:
        return None
    return value if value.startswith("http") else f"https://www.spigotmc.org/{value}"


def _full(item: dict) -> dict:
    return {
        "id": str(item.get("id") or ""),
        "source": source,
        "type": "plugin",
        "slug": "",
        "name": item.get("name") or "",
        "summary": item.get("tag") or "",
        "icon": _icon(item),
        "url": _link(source, "plugin", str(item.get("id") or "")),
        "downloads": item.get("downloads") or 0,
        "loaders": ["spigot"],
        "versions": [str(value) for value in item.get("testedVersions") or []],
    }
