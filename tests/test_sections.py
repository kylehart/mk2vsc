"""
Structure and integrity claims, checked against every good fixture.

If you add a file from a different system, firmware, or VEConfigure version and one of these fails,
that is the interesting result: open an issue with the file.
"""
import collections
import re
import struct

import pytest

from mk2vsc.schema import firmware_of_schema
from mk2vsc.sections import (RvmsFile, RvmsParseError, ConcatenatedConfigurations, sum32_le, MAGIC, SECTION_MK2, SECTION_INFO,
                             SECTION_DATA, scan_unit_blocks)


def test_every_good_file_parses_and_validates(good_path):
    """docs/FORMAT.md 1: Mk2vscInfo, BareSettingInfo, then the blocks; one file (System G) carries a second
    BareSettingInfo after its first block."""
    f = RvmsFile.load(good_path)
    assert [s.name for s in f.sections][:3] == [SECTION_MK2, SECTION_INFO, SECTION_DATA]
    assert all(s.name in (SECTION_DATA, SECTION_INFO) for s in f.sections[3:])
    assert f.unit_sections, "at least one inverter block"
    assert f.all_checksums_ok, f.checksum_report()


def test_one_file_carries_a_second_schema_with_identical_records(good_files):
    """docs/FORMAT.md 1, mk2vsc-72: the System G download, and no other file."""
    from mk2vsc.schema import parse_schema, schema_payloads
    two = {}
    for name, data in good_files.items():
        f = RvmsFile.parse(data)
        payloads = schema_payloads(f)
        if len(payloads) > 1:
            two[name] = ([s.name.decode() for s in f.sections], [firmware_of_schema(p) for p in payloads],
                         [parse_schema(p) for p in payloads])
    assert sorted(two) == ["system_g/system_g_2026-11-18_download_ess_deviceform_1.rvms"]
    order, firmwares, schemas = two.popitem()[1]
    assert order == ["Mk2vscInfo", "BareSettingInfo", "BareSettingData", "BareSettingInfo", "BareSettingData",
                     "BareSettingData"]
    assert firmwares == [2698570, 2623570] and schemas[0] == schemas[1]


def test_systems_a_to_d_are_two_inverter_pairs(home_files):
    for name, data in home_files.items():
        assert len(RvmsFile.parse(data).unit_sections) == 2, name


def test_pointer_chain_is_contiguous_and_ends_at_eof(good_path):
    f = RvmsFile.load(good_path)
    pos = len(f.magic_raw)
    for s in f.sections:
        assert s.start == pos
        assert s.next_ptr == s.end
        pos = s.next_ptr
    assert pos == f.length


def test_round_trip_is_byte_exact(good_path):
    data = open(good_path, "rb").read()
    f = RvmsFile.parse(data)
    assert f.to_bytes() == data
    # rebuilding with unchanged payloads must reproduce pointers and checksums exactly
    assert f.rebuild().to_bytes() == data


def test_checksum_is_plain_word_sum_with_no_constant(good_path):
    """The historical formula sum32(block[2:]) + 0x6142000F is the same thing as sum32 from the length prefix."""
    data = open(good_path, "rb").read()
    f = RvmsFile.parse(data)
    for s in f.unit_sections:
        blk = data[s.name_start: s.checksum_offset]           # 'B'... up to the trailer
        legacy = (sum32_le(blk, 2, len(blk)) + 0x6142000F) & 0xFFFFFFFF
        assert legacy == s.computed_checksum == s.stored_checksum
        assert struct.unpack("<I", b"\x0f\x00Ba")[0] == 0x6142000F


def test_mk2vscinfo_is_one_then_a_four_character_version(good_files):
    for name, data in good_files.items():
        mkp = RvmsFile.parse(data).section(SECTION_MK2).payload
        assert mkp[:4] == b"\x01\x00\x00\x00", name
        assert mkp[4:6] == b"\x04\x00" and re.fullmatch(rb"1\.\d\d", mkp[6:10]), (name, mkp[4:10])


def test_bare_setting_info_is_one_template_per_firmware(good_files):
    """BareSettingInfo is the firmware's schema, not per-unit data: two files on one firmware carry the same bytes."""
    by_fw = collections.defaultdict(set)
    for name, data in good_files.items():
        info = RvmsFile.parse(data).section(SECTION_INFO).payload
        by_fw[firmware_of_schema(info)].add(info)
    assert all(len(v) == 1 for v in by_fw.values()), {fw: len(v) for fw, v in by_fw.items()}


def test_systems_a_to_d_share_one_format_version_and_one_schema(home_files):
    mk = {RvmsFile.parse(d).section(SECTION_MK2).raw for d in home_files.values()}
    info = {RvmsFile.parse(d).section(SECTION_INFO).payload for d in home_files.values()}
    assert len(mk) == 1, "Mk2vscInfo section identical in every file (format version 1.33)"
    assert len(info) == 1, "one firmware, so one BareSettingInfo payload"
    mkp = RvmsFile.parse(next(iter(home_files.values()))).section(SECTION_MK2).payload
    assert mkp[6:10] == b"1.33"


def test_known_bad_files_are_detected(bad_path):
    data = open(bad_path, "rb").read()
    try:
        f = RvmsFile.parse(data)
    except RvmsParseError:
        return  # broken pointer chain: correct outcome
    assert not f.all_checksums_ok, "a KNOWN_BAD file parsed AND validated -- update KNOWN_BAD or investigate"


def test_refused_files_are_refused_by_name(refused_path):
    import mk2vsc.sections as sections
    from tests.conftest import REFUSED, rel
    with pytest.raises(getattr(sections, REFUSED[rel(refused_path)])):
        RvmsFile.parse(open(refused_path, "rb").read())


def _saved_settings_files():
    from tests.conftest import saved_file_paths
    return [p for p in saved_file_paths() if p.endswith(".vsc")]


@pytest.mark.parametrize("path", _saved_settings_files(), ids=lambda p: p.rsplit("/", 1)[-1])
def test_a_vsc_is_refused_by_name_by_the_rvms_readers_and_the_writer(path):
    """A VEConfigure settings file (.vsc, Systems K and L) shares the container but carries one unit's settings in a
    BareSettingDataInfo section and no BareSettingData block: every reader that assumes the download layout, and
    the writer, refuse it by name rather than report zero inverters (mk2vsc-70)."""
    import mk2vsc
    from mk2vsc.sections import SavedSettingsFile
    from mk2vsc.writer import set_settings
    data = open(path, "rb").read()
    assert [s.name for s in RvmsFile.parse_container(data).sections] == [b"Mk2vscInfo", b"BareSettingDataInfo",
                                                                          b"DatafileSection"]
    for read in (RvmsFile.parse, mk2vsc.loads, lambda d: set_settings(d, [(None, "absorption_V", 14.2)])):
        with pytest.raises(SavedSettingsFile):
            read(data)
    assert issubclass(SavedSettingsFile, RvmsParseError)


def test_edit_on_a_vsc_writes_nothing(tmp_path, capsys):
    from mk2vsc.cli import main
    out = tmp_path / "out.vsc"
    assert main(["edit", "-o", str(out), _saved_settings_files()[0], "absorption=14.2"]) == 1
    assert not out.exists()
    assert "VEConfigure settings file (.vsc)" in capsys.readouterr().err


def test_each_part_of_the_firmware_update_download_is_a_complete_file(refused_path):
    """docs/FORMAT.md 1: the configurations sit one after the other, each with section pointers counted from the
    start of its own part, so each part, cut at its header, parses and validates on its own."""
    data = open(refused_path, "rb").read()
    with pytest.raises(ConcatenatedConfigurations) as ei:
        RvmsFile.parse(data)
    starts = ei.value.starts + (len(data),)
    assert len(starts) == 3
    for a, b in zip(starts, starts[1:]):
        part = RvmsFile.parse(data[a:b])
        assert part.all_checksums_ok and part.to_bytes() == data[a:b]
        assert [s.name for s in part.sections] == [b"Mk2vscInfo", b"BareSettingInfo", b"BareSettingData"]


def test_forensic_scan_agrees_with_parser(good_path):
    data = open(good_path, "rb").read()
    f = RvmsFile.parse(data)
    spans = scan_unit_blocks(data)
    assert [s for s, _ in spans] == [u.name_start for u in f.unit_sections]


def test_parse_rejects_garbage():
    with pytest.raises(RvmsParseError):
        RvmsFile.parse(b"\x1d\x00" + b"x" * 40)
    with pytest.raises(RvmsParseError):
        RvmsFile.parse(b"\x1d\x00" + MAGIC + b"\x05\x00hello\xff\xff\xff\xff")


def test_sum32_partial_word_padding():
    assert sum32_le(b"\x01\x00\x00\x00\x02") == 3
    assert sum32_le(b"\xff\xff\xff\xff\x01\x00\x00\x00") == 0  # wraps mod 2**32


def test_format_version_is_1_33_on_every_system_but_i(good_files, manifest):
    """docs/FORMAT.md 1: Mk2vscInfo reads "1.30" on System I and "1.33" on every other readable download."""
    system = {e["file"]: e["system"] for e in manifest["entries"]}
    seen = collections.defaultdict(set)
    for name, data in good_files.items():
        seen[system[name]].add(RvmsFile.parse(data).section(SECTION_MK2).payload[6:10])
    seen.pop("extra", None)
    assert dict(seen) == {**{s: {b"1.33"} for s in "ABCDEFGH"}, "I": {b"1.30"}}


def _without_blocks():
    from tests.conftest import FIXTURES
    import os
    f = RvmsFile.parse(open(os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms"), "rb").read())
    kept = [s for s in f.sections if s.name != SECTION_DATA]
    return {"blocks dropped": RvmsFile(magic_raw=f.magic_raw, sections=kept, length=0).rebuild().to_bytes(),
            "magic header only": f.magic_raw}


@pytest.mark.parametrize("what", ["blocks dropped", "magic header only"])
def test_a_file_with_no_inverter_block_is_refused_by_name(what, tmp_path, capsys):
    """A file whose sections parse but hold no BareSettingData block: every reader that reports or judges settings
    refuses it by name (no table of nothing, no QUALIFIED over zero inverters); validate still reports the container."""
    import mk2vsc
    from mk2vsc.census import census_text
    from mk2vsc.cli import main
    from mk2vsc.decode import decode_bytes
    from mk2vsc.sections import NoInverterBlocks
    data = _without_blocks()[what]
    from mk2vsc.writer import set_settings
    for read in (mk2vsc.loads, decode_bytes, lambda d: set_settings(d, [(None, "absorption_V", 56.0)])):
        with pytest.raises(NoInverterBlocks):
            read(data)
    text, ok = census_text(data, "f")
    assert not ok and "no BareSettingData section" in text
    p = tmp_path / "f.rvms"
    p.write_bytes(data)
    for argv in (["show", str(p)], ["check", str(p), "--expect", "absorption=56.8"],
                 ["edit", str(p), "absorption_V=56.0", "-o", str(tmp_path / "out.rvms")]):
        assert main(argv) != 0, argv
        out = capsys.readouterr()
        assert "no BareSettingData section" in out.out + out.err and ": QUALIFIED" not in out.out, argv
    assert not (tmp_path / "out.rvms").exists()
    assert main(["validate", str(p)]) == 0 and "0 inverters" in capsys.readouterr().out


def test_two_blocks_of_one_serial_are_refused_by_name(tmp_path, capsys):
    """A download whose second block is a copy of its first (checksums recomputed): every reader that reports, judges
    or edits settings refuses it by name, and the CLI prints the reason instead of a traceback."""
    import os
    import mk2vsc
    from mk2vsc.cli import main
    from mk2vsc.decode import decode_bytes
    from mk2vsc.sections import DuplicateSerials
    from mk2vsc.writer import set_settings
    from tests.conftest import FIXTURES
    f = RvmsFile.parse(open(os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms"), "rb").read())
    first = f.unit_sections[0].payload
    data = f.rebuild([first if s.is_unit else s.payload for s in f.sections]).to_bytes()
    for read in (mk2vsc.loads, decode_bytes, lambda d: set_settings(d, [(None, "absorption_V", 56.0)])):
        with pytest.raises(DuplicateSerials, match="two inverter blocks carry the serial HQ0000B000"):
            read(data)
    p = tmp_path / "f.rvms"
    p.write_bytes(data)
    for argv in (["show", str(p)], ["check", str(p), "--expect", "absorption=56.8"],
                 ["edit", str(p), "absorption_V=56.0", "-o", str(tmp_path / "out.rvms")]):
        assert main(argv) != 0, argv
        out = capsys.readouterr()
        assert "two inverter blocks carry the serial" in out.out + out.err and "Traceback" not in out.err, argv
    assert not (tmp_path / "out.rvms").exists()
