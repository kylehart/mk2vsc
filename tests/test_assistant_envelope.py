"""The shape the assistant transforms take (units.split_phase_pair_refusal, mk2vsc-73).

Removal, reinstall, the upload-form conversion and the experimental graft were derived on split-phase pairs and run
on hardware only there (System D, 2026-09-04).  They used to check only the assistant flag, e4/e5.  Two-phase pairs
attached to mk2vsc-70 carry the same flags, with phase byte 04 (120 degrees) or 08 (240 degrees) on the second unit,
and passed; single-unit and three-phase files carry an assistant under other flags and were refused with "no
assistant on every inverter", which was the wrong reason.  The files here are a corpus ESS download with its second
block moved to another phase byte or flag, and a corpus bare pair."""
import os
import struct

import pytest

from mk2vsc.assistant import remove_assistant, reinstall_assistant, AssistantRefused
from mk2vsc.experimental.ess_graft import graft, GraftRefused
from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks, split_phase_pair_refusal, OFF_SLOT_A, OFF_ASSISTANT_FLAG, PREFIX_LEN
from mk2vsc.upload_form import to_upload_form, TransformRefused
from tests.conftest import FIXTURES

ESS = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_ess_deviceform_1.rvms")
BARE = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_bare_deviceform_1.rvms")
TS = 1_788_000_000


def _read(p):
    with open(p, "rb") as fh:
        return fh.read()


def _second_unit(data: bytes, phase=None, flag=None) -> bytes:
    """``data`` with the unit-index-1 block's phase byte and/or assistant flag replaced."""
    f = RvmsFile.parse(data)
    target = next(u for u in unit_blocks(f) if u.unit_index == 1)
    payloads = []
    for s in f.sections:
        p = bytearray(s.payload)
        if s is target.section:
            if phase is not None:
                p[OFF_SLOT_A - PREFIX_LEN] = phase
            if flag is not None:
                p[OFF_ASSISTANT_FLAG - PREFIX_LEN] = flag
        payloads.append(bytes(p))
    return f.rebuild(payloads).to_bytes()


def _one_block(data: bytes) -> bytes:
    f = RvmsFile.parse(data)
    keep = [s for s in f.sections if not s.is_unit] + [f.unit_sections[0]]
    return RvmsFile(magic_raw=f.magic_raw, sections=keep, length=0).rebuild().to_bytes()


OUTSIDE = {
    "two_phase_120": lambda: _second_unit(_read(ESS), phase=0x04),
    "two_phase_240": lambda: _second_unit(_read(ESS), phase=0x08),
    "split_phase_floating": lambda: _second_unit(_read(ESS), phase=0xC6),
    "single_unit": lambda: _one_block(_read(ESS)),
}


@pytest.fixture(params=sorted(OUTSIDE))
def outside(request):
    return OUTSIDE[request.param]()


def test_every_download_of_systems_a_to_d_is_a_split_phase_pair(home_files, manifest):
    """Device downloads only: some prepared files were built by hand with both blocks in one slot.  The two-phase
    pairs attached to mk2vsc-70 are two-unit downloads that are not split-phase pairs, so this is a fact about our
    systems, not about the format."""
    origin = {e["file"]: e["origin"] for e in manifest["entries"]}
    n = 0
    for name, data in home_files.items():
        if origin[name] == "download":
            assert split_phase_pair_refusal(unit_blocks(RvmsFile.parse(data))) is None, name
            n += 1
    assert n


def test_every_transform_refuses_another_shape_and_says_why(outside):
    expected = "derived and tested on split-phase pairs only"
    for call, error in ((lambda d: remove_assistant(d, timestamp=TS), AssistantRefused),
                        (lambda d: reinstall_assistant(d, timestamp=TS), AssistantRefused),
                        (lambda d: to_upload_form(d, timestamp=TS), TransformRefused)):
        with pytest.raises(error) as ei:
            call(outside)
        assert expected in str(ei.value)
        assert "no assistant" not in str(ei.value)


def test_the_message_names_the_flags_and_phase_bytes():
    with pytest.raises(AssistantRefused) as ei:
        remove_assistant(OUTSIDE["two_phase_120"](), timestamp=TS)
    units = unit_blocks(RvmsFile.parse(OUTSIDE["two_phase_120"]()))
    assert {u.assistant_flag for u in units} == {0xE4, 0xE5}, "the flags alone would have let this pair through"
    assert "2 inverter(s)" in str(ei.value) and "phase bytes 00 04" in str(ei.value)


def test_a_bare_split_phase_pair_is_still_refused_for_having_no_assistant():
    with pytest.raises(AssistantRefused, match="no assistant on every inverter"):
        remove_assistant(_read(BARE), timestamp=TS)
    with pytest.raises(AssistantRefused, match="must carry the assistant on every inverter"):
        reinstall_assistant(_read(BARE), timestamp=TS)


def test_the_graft_refuses_another_shape():
    with pytest.raises(GraftRefused, match="split-phase pairs only"):
        graft(_second_unit(_read(BARE), phase=0x04), _read(ESS))
    with pytest.raises(GraftRefused, match="template: the assistant transforms"):
        graft(_read(BARE), OUTSIDE["two_phase_240"]())


def test_the_split_phase_pair_itself_still_transforms():
    out = remove_assistant(_read(ESS), timestamp=TS)
    assert all(u.is_upload_form for u in unit_blocks(RvmsFile.parse(out)))
