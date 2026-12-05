# Windows packaging

Housing Hunter is packaged as a PyInstaller one-folder application and an optional Inno Setup installer. The target is 64-bit Windows 10/11 with no separately installed Python runtime. Run this from a Windows checkout with Python 3.12 and `uv`:

```powershell
powershell -ExecutionPolicy Bypass -File packaging\build_windows.ps1
```

The folder build is written to `dist\HousingHunter`; if Inno Setup 6 is found, the installer is written to `dist\installer\Housing-Hunter-Setup-0.1.0-x64.exe`. The installer requests the current user's scope and does not bundle or install source adapters. User data is stored in `%APPDATA%\HousingHunter`, outside the installation directory. Uninstall intentionally preserves that directory.

## Verification

- PyInstaller one-folder build completed on the development Windows environment.
- The packaged executable started with an isolated data directory, created and migrated its SQLite database, and passed SQLite integrity checking.
- The Inno Setup installer compiled and ran silently into an isolated test directory. The installed app started, created/migrated its database, and passed SQLite integrity checking.
- Silent uninstall removed the isolated program directory while preserving the database, settings, and data subdirectories.
- The current environment is Windows, but no clean Windows 10/11 virtual machine was available. A clean-machine compatibility run remains a release validation step.

## Release limits

The build is x64-only. Code signing, SmartScreen reputation, an auto-updater, and an installer upgrade/migration test are not configured. Test and build artifacts under `dist` are local outputs and are not committed. Rebuild the app and installer from the tagged source on a clean Windows release machine before distribution. See `USER_GUIDE.md` for user-facing operation, data protection, and troubleshooting notes.
