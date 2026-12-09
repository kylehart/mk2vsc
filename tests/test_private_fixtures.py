"""The private-fixture setting, MK2VSC_EXTRA_FIXTURES (tests/conftest.py).

Files that may not enter the repository (other people's systems, donations without publication consent) run
through every corpus test when the variable names their directory.  These tests pin how that works."""
import os
import shutil

import pytest

from mk2vsc.sections import RvmsFile, SECTION_DATA
from tests import conftest
from tests.conftest import EXTRA_ENV, FIXTURES

ESS_PAIR = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_ess_deviceform_1.rvms")


def test_private_fixture_is_read(refused_extra):
    """Collected only when MK2VSC_EXTRA_FIXTURES is set and the reader refuses one of its files.  A refusal is
    the reader's safe answer to a layout it does not know, and it is still a finding: the file is one mk2vsc
    cannot read yet."""
    key, _path, reason = refused_extra
    pytest.fail(f"{key}: {reason}")


def _short_copy(data: bytes) -> bytes:
    """``data`` with its last inverter block cut to 200 bytes: sections and checksums intact, too short to hold
    the settings array."""
    f = RvmsFile.parse(data)
    payloads = [s.payload for s in f.sections]
    idx = max(i for i, s in enumerate(f.sections) if s.name == SECTION_DATA)
    payloads[idx] = payloads[idx][:200]
    return f.rebuild(payloads).to_bytes()


def test_a_directory_joins_the_corpus_with_derived_entries(tmp_path, monkeypatch):
    donated = tmp_path / "donated"
    (donated / "sub").mkdir(parents=True)
    shutil.copy(ESS_PAIR, donated / "sub" / "pair.rvms")
    (donated / "short.rvms").write_bytes(_short_copy(open(ESS_PAIR, "rb").read()))
    monkeypatch.setenv(EXTRA_ENV, str(donated))

    readable, refused = conftest.extra_scan()
    assert list(readable) == ["extra/donated/sub/pair.rvms"]
    assert list(refused) == ["extra/donated/short.rvms"]
    assert "SectionTooShort" in refused["extra/donated/short.rvms"][1]

    p = readable["extra/donated/sub/pair.rvms"]
    assert conftest.rel(p) == "extra/donated/sub/pair.rvms"
    assert p in conftest.corpus_paths(), "a readable private file is part of the corpus"
    assert p not in conftest.home_paths(), "and never part of Systems A to D"
    e = conftest.derived_entry("extra/donated/sub/pair.rvms", p)
    assert (e["origin"], e["state"], e["form"], e["system"]) == ("download", "ess", "deviceform", "extra")
    assert [b["flag"] for b in e["blocks"]] and len(e["blocks"]) == 2


def test_without_the_variable_the_corpus_is_the_repository(monkeypatch):
    monkeypatch.delenv(EXTRA_ENV, raising=False)
    assert conftest.extra_scan() == ({}, {})
    keys = [conftest.rel(p) for p in conftest.corpus_paths()]
    assert keys and not any(k.startswith("extra/") for k in keys)
    home = [conftest.rel(p) for p in conftest.home_paths()]
    assert home and set(home) < set(keys)
    assert all(k.split("/")[0] in conftest.HOME_DIRS for k in home)
    assert all(k in home for k in keys if k.split("/")[0] in conftest.HOME_DIRS)
