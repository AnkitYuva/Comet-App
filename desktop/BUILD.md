# Comet Desktop - Windows Installer Build Guide

## Overview

This directory contains the Electron desktop app for Comet and scripts to build professional Windows installers with bundled runtimes.

## Prerequisites

- **Node.js** 18+ and npm
- **NSIS** (Nullsoft Scriptable Install System) - `winget install NSIS.NSIS`
- **Python** 3.10+ (for building, not required for the final installer)
- **Git** (for version info)

## Quick Start

```bash
cd desktop

# 1. Install dependencies
npm install

# 2. Download bundled resources (Python, Node.js, llama-server)
npm run setup:resources
# OR: node scripts/setup-bundled-resources.js
# OR: PowerShell: .\scripts\setup-bundled-resources.ps1

# 3. Build everything
npm run build:all
# OR: node scripts/build-all.js

# Output: dist/Comet-Setup-<version>.exe and dist/Comet-<version>-Windows-Portable.exe
```

## NPM Scripts

| Script | Description |
|--------|-------------|
| `npm run build:win` | Build NSIS installer + portable (electron-builder) |
| `npm run build:win:nsis` | Build NSIS installer only |
| `npm run build:win:portable` | Build portable version only |
| `npm run build:all` | Complete build with all steps |
| `npm run setup:resources` | Download bundled resources |
| `npm run package` | Package with electron-packager (legacy) |
| `npm run installer` | Build NSIS installer (legacy) |
| `npm run standalone` | Build standalone installer (legacy) |

## Bundled Resources

The installer includes these runtimes (no separate installation needed):

| Resource | Version | Purpose | Size |
|----------|---------|---------|------|
| Python Embedded | 3.11.9 | Run Comet web UI | ~15 MB |
| Node.js Portable | 20.18.0 LTS | Run freellmapi server | ~25 MB |
| llama-server | b4424 | Local LLM inference | ~50 MB |

### Downloading Resources

```bash
# Automatic (recommended)
npm run setup:resources

# Manual: Download and extract to these folders:
desktop/
├── python-embed/          # python-3.11.9-embed-amd64.zip contents
├── nodejs-portable/       # node-v20.18.0-win-x64.zip contents (renamed)
└── llama-server/          # llama-b4424-win64.zip (llama-server.exe, llama-cli.exe)
```

### Resource URLs

- **Python**: https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip
- **Node.js**: https://nodejs.org/dist/v20.18.0/node-v20.18.0-win-x64.zip
- **llama.cpp**: https://github.com/ggerganov/llama.cpp/releases/download/b4424/llama-b4424-win64.zip

## Installer Features

### NSIS Installer (`Comet-Setup-<version>.exe`)

- ✅ Custom branding with Comet icon
- ✅ Start Menu shortcut (with Uninstall and Documentation)
- ✅ Optional Desktop shortcut
- ✅ Auto-launch on install completion
- ✅ Clean uninstaller (removes shortcuts, app folder, registry)
- ✅ Version management from package.json
- ✅ Per-user installation (no admin required)
- ✅ Auto-updater support (checks for updates on GitHub)

### Portable Version (`Comet-<version>-Windows-Portable.exe`)

- ✅ Single executable, no installation
- ✅ Runs from any location (USB, network drive)
- ✅ Self-contained with all bundled resources
- ✅ Stores settings in executable directory

## Configuration Files

| File | Purpose |
|------|---------|
| `package.json` | Project config, dependencies, build scripts |
| `electron-builder.yml` | electron-builder configuration |
| `build/installer.nsh` | Custom NSIS functions |
| `build/license.txt` | License shown during install |
| `build/icon.ico` | Application icon |

## Code Signing (Production)

For production releases, configure code signing in `electron-builder.yml`:

```yaml
win:
  certificateFile: "cert.pfx"
  certificatePassword: "env:CERT_PASSWORD"
  signtoolOptions:
    certificateFile: "cert.pfx"
    certificatePassword: "env:CERT_PASSWORD"
  rfc3161TimeStampServer: "http://timestamp.digicert.com"
```

Set environment variable:
```bash
set CERT_PASSWORD=your_password
```

## Auto-Updater

The app checks for updates on startup and every 10 minutes by looking for:
- `desktop/dist/Comet-Setup-<version>.exe` in the Comet folder
- GitHub Releases (configured in `electron-builder.yml`)

When update found: Shows "Relaunch to update" button → runs installer silently → restarts app.

## Directory Structure

```
desktop/
├── main.js                      # Electron main process
├── preload.js                   # Preload script
├── package.json                 # Package config
├── electron-builder.yml         # Builder config
├── installer.nsi                # Legacy NSIS script
├── build/
│   ├── icon.ico                 # App icon
│   ├── installer.nsh            # Custom NSIS functions
│   └── license.txt              # License text
├── scripts/
│   ├── build-win.js             # Build NSIS installer
│   ├── build-portable.js        # Build portable version
│   ├── build-installer.js       # Build installer (detailed)
│   ├── build-all.js             # Complete build pipeline
│   ├── setup-bundled-resources.js   # Download resources (Node.js)
│   ├── setup-bundled-resources.ps1  # Download resources (PowerShell)
│   ├── download-optional-installers.js  # Ollama, LM Studio
│   └── make-*.js                # Legacy build scripts
├── python-embed/                # Bundled Python (gitignored)
├── nodejs-portable/             # Bundled Node.js (gitignored)
├── llama-server/                # Bundled llama-server (gitignored)
├── optional-installers/         # Ollama, LM Studio (gitignored)
└── dist/                        # Build output (gitignored)
```

## Troubleshooting

### NSIS Not Found
```bash
winget install NSIS.NSIS
# Or download from https://nsis.sourceforge.io/Download
```

### Python Not Bundled
```bash
# Run setup script
npm run setup:resources

# Or manually:
# 1. Download python-3.11.9-embed-amd64.zip
# 2. Extract to desktop/python-embed/
```

### Build Fails with "ENOENT"
- Ensure `npm run package` completes first
- Check `dist/Comet-win32-x64/Comet.exe` exists

### Code Signing Fails
- Set `CSC_IDENTITY_AUTO_DISCOVERY=false` (already in scripts)
- Ensure certificate is valid and password is set

### Large Installer Size
- The bundled resources add ~90 MB
- Use `--compression maximum` (already configured)
- Consider excluding llama-server if not needed

## Legacy Build System

The original build scripts (`make-installer.js`, `make-standalone.js`, `installer.nsi`) are preserved for backward compatibility. They create:
- `Comet-Setup-<version>.exe` - Installer that runs Python from source folder
- `Comet-<version>-Windows.exe` - Standalone with bundled Python

The new electron-builder system creates:
- `Comet-Setup-<version>.exe` - Professional installer with all bundled resources
- `Comet-<version>-Windows-Portable.exe` - Portable version

## CI/CD Integration

For GitHub Actions, see `.github/workflows/build-windows.yml` (create if needed):

```yaml
- name: Setup Node.js
  uses: actions/setup-node@v4
  with:
    node-version: '20'

- name: Install dependencies
  run: npm ci

- name: Setup resources
  run: npm run setup:resources

- name: Build
  run: npm run build:all
  env:
    CSC_IDENTITY_AUTO_DISCOVERY: false
    # CERT_PASSWORD: ${{ secrets.CERT_PASSWORD }}

- name: Upload artifacts
  uses: actions/upload-artifact@v4
  with:
    name: windows-installer
    path: desktop/dist/*.exe
```