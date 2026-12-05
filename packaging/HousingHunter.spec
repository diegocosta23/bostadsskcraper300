# PyInstaller one-folder Windows distribution.
from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

root = Path(SPECPATH).resolve().parent
a = Analysis(
    [str(root / "src" / "housing_hunter" / "main.py")],
    pathex=[str(root / "src")],
    binaries=[],
    datas=[
        (str(root / "alembic.ini"), "."),
        (str(root / "migrations"), "migrations"),
    ],
    hiddenimports=[
        *collect_submodules("housing_hunter"),
        *collect_submodules(
            "alembic", filter=lambda name: not name.startswith("alembic.testing")
        ),
        "logging.config",
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=1,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="HousingHunter",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="HousingHunter",
)
