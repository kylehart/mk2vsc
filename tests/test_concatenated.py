"""Files holding several configurations one after the other (docs/ERRORS.md ConcatenatedConfigurations).

A VRM download made during a firmware update, attached to mk2vsc-70, is two complete configurations in one file,
each starting with its own magic header, with section pointers counted from the start of its part.  Before this
check the section walk met the second header, failed with "implausible section name", and named nothing.  The
files here are corpus downloads joined end to end; the joined files' parts are well-formed by construction, so
they test the refusal, not the contributor's description of the pointers."""
import os

import pytest

import mk2vsc
from mk2vsc.cli import main
from mk2vsc.decode import decode_bytes
from mk2vsc.sections import RvmsFile, RvmsParseError, ConcatenatedConfigurations
from tests.conftest import FIXTURES

A = os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms")
B = os.path.join(FIXTURES, "system_a", "system_a_2026-07-20_download_bare_deviceform_1.rvms")


def _read(p):
    with open(p, "rb") as fh:
        return fh.read()


@pytest.fixture(scope="module")
def joined():
    a, b = _read(A), _read(B)
    return a + b, (0, len(a))


def test_a_second_header_is_refused_by_name(joined):
    data, starts = joined
    with pytest.raises(ConcatenatedConfigurations) as ei:
        RvmsFile.parse(data)
    assert ei.value.starts == starts
    assert isinstance(ei.value, RvmsParseError)
    assert f"at 0x0, {starts[1]:#x}" in str(ei.value)


def test_every_header_is_listed():
    a, b = _read(A), _read(B)
    with pytest.raises(ConcatenatedConfigurations) as ei:
        RvmsFile.parse(a + b + a)
    assert ei.value.starts == (0, len(a), len(a) + len(b))


def test_the_api_and_decoder_refuse(joined):
    data, _ = joined
    with pytest.raises(ConcatenatedConfigurations):
        mk2vsc.loads(data)
    with pytest.raises(ConcatenatedConfigurations):
        decode_bytes(data)


@pytest.mark.parametrize("verb", ["validate", "show", "census", "diagnose"])
def test_cli_refuses_with_the_reason(joined, verb, tmp_path, capsys):
    data, _ = joined
    p = tmp_path / "joined.rvms"
    p.write_bytes(data)
    assert main([verb, str(p)]) != 0
    cap = capsys.readouterr()
    assert "configurations one after the other" in cap.out + cap.err
