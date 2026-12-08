import hashlib
import os

from tests.conftest import FIXTURES, all_fixture_paths, saved_file_paths, rel


def test_manifest_matches_files(repo_manifest):
    listed = {e["file"]: e for e in repo_manifest["entries"]}
    on_disk = {rel(p): p for p in all_fixture_paths() + saved_file_paths()}
    assert set(listed) == set(on_disk), (set(listed) ^ set(on_disk))
    assert repo_manifest["count"] == len(listed)
    for name, e in listed.items():
        data = open(on_disk[name], "rb").read()
        assert hashlib.sha256(data).hexdigest() == e["sha256"], name
        assert len(data) == e["size"], name
        if name.endswith((".vsc", ".vms")):
            assert e["form"] == name[-3:], name
            assert e["origin"] in ("veconfigure-save", "system-configurator", "experiment"), name
            assert e["contributed"].startswith("mk2vsc-70 samples/"), name
            continue
        assert e["state"] in ("bare", "ess", "half-ess", "stub")
        assert e["form"] in ("deviceform", "uploadform")
        assert e["origin"] in ("download", "prepared", "gui-export", "experiment", "synthetic")
        assert (e["origin"] == "synthetic") == name.startswith("synthetic/"), name
        if e["origin"] == "synthetic":
            assert e["source"] in listed and e["notes"].startswith("synthetic from "), name


def test_no_duplicate_content(repo_manifest):
    shas = [e["sha256"] for e in repo_manifest["entries"]]
    assert len(shas) == len(set(shas))
