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

Initialize the local database and settings:

```powershell
uv run python -m housing_hunter.main
```

User data is stored outside the install directory under `%APPDATA%/HousingHunter`. The application currently contains the Phase 2 project foundation, configuration, and database layer; the desktop interface and source integrations are later phases.

## Project documents

See `docs/PLAN.md` for phase gates and `docs/ARCHITECTURE.md` for module boundaries. Source candidates remain unverified and disabled until reviewed and approved.

