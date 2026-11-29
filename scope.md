## Aegis — Minecraft mods and plugins search API

- Sources
  - mods: Modrinth (https://api.modrinth.com/v2), CurseForge (https://api.curseforge.com/v1)
  - plugins: Modrinth (https://api.modrinth.com/v2), CurseForge (https://api.curseforge.com/v1), Hangar (https://hangar.papermc.io/api/v1), SpigotMC via Spiget (https://api.spiget.org/v2)

- Authentication and headers
  - Callers must send `User-Agent` on every request except `/v1/health` and documentation routes
  - Aegis sends its own `User-Agent` on every upstream request
  - CurseForge requires `x-api-key` (value from `Curseforge` in `.env`)

- Database (index)
  - PostgreSQL (Neon)
  - Table `projects` (source, source_id, project_type, slug, name, summary, icon_url, downloads, loaders, game_versions, raw_metadata, cached_at)
  - Persist Modrinth and Hangar only; CurseForge and SpigotMC are always fetched live

- Disclaimer
  - Unofficial project, not affiliated with any provider
  - Third-party data and trademarks belong to their owners; no warranty or liability
  - Users supply their own API keys and use them within provider terms
  - Commercial use is allowed under MIT, subject to provider terms and your own keys
  - See DISCLAIMER.md

- Routes
  - `GET /v1/health`
  - `GET /v1/mods/search` (q, loader, version, source, limit, offset)
  - `GET /v1/plugin/search` (q, platform, version, source, limit, offset)
