"""Filesystem evidence that never asks macOS for the folder-consent laundry list.

Two observations are offered, and both are deliberate:

* ``chrome_downloads`` reads Chrome's own download history from the SQLite database in
  ``~/Library/Application Support``. That location is not a consent-protected folder, so
  observing a saved file costs no permission prompt, works while Chrome is running, and
  reports the real final path (including Chrome's `` (1)`` suffixing).
* ``recent`` lists one directory the caller names, without recursion. It refuses the
  folders macOS guards with a per-folder prompt (Desktop, Documents, Downloads, Music,
  Movies, Pictures, Photos, iCloud Drive, mounted volumes) unless the caller passes
  ``allow_protected=True`` after deciding that a prompt is acceptable. Nothing here ever
  walks the home directory, so no process of ours can trigger "wants access to your
  Music, Photos, ..." as a side effect of looking around.
"""
import json
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

CHROME_ROOT = Path.home() / "Library/Application Support/Google/Chrome"
# Chrome counts microseconds since 1601-01-01 UTC; unix time starts 11644473600s later.
CHROME_EPOCH_OFFSET = 11644473600
CONSENT_FOLDERS = ("Desktop", "Documents", "Downloads", "Music", "Movies", "Pictures",
                   "Public", "Photos", "Library/Mobile Documents")
STATES = {0: "in-progress", 1: "complete", 2: "cancelled", 3: "interrupted", 4: "interrupted"}


def protected(path):
    """True when reading this path would prompt."""
    try:
        resolved = Path(path).expanduser().resolve()
    except OSError:
        return True
    home = Path.home().resolve()
    for name in CONSENT_FOLDERS:
        if resolved == home / name or (home / name) in resolved.parents:
            return True
    return resolved == home


def profile_dirs(root=None):
    """Local Chrome profile directories keyed by their Profiles-menu label."""
    root = Path(root or CHROME_ROOT)
    try:
        state = json.loads((root / "Local State").read_text())
    except (OSError, ValueError):
        return {}
    cache = state.get("profile", {}).get("info_cache", {})
    return {info.get("name"): directory for directory, info in cache.items()
            if info.get("name") and (root / directory / "History").exists()}


def chrome_downloads(profile=None, since=None, limit=20, root=None):
    """Downloads Chrome recorded and still remembers, newest first.

    ``profile`` is a Profiles-menu label; without one, every local profile is read.
    """
    root = Path(root or CHROME_ROOT)
    wanted = profile.strip() if isinstance(profile, str) and profile.strip() else None
    directories = profile_dirs(root) if wanted else None
    rows = []
    if wanted:
        match = [d for label, d in (directories or {}).items() if label == wanted]
        if not match:
            return []
        targets = match
    else:
        targets = sorted(d for d in profile_dirs(root).values())
    cutoff = (float(since) + CHROME_EPOCH_OFFSET) * 1_000_000 if since else 0
    for directory in targets:
        db = root / directory / "History"
        if not db.exists():
            continue
        try:
            connection = sqlite3.connect(db.resolve().as_uri() + "?mode=ro&immutable=1", uri=True, timeout=2)
            try:
                rows.extend(connection.execute(
                    "select id, target_path, current_path, state, start_time, total_bytes "
                    "from downloads where start_time > ? order by start_time desc limit ?",
                    (cutoff, int(limit))).fetchall())
            finally:
                connection.close()
        except sqlite3.Error:
            continue
    rows.sort(key=lambda row: row[4], reverse=True)
    out = []
    for identifier, target, current, state, started, size in rows[:int(limit)]:
        path = target or current or ""
        out.append({"id": identifier, "name": os.path.basename(path) or "",
                    "path": path, "state": STATES.get(state, "unknown"),
                    "at": datetime.fromtimestamp(started / 1_000_000 - CHROME_EPOCH_OFFSET,
                                                 timezone.utc).isoformat(timespec="seconds"),
                    "bytes": size or 0})
    return out


def recent(directory, since=None, limit=50, allow_protected=False, files_only=True):
    """One directory, one level, newest first."""
    if not allow_protected and protected(directory):
        raise ValueError("%s is consent-protected on macOS; listing it would prompt. "
                         "Use chrome_downloads() for saved files, or pass allow_protected=True "
                         "when a prompt is acceptable." % directory)
    root = Path(directory).expanduser()
    cutoff = float(since or 0)
    found = []
    with os.scandir(root) as entries:
        for entry in entries:
            if entry.name.startswith("."):
                continue
            try:
                if files_only and not entry.is_file(follow_symlinks=False):
                    continue
                info = entry.stat(follow_symlinks=False)
            except OSError:
                continue
            if info.st_mtime < cutoff:
                continue
            found.append({"name": entry.name, "path": entry.path, "bytes": info.st_size,
                          "at": datetime.fromtimestamp(info.st_mtime, timezone.utc).isoformat(timespec="seconds")})
    found.sort(key=lambda row: row["at"], reverse=True)
    return found[:int(limit)]
