#!/usr/bin/env python3
"""
Rebrand script: Replace all old branding with new Comet/AnkitYuva branding
"""
import os
import re
import sys
from pathlib import Path

root = Path(r"C:\Users\ankit\Downloads\Newww\Comet")

# Exclude directories
exclude_dirs = {
    'node_modules', '.git', 'dist', 'build', '.next', '.merge-team',
    '.data', '.runtime', 'agent-workspace', '__pycache__', '.pytest_cache'
}

# File extensions to process
include_exts = {'.ts', '.tsx', '.js', '.jsx', '.json', '.md', '.yml', '.yaml', '.html', '.py', '.css', '.scss', '.sass', '.less', '.sh', '.ps1', '.bat', '.cmd', '.nsi', '.txt', '.xml', '.svg'}

# Compile patterns with raw strings to avoid escape issues
replacements = [
    # Main branding (case sensitive for specific terms)
    (re.compile(r'\bCodeMonkey\b'), 'Comet'),
    (re.compile(r'\bWhiteTowerAI\b'), 'AnkitYuva'),
    (re.compile(r'\bwhitetowerai\b'), 'ankityuva'),
    (re.compile(r'\bmrtitanic777\b'), 'AnkitYuva'),
    (re.compile(r'\bohmygame\b'), 'comet'),
    (re.compile(r'\bOHMYGAME\b'), 'COMET'),
    (re.compile(r'\bOhMyGame\b'), 'Comet'),

    # Technical identifiers with prefixes/suffixes (these are key!)
    (re.compile(r'\bohmygame_'), 'comet_'),
    (re.compile(r'\bOHMYGAME_'), 'COMET_'),
    (re.compile(r'\bOhMyGame_'), 'Comet_'),
    (re.compile(r'\bohmygame-'), 'comet-'),
    (re.compile(r'\bOHMYGAME-'), 'COMET-'),
    (re.compile(r'\bOhMyGame-'), 'Comet-'),

    # Path-based identifiers (/_ohmygame/, __ohmygame_)
    (re.compile(r'/_ohmygame/'), '/_comet/'),
    (re.compile(r'/_OHMYGAME/'), '/_COMET/'),
    (re.compile(r'/_OhMyGame/'), '/_Comet/'),
    (re.compile(r'__ohmygame'), '__comet'),
    (re.compile(r'__OHMYGAME'), '__COMET'),
    (re.compile(r'__OhMyGame'), '__Comet'),

    # Database table names and schema
    (re.compile(r'ohmygame_saves'), 'comet_saves'),
    (re.compile(r'ohmygame_boards'), 'comet_boards'),
    (re.compile(r'ohmygame_scores'), 'comet_scores'),
    (re.compile(r'ohmygame_players'), 'comet_players'),
    (re.compile(r'ohmygame_schema'), 'comet_schema'),

    # GitHub URLs
    (re.compile(r'github\.com/AnkitYuva/[^/\s"\'`\)\]]+'), 'github.com/AnkitYuva/Comett'),
    (re.compile(r'github\.com/AnkitYuva/[^/\s"\'`\)\]]+'), 'github.com/AnkitYuva/Comett'),
    (re.compile(r'github\.com/comet/[^/\s"\'`\)\]]+'), 'github.com/AnkitYuva/Comett'),
    (re.compile(r'github\.com/AnkitYuva/Comet(?![/a-zA-Z0-9-])'), 'github.com/AnkitYuva/Comett'),

    # Package names
    (re.compile(r'@comet/'), '@comet/'),
    (re.compile(r'"comet"'), '"comet"'),
    (re.compile(r"'comet'"), "'comet'"),

    # Specific paths and identifiers
    (re.compile(r'comet-source'), 'comet-source'),
    (re.compile(r'comet-plugin'), 'comet-plugin'),
    (re.compile(r'\.comet-plugin'), '.comet-plugin'),

    # Specific descriptions
    (re.compile(r'Comet[^a-zA-Z]*the open-source studio for making games with AI'), 'Comet \u2014 The open-source local-first AI Game Studio'),

    # README badge URLs - Trendshift and Star History
    (re.compile(r'trendshift\.io/repositories/291307[^"\'`\s\)]*'), ''),
    (re.compile(r'star-history\.com/\?repos=ankityuva%2Fohmygame[^"\'`\s\)]*'), ''),
    (re.compile(r'star-history\.com/\?repos=ankityuva%2Fcomet[^"\'`\s\)]*'), ''),

    # ohmygamePlaytest etc.
    (re.compile(r'ohmygamePlaytest'), 'cometPlaytest'),
    (re.compile(r'OHMYGAMEPLAYTEST'), 'COMETPLAYTEST'),
    (re.compile(r'OhMyGamePlaytest'), 'CometPlaytest'),

    # Folder names in paths (be careful with these)
    (re.compile(r'/comet/'), '/comet/'),
    (re.compile(r'\\\\comet\\\\'), '\\\\comet\\\\'),
]

def should_process(filepath: Path) -> bool:
    # Check if any parent directory is excluded
    for part in filepath.parts:
        if part in exclude_dirs:
            return False
    # Check extension
    if filepath.suffix.lower() not in include_exts:
        return False
    # Skip binary/large files
    try:
        if filepath.stat().st_size > 1_000_000:  # 1MB
            return False
    except:
        return False
    return True

def process_file(filepath: Path) -> bool:
    try:
        content = filepath.read_text(encoding='utf-8')
        original = content

        for pattern, replacement in replacements:
            content = pattern.sub(replacement, content)

        if content != original:
            filepath.write_text(content, encoding='utf-8')
            return True
    except UnicodeDecodeError:
        pass  # Skip binary files
    except Exception as e:
        print(f"Error processing {filepath}: {e}", file=sys.stderr)
    return False

def main():
    files_processed = 0
    files_changed = 0

    for filepath in root.rglob('*'):
        if filepath.is_file() and should_process(filepath):
            files_processed += 1
            if process_file(filepath):
                files_changed += 1
                rel_path = filepath.relative_to(root)
                print(f"Updated: {rel_path}")

    print(f"\nProcessed: {files_processed} files")
    print(f"Changed: {files_changed} files")

if __name__ == '__main__':
    main()