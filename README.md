# Aegis

Unified search API for Minecraft **mods** and **plugins**, aggregating Modrinth, CurseForge, Hangar and SpigotMC behind a single endpoint.

Aegis acts as the middleman: clients call us once, we merge and de-duplicate results, and we keep a PostgreSQL index so most responses never touch the upstream APIs.

[![Python](https://img.shields.io/badge/python-3.10%2B-blue)](https://www.python.org)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.165-009688)](https://fastapi.tiangolo.com)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

## Features

- Search mods from Modrinth and CurseForge
- Search plugins from Modrinth, CurseForge, Hangar and SpigotMC
- Merge results from every source in one request, de-duplicate by `(source, id)` and sort by downloads
- Serve from the PostgreSQL index first, call upstream only to fill or refresh
- Require an inbound `User-Agent` and send ours on every upstream request
- Per-source rate limiting with automatic `429` retry
- Gzip responses with `Cache-Control: public, max-age=60`
- Persist only Modrinth and Hangar data; CurseForge and SpigotMC are always fetched live

## Project layout

```
Aegis/
├── app.py               # uvicorn entry point
├── requirements.txt
├── scope.md             # API scope
├── .env.example
├── DISCLAIMER.md
├── LICENSE
└── src/
    ├── main.py          # FastAPI app, middleware, routes
    ├── core.py          # settings, models, upstream helpers
    ├── service.py       # search, merge and cache logic
    ├── database.py      # PostgreSQL index
    ├── schema.sql       # table definition
    ├── index.sql        # trigram index
    └── providers/       # modrinth, curseforge, hangar, spiget
```

## Requirements

- Python 3.10+
- PostgreSQL 14+ (with `pg_trgm`), Neon recommended
- A CurseForge API key

## Install

```bash
git clone https://github.com/Varethic/Aegis.git
cd Aegis
python -m venv .venv
source .venv/bin/activate        # Windows: .\.venv\Scripts\activate
pip install -r requirements.txt
```

## Configuration

Copy `.env.example` to `.env` and fill in the values.

| Variable | Required | Default | Description |
|---|---|---|---|
| `Database` | yes | — | PostgreSQL connection string |
| `Curseforge` | yes | — | CurseForge API key, sent as `x-api-key` |
| `UserAgent` | no | `Varethic/Aegis/1.56.0 (https://github.com/Varethic/Aegis)` | Upstream User-Agent |
| `Host` | no | `0.0.0.0` | Bind address |
| `Port` | no | `8000` | Server port |
| `Timeout` | no | `20` | Upstream timeout in seconds |

## Run

```bash
python app.py
# or
uvicorn src.main:app --host 0.0.0.0 --port 8000
```

The table and trigram index are created on startup. If the database is unreachable the API still serves live upstream results.

- Swagger UI: `http://127.0.0.1:8000/docs`
- OpenAPI: `http://127.0.0.1:8000/openapi.json`

## Endpoints

Every request needs a `User-Agent` header, except `/v1/health` and the documentation routes.

### `GET /v1/health`

```bash
curl -H "User-Agent: MyLauncher/1.0" http://127.0.0.1:8000/v1/health
```

```json
{"status": "healthy", "database": "ok", "cached": ["hangar", "modrinth"], "sources": ["curseforge", "hangar", "modrinth", "spiget"]}
```

Returns `503` with `"status": "unhealthy"` when the database check fails.

### `GET /v1/mods/search`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `q` | string | empty | Search text, empty for popular projects |
| `loader` | string | — | `fabric`, `forge`, `neoforge`, `quilt`, ... |
| `version` | string | — | Game version, e.g. `1.21.1` |
| `source` | string | — | `modrinth` or `curseforge` |
| `limit` | int | `20` | Results per page, 1-50 |
| `offset` | int | `0` | Result offset |

```bash
curl -H "User-Agent: MyLauncher/1.0" \
  "http://127.0.0.1:8000/v1/mods/search?q=jei&loader=fabric&limit=2"
```

```json
{
  "source": "modrinth+curseforge",
  "count": 2,
  "total": 21,
  "limit": 2,
  "offset": 0,
  "failed": [],
  "items": [
    {
      "id": "P1OZGk5p",
      "source": "modrinth",
      "type": "mod",
      "slug": "jei",
      "name": "Just Enough Items",
      "summary": "View items and recipes",
      "icon": "https://cdn.modrinth.com/data/P1OZGk5p/icon.png",
      "url": "https://modrinth.com/mod/jei",
      "downloads": 123456789,
      "loaders": ["fabric", "forge", "neoforge"],
      "versions": ["1.21.1", "1.21"]
    }
  ]
}
```

### `GET /v1/plugin/search`

| Parameter | Type | Default | Description |
|---|---|---|---|
| `q` | string | empty | Search text, empty for popular projects |
| `platform` | string | — | `paper`, `velocity`, `bungeecord`, `waterfall`, ... |
| `version` | string | — | Game version, e.g. `1.21.1` |
| `source` | string | — | `modrinth`, `curseforge`, `hangar` or `spiget` |
| `limit` | int | `20` | Results per page, 1-50 |
| `offset` | int | `0` | Result offset |

```bash
curl -H "User-Agent: MyLauncher/1.0" \
  "http://127.0.0.1:8000/v1/plugin/search?q=viaversion&platform=paper"
```

## Response fields

**Project**

| Field | Type | Description |
|---|---|---|
| `id` | string | Project id from the source |
| `source` | string | `modrinth`, `curseforge`, `hangar` or `spiget` |
| `type` | string | `mod` or `plugin` |
| `slug` | string | URL slug, may be empty |
| `name` | string | Project name |
| `summary` | string | Short description |
| `icon` | string \| null | Icon URL |
| `url` | string | Upstream project page |
| `downloads` | int | Download count |
| `loaders` | string[] | Supported loaders or platforms |
| `versions` | string[] | Supported game versions |

**Page**

| Field | Type | Description |
|---|---|---|
| `source` | string | Sources searched, joined with `+` |
| `count` | int | Items in this page |
| `total` | int | Items found in our index plus live sources |
| `limit` | int | Page size limit |
| `offset` | int | Result offset |
| `failed` | string[] | Sources that failed for this request |
| `items` | Project[] | Projects |

## How it works

1. Validate `User-Agent`, resolve the source list for the requested type and optional `source` filter.
2. Read the index for stored sources (Modrinth, Hangar) while fetching live sources (CurseForge, SpigotMC) in parallel.
3. If indexed results are insufficient and the query was not refreshed in the last 10 minutes, fetch more from upstream and write back to the index.
4. Merge, de-duplicate by `(source, id)`, sort by downloads, then apply `limit`/`offset`.
5. Return gzipped JSON with `Cache-Control: public, max-age=60`.

## Errors

| Status | `error` | Meaning |
|---|---|---|
| `400` | `invalid` | Missing `User-Agent` or invalid parameter |
| `404` | `notfound` | Upstream has no such item |
| `502` | `upstream` | Upstream request failed, `source` names the provider |
| `503` | — | `/v1/health` reports an unhealthy database |

## Caching policy

| Source | Persisted | Reason |
|---|---|---|
| Modrinth | yes | Terms allow caching and require a unique User-Agent |
| Hangar | yes | Terms impose no caching restrictions |
| CurseForge | no | Third-party API terms forbid storing or caching data (section 2(e)) |
| SpigotMC (Spiget) | no | Data originates from a site whose terms forbid scraping |

Only public project metadata is stored, never user data or files.

## Performance

Warm local measurements: `/v1/health` 2 ms, `/v1/mods/search` 75 ms, `/v1/plugin/search` 70 ms. Gains come from gzip, skipping duplicate Pydantic validation, a 5-second database ping cache, parallel index reads and live fetches, tuned httpx pools and short-lived caches.

## Disclaimer

Aegis is an unofficial project and is **not affiliated with or endorsed by** Modrinth, CurseForge, Overwolf, Hangar, PaperMC, SpigotMC or Spiget.

It calls third-party public APIs and returns public project metadata only. All data, files, names and trademarks belong to their respective owners and providers. Third-party APIs may change, rate limit or block access at any time, so results may become unavailable or incomplete without notice.

You must supply your own provider API keys, keep them secret, and use them within each provider's terms. Commercial use is permitted under the MIT license, but you remain responsible for complying with provider terms and must not imply endorsement. You agree not to use Aegis to bypass rate limits, access controls or paywalls, to bulk-scrape provider data, or to resell provider data as your own.

To the fullest extent permitted by law, the authors accept **no responsibility or liability** for any damage, loss or claim arising from use of this project or the third-party services it accesses, including revoked API keys, restricted accounts, incorrect data, or harm from files downloaded through provider links. Use it entirely at your own risk.

Read the full [DISCLAIMER.md](DISCLAIMER.md).

## License

Released under the [MIT License](LICENSE).
