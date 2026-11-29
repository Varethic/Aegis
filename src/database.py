import json
import logging
from pathlib import Path
from time import monotonic

import asyncpg

from src.core import database as dsn
from src.core import _link

logger = logging.getLogger("aegis")
pool: asyncpg.Pool | None = None
alive: tuple[float, bool] = (0.0, False)
SCHEMA = Path(__file__).with_name("schema.sql")
INDEX = Path(__file__).with_name("index.sql")


async def _connect() -> None:
    global pool, alive
    alive = (0.0, False)
    pool = await asyncpg.create_pool(dsn=dsn, min_size=2, max_size=10)
    async with pool.acquire() as link:
        await link.execute(SCHEMA.read_text(encoding="utf-8"))
        try:
            await link.execute(INDEX.read_text(encoding="utf-8"))
        except Exception as error:
            logger.warning("trigram index skipped: %s", error)


async def _disconnect() -> None:
    global pool, alive
    alive = (0.0, False)
    if pool is not None:
        await pool.close()
        pool = None


def _pool() -> asyncpg.Pool:
    if pool is None:
        raise RuntimeError("database pool is not ready")
    return pool


def _row(record) -> dict:
    return {
        "id": record["source_id"],
        "source": record["source"],
        "type": record["project_type"],
        "slug": record["slug"] or "",
        "name": record["name"] or "",
        "summary": record["summary"] or "",
        "icon": record["icon_url"],
        "url": _link(record["source"], record["project_type"], record["source_id"], record["slug"] or ""),
        "downloads": record["downloads"] or 0,
        "loaders": list(record["loaders"] or []),
        "versions": list(record["game_versions"] or []),
    }


async def _ping() -> int:
    global alive
    stamp, state = alive
    if state and monotonic() - stamp < 5:
        return 1
    async with _pool().acquire() as link:
        value = await link.fetchval("SELECT 1")
    alive = (monotonic(), True)
    return value


async def _save(rows: list[dict]) -> None:
    if not rows:
        return
    values = [
        (
            row["source"],
            str(row["id"]),
            row.get("type") or "mod",
            row.get("slug") or "",
            row.get("name") or "",
            row.get("summary") or "",
            row.get("icon"),
            int(row.get("downloads") or 0),
            [str(item).lower() for item in row.get("loaders") or []],
            [str(item) for item in row.get("versions") or []],
            json.dumps(row, ensure_ascii=False),
        )
        for row in rows
    ]
    async with _pool().acquire() as link:
        await link.executemany(
            """
            INSERT INTO projects (source, source_id, project_type, slug, name, summary, icon_url, downloads, loaders, game_versions, raw_metadata, cached_at)
            VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11::jsonb, now())
            ON CONFLICT ON CONSTRAINT projects_unique DO UPDATE SET
                project_type = EXCLUDED.project_type,
                slug = EXCLUDED.slug,
                name = EXCLUDED.name,
                summary = EXCLUDED.summary,
                icon_url = EXCLUDED.icon_url,
                downloads = EXCLUDED.downloads,
                loaders = EXCLUDED.loaders,
                game_versions = EXCLUDED.game_versions,
                raw_metadata = EXCLUDED.raw_metadata,
                cached_at = now()
            """,
            values,
        )


async def _prune(keep: list[str]) -> str:
    async with _pool().acquire() as link:
        return await link.execute("DELETE FROM projects WHERE NOT (source = ANY($1::text[]))", list(keep))


async def _find(kind: str, chosen: list[str], query: str, loader: str | None, version: str | None, limit: int, offset: int) -> dict:
    async with _pool().acquire() as link:
        rows = await link.fetch(
            """
            SELECT source, source_id, project_type, slug, name, summary, icon_url, downloads, loaders, game_versions, count(*)
            OVER() AS total
            FROM projects
            WHERE project_type = $1
              AND ($2 = '' OR (name || ' ' || summary) ILIKE '%' || $2 || '%')
              AND ($3 = '' OR $3 = ANY(loaders))
              AND ($4 = '' OR $4 = ANY(game_versions))
              AND (cardinality($5::text[]) = 0 OR source = ANY($5::text[]))
            ORDER BY downloads DESC, name ASC
            LIMIT $6 OFFSET $7
            """,
            kind,
            (query or "").strip(),
            (loader or "").lower(),
            version or "",
            list(chosen),
            limit,
            offset,
        )
    return {"total": rows[0]["total"] if rows else 0, "items": [_row(row) for row in rows]}
