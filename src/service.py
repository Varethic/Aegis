import asyncio
import logging
from time import monotonic

from src import database
from src.core import Invalid
from src.providers import kinds, sources

logger = logging.getLogger("aegis")
tasks: set[asyncio.Task] = set()
seen: dict[tuple, float] = {}
window = 600
stored = ("modrinth", "hangar")


def _check(kind: str, source: str | None) -> list[str]:
    allowed = kinds.get(kind) or []
    if source is None:
        return list(allowed)
    if source not in allowed:
        raise Invalid(f"source {source} is not available for {kind}")
    return [source]


async def _write(items: list[dict]) -> None:
    rows = [item for item in items if item["source"] in stored]
    if not rows:
        return
    try:
        await database._save(rows)
    except Exception as error:
        logger.warning("index write failed: %s", error)


def _save(items: list[dict]) -> None:
    if not items:
        return
    task = asyncio.create_task(_write(items))
    tasks.add(task)
    task.add_done_callback(tasks.discard)


def _fresh(key: tuple) -> bool:
    stamp = seen.get(key)
    return stamp is not None and monotonic() - stamp < window


def _mark(key: tuple) -> None:
    if len(seen) > 2048:
        seen.clear()
    seen[key] = monotonic()


async def _read(kind: str, chosen: list[str], query: str, loader: str | None, version: str | None, limit: int, offset: int) -> dict | None:
    if not chosen:
        return None
    try:
        return await database._find(kind, chosen, query, loader, version, limit, offset)
    except Exception as error:
        logger.warning("index read failed: %s", error)
        return None


async def _fill(kind: str, chosen: list[str], query: str, loader: str | None, version: str | None, limit: int, offset: int) -> tuple[list[dict], list[str]]:
    results = await asyncio.gather(
        *[sources[name]._search(query, loader, version, limit, offset, kind) for name in chosen],
        return_exceptions=True,
    )
    items: list[dict] = []
    failed: list[str] = []
    errors: list[BaseException] = []
    for name, result in zip(chosen, results):
        if isinstance(result, BaseException):
            failed.append(name)
            errors.append(result)
            logger.warning("search %s failed: %s", name, result)
            continue
        items.extend(result[1])
    if errors and len(errors) == len(chosen):
        raise errors[0]
    items.sort(key=lambda item: item.get("downloads") or 0, reverse=True)
    if kind == "plugin":
        for item in items:
            item["type"] = "plugin"
    return items, failed


async def _none() -> tuple[list[dict], list[str]]:
    return [], []


def _melt(found: dict | None, items: list[dict], limit: int) -> dict:
    rows: dict[tuple, dict] = {}
    for row in (found or {}).get("items") or []:
        rows[(row["source"], row["id"])] = row
    for row in items:
        rows[(row["source"], row["id"])] = row
    base = sorted(rows.values(), key=lambda row: row.get("downloads") or 0, reverse=True)
    total = max((found or {}).get("total") or 0, len(base))
    return {"total": total, "items": base[:limit]}


def _page(found: dict, chosen: list[str], limit: int, offset: int, failed: list[str]) -> dict:
    items = found.get("items") or []
    return {
        "source": "+".join(chosen),
        "count": len(items),
        "total": found.get("total") or len(items),
        "limit": limit,
        "offset": offset,
        "failed": failed,
        "items": items,
    }


async def _search(kind: str, query: str, loader: str | None, version: str | None, source: str | None, limit: int, offset: int) -> dict:
    chosen = _check(kind, source)
    keep = [name for name in chosen if name in stored]
    todo = [name for name in chosen if name not in stored]
    key = (kind, source or "*", query.strip().lower(), (loader or "").lower(), version or "", limit, offset)
    readings = _read(kind, keep, query, loader, version, limit, offset)
    fetching = _fill(kind, todo, query, loader, version, limit, offset) if todo else _none()
    found, (items, failed) = await asyncio.gather(readings, fetching)
    full = found is not None and (len(found["items"]) >= limit or (found["items"] and len(found["items"]) == found["total"] and _fresh(key)))
    if keep and not full:
        more, blown = await _fill(kind, keep, query, loader, version, limit, offset)
        _mark(key)
        _save(more)
        items.extend(more)
        failed.extend(blown)
    return _page(_melt(found, items, limit), chosen, limit, offset, failed)


