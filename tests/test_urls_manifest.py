import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from matterport_dl.manifest import build_manifest, write_manifest
from matterport_dl.urls import parse_model_id, parse_model_ref


def test_parse_variants():
    cases = {
        "roWLLMMmPL8": "roWLLMMmPL8",
        "https://my.matterport.com/show/?m=roWLLMMmPL8": "roWLLMMmPL8",
        "https://my.matterport.com/show/?m=roWLLMMmPL8&brand=0&play=1": "roWLLMMmPL8",
        "my.matterport.com/show/?m=EGxFGTFyC9N": "EGxFGTFyC9N",
        "https://matterport.com/discover/space/roWLLMMmPL8": "roWLLMMmPL8",
        "https://my.matterportvr.cn/show/?m=EGxFGTFyC9N": "EGxFGTFyC9N",
        '<iframe src="https://my.matterport.com/show/?m=EGxFGTFyC9N"></iframe>': "EGxFGTFyC9N",
    }
    for raw, expected in cases.items():
        assert parse_model_id(raw) == expected, raw


def test_parse_defurnished_and_invalid():
    assert parse_model_ref("A" * 25).is_defurnished
    for bad in ("", "https://example.com/", "!!", "abc"):
        try:
            parse_model_id(bad)
        except ValueError:
            pass
        else:
            raise AssertionError(f"expected ValueError for {bad!r}")


def test_manifest_extracts_coordinates(tmp_path=None):
    import tempfile

    root = Path(tempfile.mkdtemp()) / "EGxFGTFyC9N"
    (root / "api").mkdir(parents=True)
    (root / "index.html").write_text("<html></html>")
    (root / "run_args.json").write_text(json.dumps({"TITLE": "Laundry"}))
    sweep = "11111111-2222-3333-4444-555555555555"
    graph = {"data": {"model": {"locations": [
        {"id": "loc1", "position": {"x": 1.0, "y": 2.0, "z": 3.0},
         "rotation": {"x": 0, "y": 90, "z": 0},
         "pano": {"sweepUuid": sweep, "resolutions": ["512", "2k", "4k"]}},
    ]}}}
    (root / "api" / "graph.json").write_text(json.dumps(graph))
    tile_dir = root / "models" / "m" / "assets" / sweep
    tile_dir.mkdir(parents=True)
    (tile_dir / "4k_face0_0_0.jpg").write_bytes(b"\xff\xd8fake")

    manifest = build_manifest(root, model_id="EGxFGTFyC9N")
    assert manifest["title"] == "Laundry"
    assert manifest["scan_location_count"] == 1
    loc = manifest["scan_locations"][0]
    assert loc["position"] == {"x": 1.0, "y": 2.0, "z": 3.0}
    assert loc["tile_files"] and loc["tile_files"][0].endswith("4k_face0_0_0.jpg")

    path = write_manifest(root, model_id="EGxFGTFyC9N")
    assert json.loads(path.read_text())["model_id"] == "EGxFGTFyC9N"
    viewer = (root / "archive-viewer.html").read_text()
    assert sweep in viewer and "http" not in viewer.split("href=")[1].split('"')[0]
