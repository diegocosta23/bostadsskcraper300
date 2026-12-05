# Housing Hunter

Housing Hunter is a Windows desktop application for finding and managing verified first-hand rental opportunities in Solna and Sundbyberg. It is being developed in controlled phases; no source is monitored until its access method and approval are recorded.

## Development setup

Requirements: Python 3.12 and `uv`.

```powershell
uv sync
uv run pytest -q
uv run ruff check .
uv run ruff format --check .
uv run mypy src
```

Start the desktop application:

```powershell
uv run housing-hunter
```

User data is stored outside the install directory under `%APPDATA%/HousingHunter`. Pass `--data-dir <path>` to use an isolated data directory. The current desktop app includes navigation, overview, editable settings, and a paged listing workspace with search, area/status filters, favorites, source links, and CSV/Excel export. A policy-gated source-access framework is implemented for approved APIs, feeds, and permitted HTML, but no real source is enabled and there is no scan UI yet. Production starts with an empty listing database; tests use mocked HTTP responses and explicitly labelled DEMO fixtures.

## Project documents

See `docs/PLAN.md` for phase gates and `docs/ARCHITECTURE.md` for module boundaries. Source candidates remain unverified and disabled until reviewed and approved.
