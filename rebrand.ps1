#!/usr/bin/env pwsh
# Rebrand script: Replace all old branding with new Comet/AnkitYuva branding

$root = "C:\Users\ankit\Downloads\Newww\Comet"

# Get all files (excluding node_modules, .git, dist, build, lock files)
$files = Get-ChildItem -Path $root -Recurse -File |
    Where-Object {
        $_.FullName -notmatch '\\.git\\' -and
        $_.FullName -notmatch '\\node_modules\\' -and
        $_.FullName -notmatch '\\.next\\' -and
        $_.FullName -notmatch '\\dist\\' -and
        $_.FullName -notmatch '\\build\\' -and
        $_.FullName -notmatch '\\.merge-team\\' -and
        $_.Extension -notin @('.lock', '.nsh', '.webmanifest', '.ico', '.png', '.jpg', '.jpeg', '.gif', '.webp', '.woff', '.woff2', '.ttf', '.eot', '.map', '.gz', '.zip', '.exe', '.dll', '.so', '.dylib')
    }

$replacements = @(
    # Main branding
    @{ Pattern = 'Comet'; Replacement = 'Comet' }
    @{ Pattern = 'WHITETOWERAI|AnkitYuva|ankityuva'; Replacement = 'AnkitYuva' }
    @{ Pattern = 'AnkitYuva'; Replacement = 'AnkitYuva' }
    @{ Pattern = 'comet'; Replacement = 'comet' }

    # GitHub URLs
    @{ Pattern = 'github\.com/AnkitYuva/[^/\s"\'`]+'; Replacement = 'github.com/AnkitYuva/Comett' }
    @{ Pattern = 'github\.com/AnkitYuva/[^/\s"\'`]+'; Replacement = 'github.com/AnkitYuva/Comett' }
    @{ Pattern = 'github\.com/comet/[^/\s"\'`]+'; Replacement = 'github.com/AnkitYuva/Comett' }
    @{ Pattern = 'github\.com/AnkitYuva/Comet(?![/a-zA-Z])'; Replacement = 'github.com/AnkitYuva/Comett' }

    # Package names
    @{ Pattern = '@comet/'; Replacement = '@comet/' }
    @{ Pattern = '"comet"'; Replacement = '"comet"' }
    @{ Pattern = "'comet'"; Replacement = "'comet'" }

    # Specific paths
    @{ Pattern = 'comet-source'; Replacement = 'comet-source' }
    @{ Pattern = 'comet-plugin'; Replacement = 'comet-plugin' }

    # Descriptions
    @{ Pattern = 'Comet[^a-zA-Z]*the open-source studio for making games with AI'; Replacement = 'Comet — The open-source local-first AI Game Studio' }
)

$count = 0
$fileCount = 0

foreach ($file in $files) {
    try {
        $content = Get-Content -Path $file.FullName -Raw -ErrorAction Stop
        $original = $content

        foreach ($r in $replacements) {
            $content = $content -ireplace $r.Pattern, $r.Replacement
        }

        if ($content -ne $original) {
            Set-Content -Path $file.FullName -Value $content -Encoding UTF8 -NoNewline
            Write-Host "Updated: $($file.FullName.Substring($root.Length+1))"
            $fileCount++
            $count += ($original -split [Environment]::NewLine).Count
        }
    } catch {
        Write-Warning "Failed to process $($file.FullName): $_"
    }
}

Write-Host "`nDone! Updated $fileCount files."