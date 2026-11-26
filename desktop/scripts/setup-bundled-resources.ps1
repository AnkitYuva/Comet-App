<#
.SYNOPSIS
    Download and setup bundled resources for Comet Windows installer

.DESCRIPTION
    Downloads and extracts:
    - Python 3.11 embedded (python-3.11-embed-amd64.zip)
    - Node.js 20 LTS portable (node-v20.x.x-win-x64.zip)
    - llama-server prebuilt binary for Windows

.EXAMPLE
    .\scripts\setup-bundled-resources.ps1
#>

param()

$desktop = Split-Path -Parent $PSScriptRoot
$ErrorActionPreference = "Stop"

$resources = @(
    @{
        Name = "Python 3.11 Embedded"
        Version = "3.11.9"
        Url = "https://www.python.org/ftp/python/3.11.9/python-3.11.9-embed-amd64.zip"
        TargetDir = "python-embed"
        Archive = "python-3.11.9-embed-amd64.zip"
        Extract = $true
    }
    @{
        Name = "Node.js 20 LTS Portable"
        Version = "20.18.0"
        Url = "https://nodejs.org/dist/v20.18.0/node-v20.18.0-win-x64.zip"
        TargetDir = "nodejs-portable"
        Archive = "node-v20.18.0-win-x64.zip"
        Extract = $true
        Rename = "nodejs-portable"
    }
    @{
        Name = "llama-server"
        Version = "b4424"
        Url = "https://github.com/ggerganov/llama.cpp/releases/download/b4424/llama-b4424-win64.zip"
        TargetDir = "llama-server"
        Archive = "llama-b4424-win64.zip"
        Extract = $true
        Filter = "llama-server*,llama-cli*"
    }
)

function Download-File {
    param(
        [string]$Url,
        [string]$DestPath
    )

    Write-Host "Downloading $Url..."
    try {
        $progress = $null
        $wc = New-Object System.Net.WebClient
        $wc.DownloadProgressChanged += {
            param($sender, $e)
            Write-Progress -Activity "Downloading" -Status "$($e.ProgressPercentage)% complete" -PercentComplete $e.ProgressPercentage
        }
        $wc.DownloadFile($Url, $DestPath)
        Write-Host "  Download complete!"
    } catch {
        Write-Error "Failed to download: $($_.Exception.Message)"
        if (Test-Path $DestPath) { Remove-Item $DestPath -Force }
        throw
    }
}

function Extract-Zip {
    param(
        [string]$ArchivePath,
        [string]$TargetDir,
        [string]$Rename,
        [string]$Filter
    )

    Write-Host "Extracting $ArchivePath to $TargetDir..."

    if (-not (Test-Path $TargetDir)) {
        New-Item -ItemType Directory -Path $TargetDir -Force | Out-Null
    }

    try {
        # Use Expand-Archive (PowerShell 5.0+)
        $tempExtract = Join-Path $env:TEMP "comet-extract-$(Get-Random)"
        Expand-Archive -Path $ArchivePath -DestinationPath $tempExtract -Force

        # Handle rename (strip top-level folder)
        $sourceDir = $tempExtract
        if ($Rename) {
            $subDirs = Get-ChildItem -Path $tempExtract -Directory
            if ($subDirs.Count -eq 1) {
                $sourceDir = $subDirs[0].FullName
            }
        }

        # Copy files with optional filter
        $files = Get-ChildItem -Path $sourceDir -Recurse -File
        $copied = 0

        foreach ($file in $files) {
            $relativePath = $file.FullName.Substring($sourceDir.Length + 1)

            # Apply filter if provided
            if ($Filter) {
                $match = $false
                $patterns = $Filter.Split(',')
                foreach ($pattern in $patterns) {
                    if ($file.Name -like $pattern.Trim()) {
                        $match = $true
                        break
                    }
                }
                if (-not $match) { continue }
            }

            $destFile = Join-Path $TargetDir $relativePath
            $destDir = Split-Path -Parent $destFile
            if (-not (Test-Path $destDir)) {
                New-Item -ItemType Directory -Path $destDir -Force | Out-Null
            }
            Copy-Item -Path $file.FullName -Destination $destFile -Force
            $copied++
        }

        # Cleanup
        Remove-Item -Path $tempExtract -Recurse -Force -ErrorAction SilentlyContinue

        Write-Host "  Extracted $copied files"
    } catch {
        Write-Error "Failed to extract: $($_.Exception.Message)"
        throw
    }
}

function Get-DirSize {
    param([string]$Path)
    $size = 0
    try {
        $items = Get-ChildItem -Path $Path -Recurse -File -ErrorAction SilentlyContinue
        $size = ($items | Measure-Object -Property Length -Sum).Sum
    } catch {}
    return $size
}

Write-Host "Setting up bundled resources for Comet Windows installer..."
Write-Host "================================================================"

foreach ($resource in $resources) {
    Write-Host ""
    Write-Host "=== Setting up $($resource.Name) ==="

    $targetDir = Join-Path $desktop $resource.TargetDir
    $archivePath = Join-Path $desktop $resource.Archive

    # Check if already exists
    if (Test-Path $targetDir -and (Get-ChildItem -Path $targetDir)) {
        Write-Host "✓ $($resource.Name) already exists at $targetDir"
        continue
    }

    # Download if archive doesn't exist
    if (-not (Test-Path $archivePath)) {
        try {
            Download-File -Url $resource.Url -DestPath $archivePath
        } catch {
            Write-Warning "Failed to download $($resource.Name): $($_.Exception.Message)"
            Write-Host "  Manual download: $($resource.Url)"
            Write-Host "  Extract to: $targetDir"
            continue
        }
    } else {
        Write-Host "✓ Archive already downloaded: $($resource.Archive)"
    }

    # Extract
    if ($resource.Extract) {
        try {
            Extract-Zip -ArchivePath $archivePath -TargetDir $targetDir -Rename $resource.Rename -Filter $resource.Filter
            Write-Host "✓ $($resource.Name) ready at $targetDir"
        } catch {
            Write-Error "Failed to extract $($resource.Name): $($_.Exception.Message)"
        }
    }
}

Write-Host ""
Write-Host "================================================================"
Write-Host "Resource setup complete!"
Write-Host ""
Write-Host "Next steps:"
Write-Host "  1. Run 'npm run build:win' to build the installer"
Write-Host "  2. Run 'npm run build:win:portable' for portable version"
Write-Host "  3. Run 'npm run build:win:nsis' for NSIS installer only"
Write-Host ""

# Show sizes
Write-Host "Resource sizes:"
foreach ($resource in $resources) {
    $targetDir = Join-Path $desktop $resource.TargetDir
    if (Test-Path $targetDir) {
        $size = Get-DirSize -Path $targetDir
        $sizeMB = [math]::Round($size / 1MB, 1)
        Write-Host "  $($resource.Name): $sizeMB MB"
    }
}