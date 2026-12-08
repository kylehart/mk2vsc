"""The untested-on-hardware notice (writer.untested_on_hardware, docs/SAFETY.md).

Every settings edit uploaded so far ran on split-phase pairs of 48 V, 120 V MultiPlus units on firmware 2729560,
in files of format 1.33.  The writer edits other files the guards accept, because a u16 change with recomputed
checksums is the same operation on every layout mk2vsc reads, but it must say that no such upload has been tested.
Each case here changes one property of a corpus download."""
import os
import struct

import pytest

import mk2vsc
from mk2vsc.cli import main
from mk2vsc.schema import HEADER_LEN, RECORD_LEN
from mk2vsc.sections import RvmsFile, SECTION_INFO, SECTION_MK2
from mk2vsc.units import unit_blocks, OFF_FIRMWARE, PREFIX_LEN
from mk2vsc.writer import untested_on_hardware, untested_notice, set_settings, WriteRefused
from tests.conftest import FIXTURES

SOURCE = os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms")


def _read(p):
    with open(p, "rb") as fh:
        return fh.read()


def _rewrite(data: bytes, info=None, block=None, mk2=None) -> bytes:
    f = RvmsFile.parse(data)
    payloads = []
    for s in f.sections:
        p = bytearray(s.payload)
        if s.name == SECTION_INFO and info:
            info(p)
        elif s.is_unit and block:
            block(p, next(u for u in unit_blocks(f) if u.section is s))
        elif s.name == SECTION_MK2 and mk2:
            mk2(p)
        payloads.append(bytes(p))
    return f.rebuild(payloads).to_bytes()


def _one_block(data: bytes) -> bytes:
    f = RvmsFile.parse(data)
    keep = [s for s in f.sections if not s.is_unit] + [f.unit_sections[0]]
    return RvmsFile(magic_raw=f.magic_raw, sections=keep, length=0).rebuild().to_bytes()


def _firmware(p, u):
    struct.pack_into("<I", p, OFF_FIRMWARE - PREFIX_LEN, 2623570)


def _format_132(p):
    p[6:10] = b"1.32"


def _nominal_24(p):
    for sid in (2, 3):                     # absorption and float: 24.00 to 32.00 V
        struct.pack_into("<HHH", p, HEADER_LEN + RECORD_LEN * sid + 4, 2880, 2400, 3200)


def _ac_230(p):
    struct.pack_into("<HHH", p, HEADER_LEN + RECORD_LEN * 5 + 4, 230, 210, 245)


def _set_230(p, u):
    struct.pack_into("<H", p, u.setting_offset(5) - PREFIX_LEN, 230)


def _nominal_24_values(p, u):
    struct.pack_into("<HH", p, u.setting_offset(2) - PREFIX_LEN, 2880, 2760)


CASES = {
    "single_unit": (lambda d: _one_block(d), "1 inverter(s) with phase bytes"),
    "firmware": (lambda d: _rewrite(d, block=_firmware), "firmware 2623570"),
    "format": (lambda d: _rewrite(d, mk2=_format_132), "file format 1.32"),
    "nominal": (lambda d: _rewrite(d, info=_nominal_24, block=_nominal_24_values), "a 24 V battery system"),
    "ac_volts": (lambda d: _rewrite(d, info=_ac_230, block=_set_230), "AC output 230 V"),
}


@pytest.fixture(params=sorted(CASES))
def case(request):
    build, words = CASES[request.param]
    return build(_read(SOURCE)), words


def test_systems_a_to_d_downloads_carry_no_notice(home_files, manifest):
    by_file = {e["file"]: e for e in manifest["entries"]}
    n = 0
    for name, data in home_files.items():
        e = by_file[name]
        if e["origin"] == "download" and e["form"] == "deviceform":
            try:
                items = untested_on_hardware(data)
            except WriteRefused:
                continue                       # stub downloads: the writer refuses them outright
            assert items == [], name
            n += 1
    assert n


def test_each_difference_is_named(case):
    data, words = case
    items = untested_on_hardware(data)
    assert len(items) == 1 and words in items[0], items
    assert mk2vsc.loads(data).untested_on_hardware == items
    assert words in untested_notice(items) and "untested on hardware" in untested_notice(items)


def test_the_writer_still_edits_and_verifies(case):
    data, _ = case
    out, edits = set_settings(data, [(None, "charge_current", 30)])
    assert edits and RvmsFile.parse(out).all_checksums_ok


def test_mk2vsc_edit_prints_the_notice_only_when_it_applies(case, tmp_path, capsys):
    data, words = case
    for src, expect in ((data, True), (_read(SOURCE), False)):
        p = tmp_path / "in.rvms"
        p.write_bytes(src)
        assert main(["edit", str(p), "charge_current=30", "-o", str(tmp_path / "out.rvms"), "--overwrite"]) == 0
        out = capsys.readouterr().out
        assert ("untested on hardware" in out) is expect
        if expect:
            assert words in out
