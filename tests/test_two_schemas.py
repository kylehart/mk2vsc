"""Files that carry more than one ``BareSettingInfo`` (mk2vsc-72, docs/ERRORS.md ConflictingSchemas).

A three-unit download attached to mk2vsc-70 carries the sections Mk2vscInfo, BareSettingInfo, BareSettingData,
BareSettingInfo, BareSettingData, BareSettingData: two schemas, from firmware 2698570 and 2623570, with identical
records.  Nothing in a block says which schema it follows.  These files are built here from a corpus download in
that section order: a second schema with identical records reads as one schema, and one whose records differ is
refused by name from every entry point, so no value is decoded or range-checked against the wrong schema."""
import os
import struct

import pytest

import mk2vsc
from mk2vsc.census import census_text
from mk2vsc.cli import main
from mk2vsc.decode import decode_bytes
from mk2vsc.schema import schema_of, schema_payloads, firmware_of_schema, HEADER_LEN, RECORD_LEN
from mk2vsc.sections import RvmsFile, Section, SECTION_INFO, ConflictingSchemas
from mk2vsc.units import check_layout
from mk2vsc.writer import set_settings
from tests.conftest import FIXTURES

SOURCE = os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms")
OTHER_FIRMWARE = 2623570


def _second_schema(change=None) -> bytes:
    """SOURCE with a copy of its schema inserted after the first block, its firmware number set to
    OTHER_FIRMWARE, and ``change(payload)`` applied to the copy."""
    f = RvmsFile.parse(open(SOURCE, "rb").read())
    info = f.section(SECTION_INFO)
    copy = bytearray(info.payload)
    struct.pack_into("<I", copy, 4, (struct.unpack_from("<I", copy, 4)[0] & 0xFF000000) | OTHER_FIRMWARE)
    if change:
        change(copy)
    first_block = f.unit_sections[0]
    sections = list(f.sections)
    sections.insert(sections.index(first_block) + 1, Section.build(SECTION_INFO, 0, bytes(copy), 0))
    return RvmsFile(magic_raw=f.magic_raw, sections=sections, length=0).rebuild().to_bytes()


def _offset_of_setting_46_is_200(p: bytearray) -> None:
    struct.pack_into("<h", p, HEADER_LEN + RECORD_LEN * 46 + 2, 200)


@pytest.fixture(scope="module")
def identical():
    return _second_schema()


@pytest.fixture(scope="module")
def conflicting():
    return _second_schema(_offset_of_setting_46_is_200)


def test_the_built_files_have_the_reported_section_order(identical, conflicting):
    for data in (identical, conflicting):
        f = RvmsFile.parse(data)
        assert f.all_checksums_ok
        assert [s.name.decode() for s in f.sections] == ["Mk2vscInfo", "BareSettingInfo", "BareSettingData",
                                                         "BareSettingInfo", "BareSettingData"]
        assert [firmware_of_schema(p) for p in schema_payloads(f)] == [2729560, OTHER_FIRMWARE]


def test_identical_records_read_as_one_schema(identical):
    original = schema_of(RvmsFile.load(SOURCE))
    assert schema_of(RvmsFile.parse(identical)) == original
    check_layout(RvmsFile.parse(identical))
    cfg = mk2vsc.loads(identical)
    assert cfg.value("absorption") == mk2vsc.load(SOURCE).value("absorption")


def test_census_says_the_file_carries_two_schemas(identical):
    text, ok = census_text(identical, "two.rvms")
    assert ok, text
    assert f"2 BareSettingInfo sections with identical records (firmware 2729560, {OTHER_FIRMWARE})" in text


def test_differing_records_are_refused_by_name(conflicting):
    f = RvmsFile.parse(conflicting)
    with pytest.raises(ConflictingSchemas) as ei:
        schema_of(f)
    assert ei.value.settings == (46,) and ei.value.firmwares == (2729560, OTHER_FIRMWARE)
    assert "setting(s) 46" in str(ei.value)
    with pytest.raises(ConflictingSchemas):
        check_layout(f)
    with pytest.raises(ConflictingSchemas):
        mk2vsc.loads(conflicting)
    with pytest.raises(ConflictingSchemas):
        decode_bytes(conflicting)
    with pytest.raises(ConflictingSchemas):
        set_settings(conflicting, [(None, "absorption", 56.0)])


@pytest.mark.parametrize("verb", ["show", "census", "diagnose"])
def test_cli_refuses_differing_records(conflicting, verb, tmp_path, capsys):
    p = tmp_path / "two.rvms"
    p.write_bytes(conflicting)
    assert main([verb, str(p)]) != 0
    cap = capsys.readouterr()
    assert "BareSettingInfo sections" in cap.out + cap.err


def test_the_assistant_transforms_refuse_a_schema_between_blocks(tmp_path, capsys):
    """The upload-form transforms were derived on files whose blocks are their last sections. A System D ESS pair
    with its schema repeated after the first block is refused by name, by the library and the CLI, before any
    payload is placed."""
    from mk2vsc.assistant import remove_assistant, reinstall_assistant, AssistantRefused
    from mk2vsc.upload_form import to_upload_form, TransformRefused
    f = RvmsFile.parse(open(os.path.join(FIXTURES, "system_d", "system_d_2026-09-04_download_ess_deviceform_1.rvms"), "rb").read())
    sections = list(f.sections)
    sections.insert(sections.index(f.unit_sections[0]) + 1, Section.build(SECTION_INFO, 0, f.section(SECTION_INFO).payload, 0))
    data = RvmsFile(magic_raw=f.magic_raw, sections=sections, length=0).rebuild().to_bytes()
    order = "Mk2vscInfo, BareSettingInfo, BareSettingData, BareSettingInfo, BareSettingData"
    assert mk2vsc.loads(data).value("absorption")          # the readers take it: the two schemas are identical
    with pytest.raises(TransformRefused, match=f"last sections; this file's sections are {order}$"):
        to_upload_form(data, timestamp=1_788_000_000)
    for fn in (remove_assistant, reinstall_assistant):
        with pytest.raises(AssistantRefused, match="inverter blocks are their last sections"):
            fn(data, timestamp=1_788_000_000)
    src, out = tmp_path / "two.rvms", tmp_path / "out.rvms"
    src.write_bytes(data)
    assert main(["assistant", "remove", str(src), "-o", str(out), "--resets-the-vebus"]) == 1
    assert "REFUSED: the assistant transforms are derived on files whose inverter blocks" in capsys.readouterr().err
    assert not out.exists()
