"""The header layout check (units.UnitBlock._check_layout, docs/ERRORS.md UnsupportedLayout).

Reported in mk2vsc-70: a block whose header is two bytes shorter, with header word 2, slid its save timestamp into
the window the reader used to detect the upload-form blob.  The reader then took the block for upload form, read
the settings at +0x63 instead of +0x57, twelve bytes too far on, and every reader returned wrong values while all
checksums held.  These tests build such blocks from a corpus block and require a refusal by name from every entry
point."""
import os
import struct

import pytest

import mk2vsc
from mk2vsc.cli import main
from mk2vsc.decode import decode_bytes
from mk2vsc.sections import RvmsFile, SECTION_DATA, UnsupportedLayout
from mk2vsc.units import unit_blocks, OFF_HEADER_CONST, OFF_SERIAL_LEN, OFF_BLOB, PREFIX_LEN, SETTINGS_LEN_WORD
from tests.conftest import FIXTURES

# An ESS pair: its assistant area is long enough that a shifted read stays inside the section, which is what let
# the reported block through the size guard.
SOURCE = os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_ess_deviceform_1.rvms")


def _with_first_block(transform) -> bytes:
    f = RvmsFile.parse(open(SOURCE, "rb").read())
    first = next(s for s in f.sections if s.name == SECTION_DATA)
    payloads = [transform(bytearray(s.payload)) if s is first else s.payload for s in f.sections]
    return f.rebuild(payloads).to_bytes()


def _at(raw_offset: int) -> int:
    """Payload index of a block offset counted from the name start."""
    return raw_offset - PREFIX_LEN


def _shorter_header_word_2(p: bytearray) -> bytes:
    """The reported shape: header word 2, and two header bytes fewer (taken after the firmware word)."""
    struct.pack_into("<I", p, _at(OFF_HEADER_CONST), 2)
    del p[_at(0x1F): _at(0x21)]
    return bytes(p)


def _header_word(n):
    def t(p: bytearray) -> bytes:
        struct.pack_into("<I", p, _at(OFF_HEADER_CONST), n)
        return bytes(p)
    return t


def _unknown_blob(p: bytearray) -> bytes:
    p[_at(OFF_BLOB): _at(OFF_BLOB) + 12] = bytes(range(1, 13))
    return bytes(p)


def _header_length(n):
    def t(p: bytearray) -> bytes:
        struct.pack_into("<H", p, _at(0x26), n)
        return bytes(p)
    return t


def _no_length_word(p: bytearray) -> bytes:
    struct.pack_into("<H", p, _at(0x57), 0)
    return bytes(p)


CASES = [
    ("reported_shape", _shorter_header_word_2, "header word"),
    ("header_word_2", _header_word(2), "header word"),
    ("header_word_4", _header_word(4), "header word"),
    ("header_length_5", _header_length(5), "header length at +0x26"),
    ("header_length_8", _header_length(8), "header length at +0x26"),
    ("header_length_4_on_the_corpus_header", _header_length(4), "where the header length 4"),
    ("unknown_blob", _unknown_blob, "GUI blob"),
    ("no_length_word", _no_length_word, "length word"),
]


@pytest.fixture(params=CASES, ids=[c[0] for c in CASES])
def refused(request):
    _, transform, words = request.param
    data = _with_first_block(transform)
    assert RvmsFile.parse(data).all_checksums_ok, "the case is a well-formed container with valid checksums"
    return data, words


def test_unit_blocks_refuse_by_name(refused):
    data, words = refused
    with pytest.raises(UnsupportedLayout) as ei:
        unit_blocks(RvmsFile.parse(data))
    assert words in str(ei.value) and "inverter block 0" in str(ei.value)


def test_api_and_json_decoder_refuse_rather_than_return_settings(refused):
    data, _ = refused
    with pytest.raises(UnsupportedLayout):
        mk2vsc.loads(data)
    with pytest.raises(UnsupportedLayout):
        decode_bytes(data, include_raw_settings=True)


@pytest.mark.parametrize("verb", ["show", "census", "diagnose"])
def test_cli_refuses_with_a_nonzero_exit(refused, verb, tmp_path, capsys):
    data, words = refused
    p = tmp_path / "case.rvms"
    p.write_bytes(data)
    assert main([verb, str(p)]) != 0
    cap = capsys.readouterr()
    assert words in cap.out + cap.err


def test_the_reported_shape_was_read_twelve_bytes_too_far_on():
    """Why the check exists: under the old upload-form test the reported shape reads as upload form."""
    data = _with_first_block(_shorter_header_word_2)
    raw = next(s for s in RvmsFile.parse(data).sections if s.name == SECTION_DATA).raw[2:]
    assert any(raw[OFF_BLOB: OFF_BLOB + 10]), "the timestamp now sits where the blob test looks"
    assert struct.unpack_from("<H", raw, 0x63 - 2)[0] != SETTINGS_LEN_WORD, "and +0x63 is not the settings array"
    assert struct.unpack_from("<H", raw, 0x57 - 2)[0] == SETTINGS_LEN_WORD, "the array moved to +0x57"


def test_every_corpus_header_passes(good_files):
    for name, data in good_files.items():
        assert unit_blocks(RvmsFile.parse(data)), name
