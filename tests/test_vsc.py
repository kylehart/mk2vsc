"""VEConfigure settings files (.vsc) and VE.Bus System Configurator files (.vms): read-only (mk2vsc/vsc.py).

The 18 files are O1LER's (mk2vsc-70).  System K: one MultiPlus 12/800 .vsc saved by VEConfigure, and two copies
the contributor edited by hand (test_a, test_b).  System L: System Configurator demo units, six .vms and nine .vsc,
in split-phase and three-phase sets (a tenth .vsc attached is byte-identical to one of the nine).

What these tests check is the reading: where each part of the file is, against evidence inside the files
(checksums, the file's own schema, VEConfigure's second copy of the settings, the .vms records).  What VEConfigure
or a device does with an edited .vsc is not tested here or anywhere: mk2vsc does not write .vsc files.
"""
import collections
import glob
import os
import struct

import pytest

from mk2vsc import vsc
from mk2vsc.census import census_text
from mk2vsc.cli import main
from mk2vsc.fields import fitted
from mk2vsc.schema import parse_schema
from mk2vsc.sections import RvmsFile, RvmsParseError, UnsupportedLayout
from mk2vsc.units import PHASE_LABELS
from tests.conftest import FIXTURES, all_fixture_paths, saved_file_paths, rel

K_SAVED = "system_k/system_k_saved_by_veconfigure.vsc"
K_TEST_A = "system_k/system_k_test_a_settings_array_25A.vsc"
K_TEST_B = "system_k/system_k_test_b_datafilesection_20A.vsc"
HAND_EDITED = {K_TEST_A, K_TEST_B}
SYSTEM_A = "system_a/system_a_2026-07-20_download_bare_deviceform_1.rvms"


def _read(name):
    with open(os.path.join(FIXTURES, name), "rb") as fh:
        return fh.read()


VSC = sorted(rel(p) for p in saved_file_paths() if p.endswith(".vsc"))
VMS = sorted(rel(p) for p in saved_file_paths() if p.endswith(".vms"))
WRITTEN_BY_VECONFIGURE = [n for n in VSC if n not in HAND_EDITED]


@pytest.fixture(scope="module")
def files():
    return {n: vsc.parse_vsc(_read(n)) for n in VSC}


def test_the_fixture_set():
    assert len(VSC) == 12 and len(VMS) == 6
    assert sum(n.startswith("system_k/") for n in VSC) == 3


def test_kind_of_names_every_fixture():
    assert {vsc.kind_of(_read(rel(p))) for p in all_fixture_paths()} == {"rvms"}
    assert {vsc.kind_of(_read(n)) for n in VSC} == {"vsc"}
    assert {vsc.kind_of(_read(n)) for n in VMS} == {"vms"}


# ------------------------------------------------------------------------------------------------- .vsc layout
def test_container_version_and_firmware(files):
    for n, v in files.items():
        assert v.checksums_ok, n
        assert tuple(s.name for s in v.container.sections) == vsc.VSC_SECTIONS, n
        assert struct.unpack_from("<I", v.payload, 0)[0] == 2, n
        if n.startswith("system_k/"):
            assert (v.version, v.firmware, len(v.payload)) == ("1.33", 2661556, 4096), n
        else:
            assert (v.version, v.firmware, len(v.payload)) == ("1.12", 0, 4190), n


def test_the_settings_array_is_where_the_schema_fits_best(files):
    """The settings array at end - 384 is, of every offset in the section, the one whose values best fit the file's
    own schema, by 25 settings over the next.  Outside their range: none on System K; 74 and 85 on the demo units."""
    for n, v in files.items():
        hit, tot, best, runner = v.fit()
        assert best == v.settings_offset, n
        assert (tot, runner) == (138, 113), n
        if n.startswith("system_k/"):
            assert (hit, v.out_of_range()) == (138, []), n
        else:
            assert (hit, v.out_of_range()) == (136, [74, 85]), n


def test_the_schema_records_have_the_corpus_scales(files):
    """Scale and offset agree with System A's BareSettingInfo on 190 of the 192 records: the records are the same
    settings in the same order.  46 has another offset (as on other 230 V units, mk2vsc-71); 85 is unexplained."""
    ref = parse_schema(RvmsFile.parse(_read(SYSTEM_A)).section(b"BareSettingInfo").payload)
    for n, v in files.items():
        differ = [r.id for r, q in zip(v.schema, ref) if (r.scale, r.offset) != (q.scale, q.offset)]
        assert differ == [46, 85], n


def test_the_header_group_carries_the_unit_index_and_the_flag_nibble_model(files):
    seen = {}
    for n, v in files.items():
        g = v.group
        seen[n] = (g.units_per_phase, g.raw[1], g.unit_mask, g.raw[3:6], g.phase_byte, g.flag, g.unit_index)
        phases = bin(g.unit_mask).count("1")          # one unit per phase in every set held
        assert g.units_per_phase == 1, n
        assert g.flag & 0x0F == ((phases - 1) << 2) | g.unit_index, n
    assert seen[K_SAVED] == (1, 1, 0x01, b"\0\0\0", 0x00, 0xF0, 0)
    assert seen["system_l/system_l_3phase_floating_unit3.vsc"] == (1, 1, 0x07, b"\0\0\0", 0x88, 0xFA, 2)
    assert seen["system_l/system_l_split_unit2_floating_with_return.vsc"] == (1, 1, 0x03, b"\0\0\0", 0xC6, 0xF5, 1)


# ------------------------------------------------------------------------------------------------- DatafileSection
# The setting ids that carry a DatafileSection value, in every .vsc we hold.
SETTING_KEYS = (set(range(2, 13)) | set(range(15, 49)) | set(range(50, 60)) | set(range(62, 74)) | {81, 83, 84, 86, 87, 88}
                | set(range(128, 192)))


def test_the_datafile_section_check_byte(files):
    """The bytes after the leading u32 sum to 0 mod 256 in every file VEConfigure wrote.  test_b, whose key 4 the
    contributor changed with only the section checksum fixed, fails it, so its result (VEConfigure showed the
    settings array's value) does not separate 'VEConfigure ignores this section' from 'VEConfigure rejected it'."""
    for n, v in files.items():
        assert v.datafile_check_ok == (n != K_TEST_B), n
        assert len(v.datafile) == (172 if n.startswith("system_k/") else 175), n
        keys = [k for k, _ in v.datafile]
        assert len(set(keys)) == len(keys), n
        assert {k for k in keys if k < 0x8000} == SETTING_KEYS, n


# Settings whose DatafileSection value is exactly the value decoded with the file's own schema.
EXACT = {5, 7, 8, 9, 10, 15, 36, 44, 46, 48, 57, 59, 62, 65, 71, 72, 73, 86} | set(range(128, 190))


def test_datafile_values_are_the_decoded_settings_times_a_factor_fixed_per_setting(files):
    """In every file VEConfigure wrote, a setting's DatafileSection value is its decoded value times a factor that is
    the same in every file: 1 for the EXACT settings (7: raw x 15 = minutes; 62: the period in ms; 72: (raw + 1)/256),
    1680 for the voltages of these 12 V units, 60 for 23 settings, 6 for charge current, 10 for setting 6, 2300 for
    six currents, and four one-off values.  The 12 V unit and
    the demo units hold different raw values for 39 of those settings (20 of them in the grid-code block), so the
    factors are not a coincidence of equal inputs.  What the factors other than 1 mean is not known."""
    factors = {}
    for n in WRITTEN_BY_VECONFIGURE:
        v = files[n]
        for k, value in v.datafile:
            if k >= 190:
                continue
            decoded = v.schema[k].decode(v.setting(k))
            if decoded:
                factors.setdefault(k, set()).add(round(value / decoded, 9))
    assert {k: f for k, f in factors.items() if len(f) > 1} == {}
    assert {k for k, f in factors.items() if f == {1.0}} == EXACT
    one = {k: f.pop() for k, f in factors.items()}
    assert {k for k, f in one.items() if f == 1680.0} == {2, 3, 11, 17, 18, 29, 30, 54, 58, 66, 68, 88}
    assert one[4] == 6.0 and one[6] == 10.0
    assert {k for k, f in one.items() if f == 2300.0} == {16, 28, 50, 51, 52, 56}
    assert {k for k, f in one.items() if f == 60.0} == {19, 20, 21, 22, 23, 24, 25, 26, 27, 31, 32, 33, 34, 35, 38, 39,
                                                         40, 41, 42, 53, 55, 67, 69}
    assert {k: one[k] for k in (12, 45, 47, 87)} == {12: 11445.0, 45: 26.714285714, 47: 53.0, 87: -1000.0}
    assert collections.Counter(one.values()) == {1.0: 80, 1680.0: 12, 60.0: 23, 6.0: 1, 10.0: 1, 2300.0: 6,
                                                 11445.0: 1, 26.714285714: 1, 53.0: 1, -1000.0: 1}
    assert len({k for n in WRITTEN_BY_VECONFIGURE for k, _ in files[n].datafile if k < 190}) == 135 and len(one) == 127
    k, l_ = files[K_SAVED], files["system_l/system_l_split_unit1_l1.vsc"]
    differ = {i for i in one if k.setting(i) != l_.setting(i)}
    assert differ == {2, 3, 4, 5, 6, 9, 10, 15, 16, 28, 50, 51, 52, 56, 65, 72, 73, 87, 128} | set(range(130, 150))


def test_settings_7_to_9_decode_to_the_minutes_veconfigure_stores(files, capsys):
    """docs/FIELDS.md 7 to 9: mk2vsc decodes the absorption times to minutes, raw x 15, x 360 and x 60, and in every
    file VEConfigure wrote its DatafileSection holds those minutes (factor 1 above).  The decode is the one ``show``
    prints, with the file's own schema; setting 9 is 1 h on System K and 8 h on the demo units."""
    seen = set()
    for n in WRITTEN_BY_VECONFIGURE:
        v = files[n]
        fields, stored = fitted(v.schema), dict(v.datafile)
        for k in (7, 8, 9):
            assert fields[k].decode(v.setting(k)) == stored[k], (n, k)
            seen.add((k, v.setting(k), stored[k]))
    assert seen == {(7, 4, 60), (8, 28, 10080), (9, 1, 60), (9, 8, 480)}
    assert main(["show", os.path.join(FIXTURES, K_SAVED)]) == 0
    rows = {line.split()[0]: " ".join(line.split()[-2:]) for line in capsys.readouterr().out.splitlines() if line.strip()}
    assert [rows[n] for n in ("repeated_absorption_time_min", "repeated_absorption_interval_min",
                              "max_absorption_time_min")] == ["60 min", "10080 min", "60 min"]


def _differing_offsets(a: bytes, b: bytes):
    assert len(a) == len(b)
    return [i for i in range(len(a)) if a[i] != b[i]]


def test_the_contributors_two_edits_are_where_the_reader_places_them(files):
    """test_a differs from the saved file only in setting 4 of the settings array (31 -> 25) and that section's
    checksum; test_b only in DatafileSection key 4 (186 -> 120) and that section's checksum.  The contributor
    reports VEConfigure showing 25 A for test_a and 31 A for test_b; we have not run VEConfigure on them."""
    saved, a, b = files[K_SAVED], files[K_TEST_A], files[K_TEST_B]
    sec = saved.container.section(b"BareSettingDataInfo")
    setting4 = sec.payload_start + saved.settings_offset + 8
    assert set(_differing_offsets(_read(K_SAVED), _read(K_TEST_A))) <= {setting4, setting4 + 1} | set(
        range(sec.checksum_offset, sec.checksum_offset + 4))
    assert (saved.setting(4), a.setting(4)) == (31, 25)
    assert [i for i, (p, q) in enumerate(zip(saved.settings(), a.settings())) if p != q] == [4]
    assert dict(a.datafile)[4] == dict(saved.datafile)[4] == 186.0

    dsec = saved.container.section(b"DatafileSection")
    at = dsec.payload_start + 8 + 10 * [k for k, _ in saved.datafile].index(4) + 2
    assert set(_differing_offsets(_read(K_SAVED), _read(K_TEST_B))) <= set(range(at, at + 8)) | set(
        range(dsec.checksum_offset, dsec.checksum_offset + 4))
    assert (dict(saved.datafile)[4], dict(b.datafile)[4]) == (186.0, 120.0)
    assert b.settings() == saved.settings()


# ------------------------------------------------------------------------------------------------- .vms
@pytest.fixture(scope="module")
def systems():
    return {n: vsc.parse_vms(_read(n)) for n in VMS}


MODE_BY_NAME = {"3phase_fixed": 0, "3phase_floating": 1, "split_fixed": 0, "split_floating": 1,
                "split_floating_with_return": 2, "split_unconfigured": 0}


def _set(name):
    return os.path.basename(name)[len("system_l_"):].rsplit(".", 1)[0]


def test_vms_checksum_length_names_and_mode_byte(systems):
    for n, s in systems.items():
        assert s.checksum_ok, n
        assert len(s.data) == vsc.VMS_HEAD + vsc.VMS_RECORD * len(s.units) + len(vsc.VMS_TRAILER) + 1, n
        assert len(s.units) == (3 if "3phase" in n else 2), n
        assert all(u.name == "$%08X" % u.id for u in s.units), n
        assert s.mode_byte == MODE_BY_NAME[_set(n)], n


# (.vsc, the .vms it belongs to), by the contributor's file names.  One L1 file serves every set of its shape: the
# three-phase floating set's L1 unit is byte-identical to the fixed set's, and the split-phase sets share one.
PAIRS = [("3phase_fixed_unit1", "3phase_fixed"), ("3phase_fixed_unit2", "3phase_fixed"),
         ("3phase_fixed_unit3", "3phase_fixed"), ("3phase_fixed_unit1", "3phase_floating"),
         ("3phase_floating_unit2", "3phase_floating"), ("3phase_floating_unit3", "3phase_floating"),
         ("split_unit1_l1", "split_fixed"), ("split_unit1_l1", "split_floating"),
         ("split_unit1_l1", "split_floating_with_return"), ("split_unit2_fixed", "split_fixed"),
         ("split_unit2_floating", "split_floating"), ("split_unit2_floating_with_return", "split_floating_with_return")]


def test_each_vsc_header_group_matches_its_vms_record(files, systems):
    """Matched by unit index, a unit's .vsc header group and its .vms record hold the same units per phase, unit
    mask, zero bytes, unit index, the flag's low nibble and the phase byte's angle bits.  The flag's high nibble is
    f in every .vsc and e in every .vms.  The phase byte's mode bits differ on the split-phase floating sets, where
    the .vms record keeps 06 and the .vsc carries 86 or c6; the .vms header byte carries the mode there."""
    by_set = {_set(n): s for n, s in systems.items()}
    mode_bits = {0: 0x00, 1: 0x80, 2: 0xC0}
    mismatched_mode = []
    for vsc_set, vms_set in PAIRS:
        v = files[f"system_l/system_l_{vsc_set}.vsc"]
        s = by_set[vms_set]
        (u,) = [u for u in s.units if u.group.unit_index == v.group.unit_index]
        g, h = v.group, u.group
        assert g.raw[:6] == h.raw[:6] and g.unit_index == h.unit_index, vsc_set
        assert (g.flag & 0x0F, g.flag >> 4, h.flag >> 4) == (h.flag & 0x0F, 0xF, 0xE), vsc_set
        assert g.phase_byte & 0x3F == h.phase_byte & 0x3F, vsc_set
        if g.unit_index:
            assert g.phase_byte & 0xC0 == mode_bits[s.mode_byte], vsc_set
        if g.phase_byte != h.phase_byte:
            mismatched_mode.append(vsc_set)
    assert mismatched_mode == ["split_unit2_floating", "split_unit2_floating_with_return"]


def test_an_unconfigured_vms_lists_every_unit_at_l1_unit_0(systems):
    s = systems["system_l/system_l_split_unconfigured.vms"]
    assert [(u.group.phase_byte, u.group.unit_index, u.group.unit_mask) for u in s.units] == [(0, 0, 1), (0, 0, 1)]


def test_phase_labels_cover_the_demo_phase_bytes(files, systems):
    seen = {v.group.phase_byte for v in files.values()} | {u.group.phase_byte for s in systems.values() for u in s.units}
    assert seen == {0x00, 0x04, 0x06, 0x08, 0x84, 0x86, 0x88, 0xC6}
    assert seen <= set(PHASE_LABELS)


# ------------------------------------------------------------------------------------------------- refusals of the reader
def test_the_reader_refuses_layouts_it_has_not_seen():
    data = bytearray(_read(K_SAVED))
    at = data.index(b"1.33")
    data[at: at + 4] = b"1.34"
    with pytest.raises(UnsupportedLayout):
        vsc.parse_vsc(bytes(data))
    vms = bytearray(_read(VMS[0]))
    with pytest.raises(UnsupportedLayout):
        vsc.parse_vms(bytes(vms[:20] + vms[21:]))
    with pytest.raises(RvmsParseError):
        vsc.parse_vms(_read(SYSTEM_A))


# ------------------------------------------------------------------------------------------------- commands
def test_show_validate_and_census_read_a_vsc_and_a_vms(capsys):
    v, s = os.path.join(FIXTURES, K_SAVED), os.path.join(FIXTURES, "system_l/system_l_3phase_floating.vms")
    assert main(["show", v, s]) == 0
    out = capsys.readouterr().out
    assert "VEConfigure settings file (.vsc), read-only" in out
    assert "settings array at +0xe80: 138/138 in the file's own ranges" in out
    assert "absorption_V" in out and "14 V" in out
    assert "phase mode of L2/L3 floating" in out and "phase byte 84 (L2)" in out
    assert main(["validate", v, s]) == 0
    out = capsys.readouterr().out
    assert "(3 sections, .vsc, one unit)" in out and "(.vms, sum of bytes 0 mod 256)" in out
    text, ok = census_text(_read(K_SAVED), "k.vsc")
    assert ok and "settings at +0xe80 138/138 in range (best +0xe80, next best 113)" in text
    text, ok = census_text(_read(K_TEST_B), "b.vsc")
    assert ok and "check byte WRONG" in text
    assert main(["show", "--json", v]) == 1


def test_the_phase_bytes_low_nibble_is_the_angle_each_file_is_named_after(files):
    """docs/FORMAT.md 3.1.1: 30 degrees per step of the low nibble, as on the downloads (tests/test_claims.py):
    unit 1 at L1 (and System K's single unit), split-phase unit 2 at 180, three-phase units 2 and 3 at 120 and 240;
    and the mode bits as the file names say, none on L1."""
    for n, v in files.items():
        name = os.path.basename(n)
        angle = 180 if "split_unit2" in name else 120 if "3phase" in name and "unit2" in name else \
            240 if "3phase" in name and "unit3" in name else 0
        mode = 0xC0 if "floating_with_return" in name else 0x80 if "floating" in name else 0x00
        assert ((v.group.phase_byte & 0x0F) * 30, v.group.phase_byte & 0xC0) == (angle, mode), (n, hex(v.group.phase_byte))


def test_the_aes_currents_second_copy_does_not_follow_setting_5(files):
    """mk2vsc/fields.py setting 50: VEConfigure's second copy stores amps x 2300 even where setting 5 reads 231 V
    (System K), so it is not amps x the output voltage."""
    k = files["system_k/system_k_saved_by_veconfigure.vsc"]
    assert k.schema[5].decode(k.setting(5)) == 231
    amps = k.schema[50].decode(k.setting(50))
    stored = dict(k.datafile)[50]
    assert amps and stored == pytest.approx(amps * 2300) and stored != pytest.approx(amps * 231 * 10)
