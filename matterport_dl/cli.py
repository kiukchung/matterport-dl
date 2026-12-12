"""Clean CLI on top of the proven legacy download/serve engine.

    matterport-dl <url-or-model-id> [--out DIR] [--alias NAME] [legacy flags]
    matterport-dl archive <url-or-model-id> [--out DIR] ...
    matterport-dl serve <model-id-or-alias> [--out DIR] [--host H] [--port P]
    matterport-dl manifest <archive-dir>     # (re)build manifest + viewer
    matterport-dl info <url-or-model-id>     # parse only, no network

The heavy lifting (access-key handling, GraphQL capture, tile/asset
download, local showcase server) stays in ``matterport-dl.py``; this
module only normalizes arguments and delegates, so archive layout and
serving behaviour are unchanged.  Unknown ``--flags`` are passed through
to the legacy engine verbatim (e.g. ``--proxy``, ``--no-advanced-download``).
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from pathlib import Path

from .manifest import write_manifest
from .urls import parse_model_ref

REPO_ROOT = Path(__file__).resolve().parent.parent
LEGACY_SCRIPT = REPO_ROOT / "matterport-dl.py"


def _run_legacy(args: list[str]) -> int:
    return subprocess.call([sys.executable, str(LEGACY_SCRIPT), *args])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="matterport-dl",
        description="Archive a Matterport tour for offline local viewing forever.",
    )
    sub = parser.add_subparsers(dest="command")

    archive = sub.add_parser("archive", help="Download/archive a tour (default command)")
    archive.add_argument("model", help="Matterport URL or bare model id")
    archive.add_argument("--out", default="./downloads", help="Folder to store archives in (default ./downloads)")
    archive.add_argument("--alias", default="", help="Alias symlink name for the archive")

    serve = sub.add_parser("serve", help="Serve an already-archived tour locally")
    serve.add_argument("model", help="Model id or alias of an existing archive")
    serve.add_argument("--out", default="./downloads", help="Folder archives live in (default ./downloads)")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", default="8080")

    manifest = sub.add_parser("manifest", help="(Re)build archive-manifest.json + archive-viewer.html")
    manifest.add_argument("archive_dir", help="Path to an existing archive folder")
    manifest.add_argument("--model-id", default="")
    manifest.add_argument("--title", default="")

    info = sub.add_parser("info", help="Parse a URL/id and print the model id (no network)")
    info.add_argument("model")
    return parser


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    # Bare form: `matterport-dl <url-or-id> [--out DIR] ...` == archive.
    if argv and argv[0] not in ("archive", "serve", "manifest", "info", "-h", "--help"):
        argv = ["archive", *argv]

    parser = build_parser()
    args, passthrough = parser.parse_known_args(argv)

    if args.command in (None,):
        parser.print_help()
        return 2

    if args.command == "info":
        ref = parse_model_ref(args.model)
        print(f"model_id: {ref.model_id}")
        print(f"canonical_url: {ref.canonical_url}")
        print(f"defurnished: {ref.is_defurnished}")
        return 0

    if args.command == "manifest":
        path = write_manifest(Path(args.archive_dir), model_id=args.model_id, title=args.title)
        print(f"Wrote {path} and archive-viewer.html")
        return 0

    if args.command == "serve":
        legacy = [args.model, args.host, str(args.port), "--base-folder", args.out, *passthrough]
        return _run_legacy(legacy)

    # archive
    ref = parse_model_ref(args.model)
    legacy = [ref.model_id, "--base-folder", args.out, *passthrough]
    if args.alias:
        legacy += ["--alias", args.alias]
    rc = _run_legacy(legacy)
    if rc == 0:
        archive_dir = Path(args.out) / ref.model_id
        if archive_dir.is_dir():
            path = write_manifest(archive_dir, model_id=ref.model_id, source_url=ref.canonical_url)
            print(f"Archive manifest: {path}")
            print(f"Offline viewer:   {archive_dir / 'archive-viewer.html'}")
            print(f"Serve it with:    matterport-dl serve {ref.model_id} --out {args.out}")
    return rc


if __name__ == "__main__":
    raise SystemExit(main())
