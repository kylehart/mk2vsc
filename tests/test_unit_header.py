"""The unit-block header between the firmware word and the serial (docs/FORMAT.md 3.1, issue #97).

bolchisb/openveconfig reads this stretch as a sequence of fields (``readHeader``, pkg/rvsc/unit.go), reverse-
engineered from VEConfigure: a section version at +0x13, the unit's VE.Bus long ID at +0x17, a letter index,
configuration-protocol byte and identify flag at +0x1f, the firmware number at +0x22, a length and that many
device-version bytes from +0x26, a response character, then the 9-byte system record.  These tests check what the
corpus can show about those bytes; the meanings stay theirs.
"""
import collections

from mk2vsc.sections import RvmsFile
from mk2vsc.schema import schema_payloads
from mk2vsc.units import unit_blocks, OFF_HEADER_CONST, OFF_UNIT_CONST, OFF_EXT_LEN

AUTHORED = ("download", "gui-export")
OFF_AFTER_EXT = 0x2E      # the byte after the device-version bytes on the corpus header (+0x2c on the shorter one)
OFF_ZERO_AFTER_TS = 0x53  # the u32 after the save timestamp, device form


def _blocks(good_files):
    for name, data in good_files.items():
        f = RvmsFile.parse(data)
        for u in unit_blocks(f):
            yield name, f, u


def test_the_word_at_0x13_is_3_on_every_block(good_files):
    for name, _, u in _blocks(good_files):
        assert u.u32(OFF_HEADER_CONST) == 3, (name, u.serial)


def test_the_bytes_at_0x1f_are_ff_01_01_or_ff_00_01(good_files):
    """docs/FORMAT.md 3.1: ``ff 01 01`` on Systems A to H, ``ff 00 01`` on System I."""
    seen = collections.defaultdict(set)
    for name, _, u in _blocks(good_files):
        seen[u.raw[0x1F:0x22].hex()].add(name.split("/")[0])
    assert set(seen) <= {"ff0101", "ff0001"}, dict(seen)
    assert seen["ff0001"] == {"system_i"}, dict(seen)


def test_the_word_at_0x17_is_one_value_per_unit(good_files, manifest):
    """On every device download and GUI export the word at +0x17 is the same for a serial and shared with no other
    serial.  Only blocks we built differ: three prepared half-ESS files and the synthetic fixtures."""
    origin = {e["file"]: e["origin"] for e in manifest["entries"]}
    values = collections.defaultdict(set)
    for name, _, u in _blocks(good_files):
        if origin.get(name) in AUTHORED:
            values[u.serial].add(u.u32(OFF_UNIT_CONST))
    assert values and all(len(v) == 1 for v in values.values()), {s: v for s, v in values.items() if len(v) > 1}
    words = [next(iter(v)) for v in values.values()]
    assert len(set(words)) == len(words), "two serials share a word"


def test_the_byte_after_the_device_version_bytes_is_the_schema_headers_byte_8(good_files):
    """The byte after the bytes +0x26 counts (+0x2e on the corpus header, +0x2c on the shorter one) equals byte 8 of
    every BareSettingInfo header in the file: 02, 2f or 03 by system."""
    seen = set()
    for name, f, u in _blocks(good_files):
        b = u.raw[0x28 + u.u16(OFF_EXT_LEN)]
        assert 0x28 + u.u16(OFF_EXT_LEN) == OFF_AFTER_EXT + u.header_shift, (name, u.serial)
        assert all(p[8] == b for p in schema_payloads(f)), (name, u.serial, b, [p[8] for p in schema_payloads(f)])
        seen.add(b)
    assert {0x02, 0x2F} <= seen, seen


def test_the_word_after_the_save_timestamp_is_zero(good_files):
    """docs/FORMAT.md 3.1, +0x53 on device-form blocks; openveconfig reads +0x4f as one 8-byte timestamp."""
    for name, _, u in _blocks(good_files):
        if not u.is_upload_form:
            assert u.u32(OFF_ZERO_AFTER_TS + u.header_shift) == 0, (name, u.serial)
