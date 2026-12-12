"""Self-describing archive manifest + dependency-free local viewer.

After a download, an archive directory contains the Matterport showcase
runtime and assets exactly as the legacy downloader laid them out (so old
archives keep working).  This module adds two files on top, without moving
or renaming anything:

- ``archive-manifest.json`` -- model id/title/source, file inventory with
  sizes, and every scan location (sweep) we can find in the downloaded
  GraphQL JSON: sweep uuid, position/rotation coordinates, and the local
  panorama tile files for that sweep.
- ``archive-viewer.html`` -- a single static HTML file (no CDN, no build
  step) listing the scans and coordinates and linking into the archived
  showcase (``index.html``).  It works from ``file://`` for the listing;
  the full tour still wants the bundled local server, as before.
"""

from __future__ import annotations

import html
import json
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

MANIFEST_NAME = "archive-manifest.json"
VIEWER_NAME = "archive-viewer.html"
MANIFEST_VERSION = 1

_COORD_KEYS = ("position", "rotation", "coordinates", "pose")


def _walk(obj: Any) -> Iterable[dict[str, Any]]:
    if isinstance(obj, dict):
        yield obj
        for value in obj.values():
            yield from _walk(value)
    elif isinstance(obj, list):
        for item in obj:
            yield from _walk(item)


def _extract_locations(root: Path) -> list[dict[str, Any]]:
    """Find scan locations in downloaded GraphQL/JSON payloads.

    Matterport's GetShowcaseSweeps response nests locations with a ``pano``
    (sweepUuid, resolutions) and position/rotation.  We search generically
    so schema tweaks degrade to "fewer fields" instead of breaking.
    """
    locations: dict[str, dict[str, Any]] = {}
    for path in sorted(root.rglob("*.json")):
        if path.name in (MANIFEST_NAME, "run_args.json"):
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8", errors="ignore"))
        except (OSError, ValueError):
            continue
        for node in _walk(data):
            pano = node.get("pano") if isinstance(node.get("pano"), dict) else {}
            sweep_uuid = pano.get("sweepUuid") or node.get("sweepUuid") or node.get("sweep_uuid")
            if not sweep_uuid:
                continue
            entry = locations.setdefault(str(sweep_uuid), {"sweep_uuid": str(sweep_uuid)})
            for key in _COORD_KEYS:
                if key in node and key not in entry:
                    entry[key] = node[key]
                if key in pano and key not in entry:
                    entry[key] = pano[key]
            if pano.get("resolutions") and "resolutions" not in entry:
                entry["resolutions"] = pano["resolutions"]
            if node.get("id") and "location_id" not in entry:
                entry["location_id"] = node["id"]
            if node.get("name") and "name" not in entry:
                entry["name"] = node["name"]
    return sorted(locations.values(), key=lambda e: e["sweep_uuid"])


def _tile_files(root: Path, sweep_uuid: str) -> list[str]:
    """Local panorama tile files belonging to a sweep, highest res first."""
    matches = [p for p in root.rglob(f"*{sweep_uuid}*") if p.is_file()]
    # Tiles live under .../<uuid>/... or .../<uuid>_...; also check dirs.
    for directory in root.rglob(sweep_uuid):
        if directory.is_dir():
            matches.extend(p for p in directory.rglob("*") if p.is_file())
    rel = sorted({str(p.relative_to(root)) for p in matches})
    order = {"4k": 0, "2k": 1, "1k": 2, "512": 3}
    return sorted(rel, key=lambda r: (order.get(r.split("_")[0].split("/")[-1], 9), r))


def build_manifest(root: Path, model_id: str = "", title: str = "", source_url: str = "") -> dict[str, Any]:
    root = Path(root)
    files = [p for p in root.rglob("*") if p.is_file() and p.name not in (MANIFEST_NAME, VIEWER_NAME)]
    locations = _extract_locations(root)
    for entry in locations:
        entry["tile_files"] = _tile_files(root, entry["sweep_uuid"])
    run_args: dict[str, Any] = {}
    run_args_path = root / "run_args.json"
    if run_args_path.exists():
        try:
            run_args = json.loads(run_args_path.read_text(encoding="utf-8", errors="ignore"))
        except ValueError:
            run_args = {}
    return {
        "manifest_version": MANIFEST_VERSION,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "model_id": model_id or root.name,
        "title": title or run_args.get("TITLE", ""),
        "source_url": source_url or f"https://my.matterport.com/show/?m={model_id or root.name}",
        "archive_root": ".",
        "entrypoint": "index.html",
        "viewer": VIEWER_NAME,
        "serve_hint": "python3 matterport-dl.py <model_id> 127.0.0.1 8080  (from the folder containing downloads/)",
        "file_count": len(files),
        "total_bytes": sum(p.stat().st_size for p in files),
        "scan_location_count": len(locations),
        "scan_locations": locations,
        "run_args": run_args,
    }


def render_viewer(manifest: dict[str, Any]) -> str:
    rows = []
    for loc in manifest.get("scan_locations", []):
        coords = html.escape(json.dumps({k: loc[k] for k in _COORD_KEYS if k in loc}))
        tiles = loc.get("tile_files") or []
        tile_link = f'<a href="{html.escape(tiles[0])}">{len(tiles)} tile files</a>' if tiles else "—"
        rows.append(
            f"<tr><td>{html.escape(str(loc.get('name') or loc.get('location_id') or ''))}</td>"
            f"<td><code>{html.escape(loc['sweep_uuid'])}</code></td>"
            f"<td><code>{coords}</code></td><td>{tile_link}</td></tr>"
        )
    title = html.escape(manifest.get("title") or manifest.get("model_id") or "Matterport archive")
    return f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8">
<title>{title} — offline archive</title>
<style>body{{font-family:system-ui,sans-serif;margin:2rem;max-width:1100px}}
table{{border-collapse:collapse;width:100%}}td,th{{border:1px solid #ccc;padding:.4rem;text-align:left;vertical-align:top}}
code{{font-size:.85em;word-break:break-all}}</style></head><body>
<h1>{title}</h1>
<p>Model <code>{html.escape(str(manifest.get('model_id','')))}</code> ·
{manifest.get('scan_location_count',0)} scan locations ·
{manifest.get('file_count',0)} files ·
{manifest.get('total_bytes',0)} bytes ·
archived {html.escape(str(manifest.get('generated_at','')))}</p>
<p><a href="index.html">Open archived tour (index.html)</a> — for full tour
features serve this folder with the bundled server; see
<code>archive-manifest.json</code> for the serve command. This page itself
needs no network and no server.</p>
<table><thead><tr><th>Location</th><th>Sweep UUID</th><th>Coordinates / pose</th><th>Panorama tiles</th></tr></thead>
<tbody>{''.join(rows) or '<tr><td colspan="4">No scan locations found in downloaded JSON.</td></tr>'}</tbody></table>
</body></html>
"""


def write_manifest(root: Path, model_id: str = "", title: str = "", source_url: str = "") -> Path:
    root = Path(root)
    manifest = build_manifest(root, model_id=model_id, title=title, source_url=source_url)
    manifest_path = root / MANIFEST_NAME
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    (root / VIEWER_NAME).write_text(render_viewer(manifest), encoding="utf-8")
    return manifest_path
