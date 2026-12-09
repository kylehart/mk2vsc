"""The shorter block header (units.SHORT_HEADER_SHIFT, docs/FORMAT.md 3.1).

A format 1.30 download attached to mk2vsc-70 has every block header two bytes shorter than the corpus header: the
u16 the corpus holds at +0x2c is absent, so the phase byte, flag, unit index, serial, form marker, timestamp and
settings array all sit two bytes earlier (settings at +0x57).  mk2vsc refused it as UnsupportedLayout.  It now
reads such a block in device form, found by where the serial sits; refuses the upload form with that header, which
has not been seen; and keeps the assistant transforms to the corpus header.

The blocks here are corpus blocks with those two bytes removed, so every value read from them can be compared with
the value read from the corpus block it came from."""
import os
import struct

import pytest

import mk2vsc
from mk2vsc.assistant import remove_assistant, AssistantRefused
from mk2vsc.decode import decode_bytes
from mk2vsc.sections import RvmsFile, UnsupportedLayout
from mk2vsc.units import unit_blocks, PREFIX_LEN, SHORT_HEADER_SHIFT
from mk2vsc.writer import set_settings, untested_on_hardware
from tests.conftest import FIXTURES

BARE = os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms")
ESS = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_ess_deviceform_1.rvms")
UPLOAD = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_prepared_bare_uploadform_1.rvms")
CUT = 0x2C          # the corpus header's u16 at +0x2c..+0x2d is the one the shorter header lacks
EXT_LEN = 0x26      # ... and its header length there reads 4 instead of 6, as on System I


def _read(p):
    with open(p, "rb") as fh:
        return fh.read()


def shorten(data: bytes) -> bytes:
    f = RvmsFile.parse(data)
    payloads = []
    for s in f.sections:
        p = bytearray(s.payload)
        if s.is_unit:
            del p[CUT - PREFIX_LEN: CUT - PREFIX_LEN + 2]
            struct.pack_into("<H", p, EXT_LEN - PREFIX_LEN, 4)
        payloads.append(bytes(p))
    return f.rebuild(payloads).to_bytes()


@pytest.fixture(scope="module")
def pair():
    data = _read(BARE)
    return data, shorten(data)


def test_the_shorter_header_is_detected(pair):
    _, short = pair
    for u in unit_blocks(RvmsFile.parse(short)):
        assert u.header_shift == SHORT_HEADER_SHIFT and u.settings_offset == 0x57
        assert u.summary()["header_shift"] == -2


def test_every_named_field_reads_as_in_the_corpus_block(pair):
    data, short = pair
    a = {u.serial: u for u in unit_blocks(RvmsFile.parse(data))}
    b = {u.serial: u for u in unit_blocks(RvmsFile.parse(short))}
    assert set(a) == set(b)
    for s in a:
        x, y = a[s], b[s]
        assert (y.phase_byte, y.assistant_flag, y.unit_index) == (x.phase_byte, x.assistant_flag, x.unit_index)
        assert (y.save_timestamp, y.is_upload_form) == (x.save_timestamp, False)
        assert y.settings() == x.settings() and y.assistant_area == x.assistant_area


def test_readers_and_the_writer_take_it(pair):
    data, short = pair
    assert mk2vsc.loads(short).value("absorption") == mk2vsc.loads(data).value("absorption")
    assert [e["value"] for e in decode_bytes(short)["units"][0]["settings"]] == \
           [e["value"] for e in decode_bytes(data)["units"][0]["settings"]]
    out, edits = set_settings(short, [(None, "charge_current", 30)])
    assert set(mk2vsc.loads(out).value("charge_current").values()) == {30}
    assert {e.offset_in_block for e in edits} == {0x57 + 2 * 4}
    assert untested_on_hardware(data) == []
    assert untested_on_hardware(short) == ["the block header two bytes shorter than on the tested systems"]


def test_the_upload_form_with_the_shorter_header_is_refused():
    with pytest.raises(UnsupportedLayout, match="upload-form block with the shorter header has not been seen"):
        unit_blocks(RvmsFile.parse(shorten(_read(UPLOAD))))


def test_the_assistant_transforms_keep_to_the_corpus_header():
    with pytest.raises(AssistantRefused, match="two bytes shorter"):
        remove_assistant(shorten(_read(ESS)), timestamp=1_788_000_000)


def test_system_i_settings_array_is_where_its_schema_fits(good_files):
    """docs/FORMAT.md 3.1: on both System I blocks the array at +0x57 scores 136 of 136, and no other offset from
    +0x53 to +0x63 scores above 110."""
    from mk2vsc import align
    from mk2vsc.schema import schema_of
    f = RvmsFile.parse(good_files["system_i/system_i_2026-11-15_download_bare_deviceform_1.rvms"])
    schema, units = schema_of(f), unit_blocks(f)
    assert len(units) == 2
    for u in units:
        scores = {o: align.score(u.raw, o, schema) for o in range(0x53, 0x64)}
        assert scores[0x57] == (136, 136), u.serial
        assert max(hit for o, (hit, _) in scores.items() if o != 0x57) == 110, u.serial
