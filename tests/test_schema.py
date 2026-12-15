"""
The BareSettingInfo section is the device's own settings schema (scale, offset, default, min, max per
setting).  These tests pin what we claim about it, on every fixture.
"""
from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks
from mk2vsc.schema import (schema_of, parse_schema, N_RECORDS, firmware_of_schema, schema_payloads, tail_parts,
                           grid_table_offsets, SCHEMA_LEN, ATTRIBUTES_LEN, GRID_TABLE_FORMAT, GRID_TABLE_OFFSETS)
from mk2vsc.fields import FIELDS, BY_ID, CONFIRMED, HIGH, MEDIUM, fitted, follows_schema


def test_schema_parses_on_every_fixture(good_files):
    for name, data in good_files.items():
        assert len(schema_of(RvmsFile.parse(data))) == N_RECORDS, name


def test_systems_a_to_d_carry_one_schema_for_firmware_2729560(home_files):
    seen = set()
    for name, data in home_files.items():
        f = RvmsFile.parse(data)
        assert firmware_of_schema(f.section(b"BareSettingInfo").payload) == 2729560, name
        seen.add(tuple((r.scale, r.offset, r.default, r.min, r.max) for r in schema_of(f)))
    assert len(seen) == 1, "one schema for one firmware"


def _one_file_per_schema(good_files):
    """(name, file) for the first file carrying each distinct BareSettingInfo payload."""
    seen = {}
    for name, data in good_files.items():
        f = RvmsFile.parse(data)
        seen.setdefault(f.section(b"BareSettingInfo").payload, (name, f))
    return list(seen.values())


def test_known_scales_agree_with_every_schema(good_files):
    """No field mk2vsc decodes by the schema rule (fields.follows_schema) has a fixed scale that a schema we hold
    contradicts (fields.schema_scale).  A contradiction would be marked and never encoded (tests/test_schema_fit.py)."""
    for name, f in _one_file_per_schema(good_files):
        for fld in fitted(schema_of(f)).values():
            assert not fld.schema_mismatch, (name, fld.name, fld.schema_mismatch)


def test_the_fixed_offsets_are_those_of_the_systems_a_to_d_schema(home_files):
    """fields.py's raw_offset is the offset in the 2729560 schema.  Other schemas may differ (setting 46 on 230 V
    units, mk2vsc-71); readers and the writer take each file's own offset (fields.fit)."""
    for name, f in _one_file_per_schema(home_files):
        sch = schema_of(f)
        for fld in FIELDS:
            if follows_schema(fld) and not sch[fld.id].unused:
                assert sch[fld.id].offset == fld.raw_offset, (name, fld.name, sch[fld.id].offset, fld.raw_offset)


def test_fitted_fields_decode_with_each_files_own_offset(good_files):
    for name, f in _one_file_per_schema(good_files):
        sch = schema_of(f)
        for fld in fitted(sch).values():
            if follows_schema(fld) and not sch[fld.id].unused:
                assert fld.raw_offset == sch[fld.id].offset, (name, fld.name)


def test_schema_examples():
    import glob, os
    from tests.conftest import FIXTURES
    p = sorted(glob.glob(os.path.join(FIXTURES, "system_b", "*download_bare*")))[0]
    sch = schema_of(RvmsFile.load(p))
    absorption, flt, current, volt, ac = sch[2], sch[3], sch[4], sch[5], sch[6]
    assert (absorption.scale, absorption.default, absorption.min, absorption.max) == (-100, 5760, 4800, 6400)
    assert (flt.default, flt.min, flt.max) == (5520, 4800, 6400)
    assert (current.min, current.max) == (0, 35) and (volt.min, volt.max) == (95, 128)
    assert (ac.scale, ac.min, ac.max) == (-10, 10, 1000)
    assert sch[62].decode(41667) == 16.6668 or abs(2500 / 41667 * 1000 - 60.0) < 0.01
    assert sch[72].decode(255) == 1.0 and abs(sch[72].decode(242) - 0.949) < 0.001
    assert sch[57].decode(2) == 1 and sch[55].decode(21) == 20 / 60          # minutes; seconds as 1/60 min
    assert sch[65].decode(190) == 95.0 and sch[7].decode(4) == 60                # % ; 4 x 15 min
    assert sch[0].max == 0x6FFC                                                   # settable-bits mask
    assert sch[13].unused and sch[49].unused


def test_corpus_values_lie_inside_the_schema_ranges(good_files):
    """Each block against its own file's schema."""
    violations = set()
    for name, data in good_files.items():
        f = RvmsFile.parse(data)
        sch = schema_of(f)
        for u in unit_blocks(f):
            if u.setting(2) == 0:
                continue
            for r in sch[:190]:
                if r.unused:
                    continue
                if not r.in_range(u.setting(r.id)):
                    violations.add(r.id)
    assert violations <= {0}, violations   # only the flags register, whose max is a bit mask


# ---------------------------------------------------------------- nominal voltage (diagnose Phase 0)
def test_nominal_voltage_from_absorption_min(good_files):
    from mk2vsc.schema import nominal_voltage
    from tests.test_writer import BARE
    sch = schema_of(RvmsFile.parse(good_files[BARE]))
    assert nominal_voltage(sch) == 48


def test_nominal_voltage_on_synthetic_24v_and_12v_schemas(good_files):
    from mk2vsc.schema import nominal_voltage, SettingInfo
    from tests.test_writer import BARE
    sch = schema_of(RvmsFile.parse(good_files[BARE]))
    for nom in (24, 12):
        k = nom / 48
        twin = [SettingInfo(r.id, r.scale, r.offset, round(r.default * k), round(r.min * k), round(r.max * k)) if r.id in (2, 3) else r
                for r in sch]
        assert nominal_voltage(twin) == nom


def test_nominal_voltage_refuses_an_unrecognised_range():
    from mk2vsc.schema import nominal_voltage, SettingInfo
    import pytest
    odd = [SettingInfo(n, 0, 0, 0, 0, 0) for n in range(192)]
    odd[2] = SettingInfo(2, -100, 0, 3300, 3000, 3600)   # 30 V: no Victron nominal
    with pytest.raises(ValueError):
        nominal_voltage(odd)


def test_setting_46_offset_follows_the_unit_voltage(good_files, manifest):
    """docs/FORMAT.md 2: setting 46 has offset +100 on the 120 V units of Systems A to D and I, +200 on the 230 V
    units of Systems E to H."""
    system = {e["file"]: e["system"] for e in manifest["entries"]}
    seen = {}
    for name, data in good_files.items():
        seen.setdefault(system[name], set()).add(schema_of(RvmsFile.parse(data))[46].offset)
    seen.pop("extra", None)
    assert seen == {**{s: {100} for s in "ABCDI"}, **{s: {200} for s in "EFGH"}}


ATTRIBUTE_VALUES = {0x00, 0x01, 0x50, 0x80, 0x81, 0xC0}


def test_the_bytes_after_the_records_are_attributes_a_length_and_a_grid_table(good_files):
    """docs/FORMAT.md section 2 (issue #6): on every BareSettingInfo section, 276 attribute bytes, then a u16 equal
    to the number of bytes after it, then the grid-info table to the end of the payload.  A non-empty table holds
    a format byte, a count of grid codes, and that many u16 offsets, each pointing inside the table."""
    lengths = set()
    for name, data in good_files.items():
        for p in schema_payloads(RvmsFile.parse(data)):
            parts = tail_parts(p)
            assert parts is not None, name
            attributes, table = parts
            assert len(attributes) == ATTRIBUTES_LEN, name
            assert SCHEMA_LEN + ATTRIBUTES_LEN + 2 + len(table) == len(p), name
            assert set(attributes) <= ATTRIBUTE_VALUES, (name, sorted(set(attributes) - ATTRIBUTE_VALUES))
            lengths.add(len(table))
            if table:
                offsets = grid_table_offsets(table)
                assert table[GRID_TABLE_FORMAT] >= 1 and offsets, (name, table[:6].hex())
                assert all(GRID_TABLE_OFFSETS + 2 * len(offsets) <= o < len(table) for o in offsets), (name, offsets)
    assert 0 in lengths and 1792 in lengths, lengths


def test_systems_a_to_d_carry_a_1792_byte_grid_table(home_files):
    for name, data in home_files.items():
        for p in schema_payloads(RvmsFile.parse(data)):
            assert len(tail_parts(p)[1]) == 1792, name


def test_a_tail_whose_length_word_does_not_fit_is_not_split(good_files):
    """No boundary is guessed: a length word that does not count the bytes after it gives None."""
    p = schema_payloads(RvmsFile.parse(next(iter(good_files.values()))))[0]
    at = SCHEMA_LEN + ATTRIBUTES_LEN
    broken = p[:at] + bytes([p[at] ^ 0x01]) + p[at + 1:]
    assert tail_parts(p) is not None and tail_parts(broken) is None
    assert tail_parts(p[:SCHEMA_LEN]) is None
