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

User data is stored outside the install directory under `%APPDATA%/HousingHunter`. Pass `--data-dir <path>` to use an isolated data directory. The current desktop app includes navigation, overview, editable settings, a paged listing workspace, and a manual source-discovery inbox. A policy-gated source-access framework exists for approved APIs, feeds, and permitted HTML, but no real source or search provider is enabled. Discovery accepts user-provided URLs/text and never fetches a submitted URL. Pasted Swedish text can be explicitly parsed into an unverified listing with evidence and tri-state criteria. Production starts with an empty listing database; tests use mocked HTTP responses and explicitly labelled DEMO fixtures. See `docs/PHASE7_IMPLEMENTATION.md` for parser and scoring limits.

## Project documents

See `docs/USER_GUIDE.md` for end-user instructions, `docs/PLAN.md` for phase status, and `docs/ARCHITECTURE.md` for module boundaries. Source candidates remain unverified and disabled until reviewed and approved.

## Windows package

On Windows with Python 3.12 and `uv`, run `powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1`. This creates a PyInstaller one-folder app under `dist\HousingHunter` and, when Inno Setup 6 is installed, a per-user-capable installer under `dist\installer`. See `docs/PACKAGING.md` for build limits and verification details.
