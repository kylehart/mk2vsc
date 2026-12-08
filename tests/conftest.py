"""
Shared fixtures.  Every corpus test in this suite runs against the real device files in ``fixtures/``
(see fixtures/manifest.json and docs/FIXTURES.md).  Three files there are deliberately malformed and are
listed in KNOWN_BAD with the reason; tests assert that they *fail* the way the device rejected them.

``fixtures/synthetic/`` holds files built from corpus blocks (single-unit and three-phase shapes; see
tools/gen_synthetic_fixtures.py).  They are in the manifest and are exercised by tests/test_topologies.py,
but they are not part of ``good_files`` / ``good_path``: an Observed claim is checked on device files only.

Corpus tests have two scopes:

* ``good_files`` / ``good_path``: every well-formed device file.  A claim about the file format runs here and
  must hold on any file mk2vsc reads.
* ``home_files``: Systems A to D only (``fixtures/system_a`` to ``fixtures/system_d``).  A fact about those
  installations runs here: two-inverter pairs, firmware 2729560, 120 V, the values their installer chose,
  exact rule hit counts.  A file from another system cannot break such a test, and such a test cannot stand
  in for a format claim.

Private fixtures: ``MK2VSC_EXTRA_FIXTURES`` names one or more directories (``os.pathsep``-separated) of
``.rvms``/``.rvsc`` files that may not enter the repository.  Each file the reader accepts joins ``good_files``
and ``good_path`` under the key ``extra/<directory name>/<path>``, with a manifest entry derived from the
file itself (``derived_entry``).  A file the reader refuses stays out of the corpus and fails
tests/test_private_fixtures.py with the reader's reason.  A format claim that fails in such a run is a finding,
as with any fixture (CONTRIBUTING.md).  Nothing is written; the test ids carry the file names, so publish the
counts, not the log.
"""
import functools
import glob
import hashlib
import json
import os

import pytest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
FIXTURES = os.path.join(ROOT, "fixtures")

# file -> why it is malformed (these are kept on purpose as negative controls)
KNOWN_BAD = {
    "system_a/system_a_2026-06-18_experiment_bare_deviceform_1.rvms":
        "deliberately stale checksums (June 2026 probe of whether the device validates the trailer)",
    "system_a/system_a_2026-07-21_prepared_ess_uploadform_1.rvms":
        "v1 graft: upload-form block transplanted into a device-form file; pointer chain broken (never uploaded)",
    "system_c/system_c_2026-07-20_prepared_ess_deviceform_1.rvms":
        "v4 of the 2026-07-20 ESS-load-both attempt: last pointer points inside the file (rejected mk2vsc-49)",
}


# file -> the RvmsParseError subclass the reader must refuse it with: well-formed files of a shape mk2vsc does not
# read, kept so that the refusal stays by name (tests/test_sections.py)
REFUSED = {
    "system_j/system_j_2026-02-06_download_ess_deviceform_1.rvms": "ConcatenatedConfigurations",
}


SYNTHETIC_DIR = "synthetic"
HOME_DIRS = ("system_a", "system_b", "system_c", "system_d")
EXTRA_ENV = "MK2VSC_EXTRA_FIXTURES"
EXTRA_PREFIX = "extra"


def all_fixture_paths():
    """Every file under fixtures/ (the repository's own; private fixtures are not included)."""
    return sorted(glob.glob(os.path.join(FIXTURES, "*", "*.rvms")) + glob.glob(os.path.join(FIXTURES, "*", "*.rvsc")))


def saved_file_paths():
    """The VEConfigure settings files (.vsc) and System Configurator files (.vms) under fixtures/: read by mk2vsc.vsc,
    refused by the .rvms readers, so they are not in the corpus of the format claims (tests/test_vsc.py)."""
    return sorted(glob.glob(os.path.join(FIXTURES, "*", "*.vsc")) + glob.glob(os.path.join(FIXTURES, "*", "*.vms")))


def is_synthetic(p):
    return rel(p).startswith(SYNTHETIC_DIR + "/")


def extra_roots():
    raw = os.environ.get(EXTRA_ENV, "")
    return [os.path.abspath(os.path.expanduser(r.strip())) for r in raw.split(os.pathsep) if r.strip()]


@functools.lru_cache(maxsize=None)
def _extra_scan(roots):
    from mk2vsc.schema import schema_of
    from mk2vsc.sections import RvmsFile, RvmsParseError
    from mk2vsc.units import unit_blocks

    readable, refused = {}, {}
    for root in roots:
        name = os.path.basename(root.rstrip(os.sep)) or "root"
        found = (glob.glob(os.path.join(root, "**", "*.rvms"), recursive=True)
                 + glob.glob(os.path.join(root, "**", "*.rvsc"), recursive=True))
        for p in sorted(found):
            key = f"{EXTRA_PREFIX}/{name}/" + os.path.relpath(p, root).replace(os.sep, "/")
            if key in readable or key in refused:
                raise pytest.UsageError(f"{EXTRA_ENV}: two files map to {key}; give the directories distinct names")
            try:
                f = RvmsFile.load(p)
                unit_blocks(f)
                schema_of(f)
            except RvmsParseError as e:
                refused[key] = (p, f"refused: {type(e).__name__}: {e}")
                continue
            except Exception as e:  # noqa: BLE001 -- a crash is itself the finding: the reader should refuse by name
                refused[key] = (p, f"reader crashed instead of refusing by name: {type(e).__name__}: {e}")
                continue
            readable[key] = p
    return readable, refused


def extra_scan():
    """``({key: path}, {key: (path, reason)})`` for the private fixtures: read, and refused by the reader."""
    return _extra_scan(tuple(extra_roots()))


def _extra_key_of():
    readable, refused = extra_scan()
    out = {os.path.abspath(p): k for k, p in readable.items()}
    out.update({os.path.abspath(p): k for k, (p, _) in refused.items()})
    return out


def corpus_paths():
    """Well-formed device files: every repository fixture except KNOWN_BAD, REFUSED and the synthetic ones, then
    the private fixtures the reader accepts."""
    own = [p for p in all_fixture_paths() if rel(p) not in KNOWN_BAD and rel(p) not in REFUSED and not is_synthetic(p)]
    return own + list(extra_scan()[0].values())


def home_paths():
    """The corpus files of Systems A to D."""
    return [p for p in corpus_paths() if rel(p).split("/")[0] in HOME_DIRS]


def rel(p):
    """Fixture key with forward slashes on every OS (the Windows CI run used backslashes and missed KNOWN_BAD)."""
    key = _extra_key_of().get(os.path.abspath(p))
    if key:
        return key
    return os.path.relpath(p, FIXTURES).replace(os.sep, "/")


def derived_entry(key, path):
    """A manifest entry for a private fixture, read from the file: ``origin`` gui-export for upload form and
    download for device form, ``state`` from the assistant areas, ``system`` "extra"."""
    from mk2vsc.assistants import parse_assistant_area
    from mk2vsc.sections import RvmsFile
    from mk2vsc.units import unit_blocks

    with open(path, "rb") as fh:
        data = fh.read()
    blocks = unit_blocks(RvmsFile.parse(data))
    kinds = [parse_assistant_area(u)["kind"] for u in blocks]
    if "stub" in kinds:
        state = "stub"
    elif all(k == "records" for k in kinds):
        state = "ess"
    elif "records" in kinds:
        state = "half-ess"
    else:
        state = "bare"
    form = "uploadform" if any(u.is_upload_form for u in blocks) else "deviceform"
    stamps = [u.save_datetime for u in blocks if u.save_datetime]
    return {
        "file": key, "sha256": hashlib.sha256(data).hexdigest(), "size": len(data), "system": "extra",
        "date": max(stamps).date().isoformat() if stamps else "",
        "origin": "gui-export" if form == "uploadform" else "download", "state": state, "form": form,
        "blocks": [{"serial": u.serial, "length": u.length, "flag": f"{u.assistant_flag:02x}"} for u in blocks],
        "notes": "private fixture; entry derived from the file (tests/conftest.py)",
    }


def pytest_configure(config):
    for root in extra_roots():
        if not os.path.isdir(root):
            raise pytest.UsageError(f"{EXTRA_ENV}: {root} is not a directory")


def pytest_report_header(config):
    roots = extra_roots()
    if roots:
        readable, refused = extra_scan()
        return (f"private fixtures ({EXTRA_ENV}): {len(readable)} read, {len(refused)} refused by the reader, "
                f"from {len(roots)} director{'y' if len(roots) == 1 else 'ies'}")
    return None


@pytest.fixture(scope="session")
def repo_manifest():
    """fixtures/manifest.json as committed."""
    with open(os.path.join(FIXTURES, "manifest.json")) as fh:
        return json.load(fh)


@pytest.fixture(scope="session")
def manifest(repo_manifest):
    """The committed manifest plus a derived entry for each private fixture."""
    readable = extra_scan()[0]
    if not readable:
        return repo_manifest
    merged = dict(repo_manifest)
    merged["entries"] = list(repo_manifest["entries"]) + [derived_entry(k, p) for k, p in readable.items()]
    return merged


@pytest.fixture(scope="session")
def good_paths():
    return corpus_paths()


@pytest.fixture(scope="session")
def synthetic_paths():
    return [p for p in all_fixture_paths() if is_synthetic(p)]


@pytest.fixture(scope="session")
def good_files(good_paths):
    return {rel(p): open(p, "rb").read() for p in good_paths}


@pytest.fixture(scope="session")
def home_files():
    return {rel(p): open(p, "rb").read() for p in home_paths()}


def pytest_generate_tests(metafunc):
    if "good_path" in metafunc.fixturenames:
        paths = corpus_paths()
        metafunc.parametrize("good_path", paths, ids=[rel(p) for p in paths])
    if "synthetic_path" in metafunc.fixturenames:
        paths = [p for p in all_fixture_paths() if is_synthetic(p)]
        metafunc.parametrize("synthetic_path", paths, ids=[rel(p) for p in paths])
    if "refused_path" in metafunc.fixturenames:
        paths = [p for p in all_fixture_paths() if rel(p) in REFUSED]
        metafunc.parametrize("refused_path", paths, ids=[rel(p) for p in paths])
    if "bad_path" in metafunc.fixturenames:
        paths = [p for p in all_fixture_paths() if rel(p) in KNOWN_BAD]
        metafunc.parametrize("bad_path", paths, ids=[rel(p) for p in paths])
    if "refused_extra" in metafunc.fixturenames:
        refused = extra_scan()[1]
        metafunc.parametrize("refused_extra", [(k,) + refused[k] for k in sorted(refused)], ids=sorted(refused))
