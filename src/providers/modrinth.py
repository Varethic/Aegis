import json

from src.core import _get, _link

source = "modrinth"
base = "https://api.modrinth.com/v2"
mods = ("forge", "fabric", "quilt", "neoforge", "liteloader", "rift", "risugami", "modloader")
plugins = ("bukkit", "paper", "spigot", "purpur", "folia", "velocity", "bungeecord", "waterfall", "geyser", "sponge")


async def _search(query: str, loader: str | None, version: str | None, limit: int, offset: int, kind: str) -> tuple[int, list[dict]]:
    facets = [["project_type:mod"]]
    if loader:
        facets.append([f"categories:{loader}"])
    else:
        facets.append([f"categories:{item}" for item in (plugins if kind == "plugin" else mods)])
    if version:
        facets.append([f"versions:{version}"])
    data = await _get(
        source,
        base,
        "/search",
        params={
            "query": query,
            "facets": json.dumps(facets),
            "limit": limit,
            "offset": offset,
            "index": "relevance" if query else "downloads",
        },
    )
    return data.get("total_hits") or 0, [_hit(item) for item in data.get("hits") or []]


def _hit(item: dict) -> dict:
    return {
        "id": item.get("project_id") or "",
        "source": source,
        "type": item.get("project_type") or "mod",
        "slug": item.get("slug") or "",
        "name": item.get("title") or "",
        "summary": item.get("description") or "",
        "icon": item.get("icon_url"),
        "url": _link(source, item.get("project_type") or "mod", item.get("project_id") or "", item.get("slug") or ""),
        "downloads": item.get("downloads") or 0,
        "loaders": item.get("display_categories") or item.get("categories") or [],
        "versions": item.get("versions") or [],
    }
