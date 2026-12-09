"""Decoding with the file's own schema (fields.fit, mk2vsc-71).

On the 120 V units of Systems A to D the schema record for setting 46 (highest acceptable mains voltage) is scale 1,
offset +100, default 40, range 20 to 40: 140 V, 120 to 140 V.  On the 230 V MultiPlus-II downloads attached to
mk2vsc-70 it is offset +200, default 70, range 30 to 70: 270 V, 230 to 270 V.  mk2vsc decoded and encoded with the
fixed +100, so those units read 100 V low and an edit wrote a value 100 V away from the one asked for.

The files here are built from a corpus download with that one record replaced by the 230 V record and setting 46
set to its default on both blocks, so every reader is tested on the record the 230 V units carry.  A second build
gives setting 6 (AC input limit, a divisor of 10) a scale the field table does not use, to show a contradicted scale
is marked and never encoded."""
import os
import struct

import pytest

import mk2vsc
from mk2vsc.api import render_summary
from mk2vsc.decode import decode_bytes
from mk2vsc.diff import diff_bytes
from mk2vsc.fields import BY_NAME, fit, fitted, fields_of
from mk2vsc.schema import schema_of, HEADER_LEN, RECORD_LEN, SettingInfo
from mk2vsc.sections import RvmsFile, SECTION_INFO
from mk2vsc.units import unit_blocks, PREFIX_LEN
from mk2vsc.writer import set_settings, WriteRefused
from tests.conftest import FIXTURES

SOURCE = os.path.join(FIXTURES, "system_b", "system_b_2026-07-20_download_bare_deviceform_1.rvms")
MAINS_HIGH = BY_NAME["mains_highest_acceptable_V"]
AC_LIMIT = BY_NAME["ac1_input_limit_A"]
RECORD_230V_46 = (1, 200, 70, 30, 70)     # scale, offset, default, min, max on the 230 V units


def _build(record_id: int, record: tuple, raw=None) -> bytes:
    """SOURCE with schema record ``record_id`` replaced and, when ``raw`` is given, that setting set to it on
    every block."""
    f = RvmsFile.parse(open(SOURCE, "rb").read())
    payloads = []
    for s in f.sections:
        p = bytearray(s.payload)
        if s.name == SECTION_INFO:
            struct.pack_into("<hhHHH", p, HEADER_LEN + RECORD_LEN * record_id, *record)
        elif s.is_unit and raw is not None:
            u = next(b for b in unit_blocks(f) if b.section is s)
            struct.pack_into("<H", p, u.setting_offset(record_id) - PREFIX_LEN, raw)
        payloads.append(bytes(p))
    return f.rebuild(payloads).to_bytes()


@pytest.fixture(scope="module")
def unit_230v():
    return _build(MAINS_HIGH.id, RECORD_230V_46, raw=70)


@pytest.fixture(scope="module")
def contradicted_scale():
    return _build(AC_LIMIT.id, (-100, 0, 5000, 100, 10000))


def test_the_corpus_record_and_the_fixed_offset_agree():
    rec = schema_of(RvmsFile.load(SOURCE))[MAINS_HIGH.id]
    assert (rec.scale, rec.offset, rec.default, rec.min, rec.max) == (1, 100, 40, 20, 40)
    assert fit(MAINS_HIGH, rec) is MAINS_HIGH
    assert mk2vsc.load(SOURCE).value("mains_highest_acceptable_V") == {"HQ0000B0001": 140, "HQ0000B0002": 140}


def test_fit_takes_the_records_offset():
    rec = SettingInfo(MAINS_HIGH.id, *RECORD_230V_46)
    f = fit(MAINS_HIGH, rec)
    assert f.raw_offset == 200 and not f.schema_mismatch
    assert f.decode(70) == 270 and f.encode(265) == 65
    assert MAINS_HIGH.decode(70) == 170, "the fixed table alone reads a 230 V unit 100 V low"


def test_readers_decode_the_230v_record(unit_230v):
    cfg = mk2vsc.loads(unit_230v)
    assert set(cfg.value("mains_highest_acceptable_V").values()) == {270}
    assert cfg["HQ0000B0001"].as_dict()["mains_highest_acceptable_V"] == 270
    entry = next(e for e in decode_bytes(unit_230v)["units"][0]["settings"] if e["id"] == MAINS_HIGH.id)
    assert (entry["raw"], entry["value"]) == (70, 270)
    assert "270 V" in render_summary(cfg, include_unknown=True)


def test_the_writer_encodes_with_the_records_offset(unit_230v):
    out, edits = set_settings(unit_230v, [(None, "mains_highest_acceptable_V", 265)])
    assert {e.new_raw for e in edits} == {65}
    assert {e.as_dict()["new"] for e in edits} == {265}
    assert set(mk2vsc.loads(out).value("mains_highest_acceptable_V").values()) == {265}
    row = next(s for s in diff_bytes(unit_230v, out).units[0].settings if s["id"] == MAINS_HIGH.id)
    assert (row["old"], row["new"]) == (270, 265)


def test_the_range_message_is_in_the_units_own_volts(unit_230v):
    with pytest.raises(WriteRefused) as ei:
        set_settings(unit_230v, [(None, "mains_highest_acceptable_V", 275)])
    assert "range 30..70 (230..270 V)" in str(ei.value)
    with pytest.raises(WriteRefused):      # 160 V would have been raw 60 (260 V) under the fixed offset
        set_settings(unit_230v, [(None, "mains_highest_acceptable_V", 160)])


def test_a_contradicted_scale_is_marked_and_never_encoded(contradicted_scale):
    fld = fields_of(RvmsFile.parse(contradicted_scale))[AC_LIMIT.id]
    assert "scale -100" in fld.schema_mismatch and "scale -10" in fld.schema_mismatch
    cfg = mk2vsc.loads(contradicted_scale)
    assert "50 A !" in render_summary(cfg)
    assert "ac1_input_limit_A" in render_summary(cfg).splitlines()[-2]
    entry = next(e for e in decode_bytes(contradicted_scale)["units"][0]["settings"] if e["id"] == AC_LIMIT.id)
    assert entry["schema_mismatch"] == fld.schema_mismatch
    with pytest.raises(WriteRefused) as ei:
        set_settings(contradicted_scale, [(None, "ac_limit", 30)])
    assert "does not encode a value it cannot decode" in str(ei.value)


def test_fields_outside_the_schema_rule_are_left_alone():
    """LOW and UNKNOWN fields, flag registers and unused records keep the fixed table."""
    sch = schema_of(RvmsFile.load(SOURCE))
    table = fitted(sch)
    vll = BY_NAME["vll_temp_compensation"]          # LOW: centred on 32768 though its record's offset is 0
    assert sch[vll.id].offset != vll.raw_offset and table[vll.id] is vll
    assert table[BY_NAME["flags0"].id] is BY_NAME["flags0"]
    assert sch[BY_NAME["ac2_input_limit_A"].id].unused and table[49] is BY_NAME["ac2_input_limit_A"]
    assert fitted(None)[MAINS_HIGH.id] is MAINS_HIGH
