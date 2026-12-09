"""
Every claim in docs/FIELDS.md and units.py that can be checked against the corpus, checked against
the corpus.  These are the tests that make the field table trustworthy; when they fail on a new file
the *table* is what needs revising.
"""
import collections
import datetime as dt
import os
import struct

from tests.conftest import FIXTURES

from mk2vsc.schema import schema_of
from mk2vsc.sections import MAGIC, RvmsFile
from mk2vsc.units import unit_blocks, N_SETTINGS
from mk2vsc.fields import BY_ID, FIELDS, CONFIRMED, HIGH, UNKNOWN


def _units(good_files):
    for name, data in good_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            yield name, u


def test_serial_sits_at_0x3a_and_firmware_at_0x1b(good_files):
    """+0x38 on blocks with the shorter header (``header_shift`` -2, tests/test_short_header.py)."""
    for name, u in _units(good_files):
        assert u.header_shift in (0, -2), name
        assert u.raw[0x3A + u.header_shift: 0x3C + u.header_shift] == b"HQ", name
        assert len(u.serial) == 11
        assert 1_000_000 <= u.firmware_version <= 9_999_999, f"{name}: +0x1b low 24 bits are not a seven-digit firmware number"
        assert u.u32(0x13) == 3


def test_systems_a_to_d_run_firmware_2729560(home_files):
    for name, u in _units(home_files):
        assert u.firmware_version == 2729560, f"{name}: firmware word differs -- new firmware in corpus?"
        assert u.firmware_word_high_byte == 0 and u.firmware_word == 2729560, name    # bits 24..31 clear on every block


def test_blocks_in_one_file_have_distinct_serials_and_slots(good_files, manifest):
    by_file = {e["file"]: e for e in manifest["entries"]}
    for name, data in good_files.items():
        if by_file[name]["origin"] == "prepared":
            continue  # some archived v1 grafts are known-defective (both blocks slot (0,0)); device output never is
        blocks = unit_blocks(RvmsFile.parse(data))
        assert len({u.serial for u in blocks}) == len(blocks), name
        assert len({u.slot for u in blocks}) == len(blocks), f"{name}: slot bytes (+0x35,+0x37) must differ between units"


def test_assistant_flag_values(good_files, manifest):
    """docs/FORMAT.md 3.1.1. Low nibble: bits 2-3 = number of phases - 1, bits 0-1 = the unit index of the master
    of the block's phase (the lowest unit index among the blocks with its phase byte). High nibble: e or f on
    format 1.33, 5 on the format 1.30 file. On every device download and GUI export; our prepared files include
    known-defective grafts whose two blocks share slot (00, 0)."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    seen = collections.Counter()
    for name, data in good_files.items():
        if by_file[name]["origin"] not in ("download", "gui-export"):
            continue
        f = RvmsFile.parse(data)
        blocks = unit_blocks(f)
        phases = {u.phase_byte for u in blocks}
        version = f.section(b"Mk2vscInfo").payload[6:]
        for u in blocks:
            master = min(v.unit_index for v in blocks if v.phase_byte == u.phase_byte)
            assert u.assistant_flag & 0x0F == (len(phases) - 1) << 2 | master, (name, u.serial, hex(u.assistant_flag))
            assert u.assistant_flag >> 4 in ({0xE, 0xF} if version == b"1.33" else {0x5}), (name, version, u.assistant_flag)
            seen[u.assistant_flag] += 1
    assert set(seen) == {0xF4, 0xF5, 0xE4, 0xE5, 0xE0, 0xE8, 0xE9, 0xEA, 0x54, 0x55}, seen


def test_systems_a_to_d_flags_are_the_split_phase_pair_values(home_files):
    seen = collections.Counter(u.assistant_flag for _, u in _units(home_files))
    assert set(seen) <= {0xF4, 0xF5, 0xE4, 0xE5}, seen
    for name, u in _units(home_files):
        # x4 on slot (00,00), x5 on (86,01)
        assert (u.assistant_flag & 0x0F) == (4 if u.slot == (0, 0) else 5), (name, u.slot, u.assistant_flag)


def test_upload_form_shift_puts_settings_at_0x63(good_files):
    n_upload = 0
    for name, data in good_files.items():
        f = RvmsFile.parse(data)
        output_v = schema_of(f)[5]
        for u in unit_blocks(f):
            if u.is_upload_form:
                n_upload += 1
                assert u.header_shift == 0, "upload form is seen with the corpus header only"
                assert u.settings_offset == 0x63
                assert u.raw[0x45:0x51] == bytes.fromhex("010008004a3981804e93d70c"), "constant 12-byte GUI blob prefix"
            else:
                h = u.header_shift
                assert u.settings_offset == 0x59 + h
                assert u.raw[0x45 + h:0x4F + h] == b"\x00" * 10
            assert output_v.in_range(u.setting(5)), \
                f"{name}: inverter output voltage {u.setting(5)} outside its schema range -- offset model wrong for this block"
    assert n_upload >= 4, "corpus should contain upload-form blocks (GUI exports)"


def test_systems_a_to_d_are_120_v_inverters(home_files):
    for name, u in _units(home_files):
        assert u.setting(5) == 120, name


def test_contributed_systems_output_voltage(good_files):
    """230 V on Systems E to H, 120 V on the System I Quattro (docs/FORMAT.md 7)."""
    for name, u in _units(good_files):
        system = name.split("/")[0]
        if system in ("system_e", "system_f", "system_g", "system_h"):
            assert u.setting(5) == 230, name
        elif system == "system_i":
            assert u.setting(5) == 120, name


def test_save_timestamp_is_a_plausible_unix_time(good_files):
    lo, hi = dt.datetime(2026, 6, 1, tzinfo=dt.timezone.utc), dt.datetime(2026, 12, 31, tzinfo=dt.timezone.utc)
    for name, u in _units(good_files):
        t = u.save_datetime
        assert t is not None and lo <= t <= hi, (name, u.save_timestamp)


def test_systems_a_to_d_settings_decode_to_their_installed_values(home_files):
    """The values the installer of Systems A to D chose (48 V lithium banks, 120 V pairs)."""
    for name, u in _units(home_files):
        if u.assistant_area[:4] == b"\x40\x00\xa7\xfe" or u.setting(2) == 0:
            continue  # stub-installed blocks carry zeroed settings; recorded, not sensible
        abs_v, flt_v = u.setting(2) / 100, u.setting(3) / 100
        assert 40 <= abs_v <= 60 and 40 <= flt_v <= 60, (name, abs_v, flt_v)
        assert flt_v <= abs_v + 0.01, f"{name}: float above absorption"
        assert u.setting(4) in (35,), name                 # charge current, installer-set
        assert u.setting(6) == 500, name                   # 50.0 A input limit
        assert 30 <= u.setting(11) / 100 <= 52, name       # DC low shutdown
        assert u.setting(12) in (200, 640), name           # restart offset 2.0 / 6.4 V
        assert 45 <= u.setting(54) / 100 <= 55, name       # VS entry
        assert 50 <= u.setting(58) / 100 <= 65, name       # VS return (64.00 = unreachable, real bug)
        assert u.setting(64) in (0, 200, 300), name        # Ah
        assert u.setting(65) in (170, 190, 196), name      # 85/95/98 %
        assert (u.setting(65) == 170) == (u.setting(64) == 0), name   # 85 %, the default, where no capacity is set
        assert u.setting(73) == 6300, name
        assert u.setting(81) in (0, 1), name
        assert u.setting(88) == 5200, name


def test_systems_a_to_d_grid_code_is_none_or_other(home_files, manifest):
    """On Systems A to D setting 81 (the grid code, tests/test_toggle_chain.py) is 0 on every bare download and 1
    (Other) on every block whose assistant was installed via the GUI."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    for name, u in _units(home_files):
        e = by_file[name]
        if e["state"] == "bare" and e["origin"] == "download":
            assert u.setting(81) == 0, name
        if e["origin"] == "gui-export" and u.has_assistant_flag:
            assert u.setting(81) == 1, name


def test_retracted_vs_soc_field_is_the_high_byte_of_setting_88(good_files):
    for name, u in _units(good_files):
        if u.setting(88) == 5200:
            assert u.raw[u.setting_offset(88) + 1] == 0x14 == 20


def test_settings_129_to_189_are_the_grid_code_parameter_block(good_files):
    """docs/FIELDS.md 128-191: 0xffff when no named standard is selected (81 = 0 none, 1 Other); filled for a named
    one, with the same 61 words on every block carrying that code (17 on Systems E and F, 5 on F and G)."""
    filled = {0: 0, 1: 0, 5: 15, 17: 38}
    blocks = {}
    for name, u in _units(good_files):
        code, region = u.setting(81), tuple(u.settings()[129:190])
        assert sum(v != 0xFFFF for v in region) == filled[code], (name, u.serial, code)
        assert blocks.setdefault(code, region) == region, (name, u.serial, code)


def test_field_table_is_consistent():
    ids = [f.id for f in FIELDS]
    assert ids == sorted(ids) and len(ids) == len(set(ids))
    for f in FIELDS:
        assert f.offset == 0x59 + 2 * f.id
        assert f.confidence in ("CONFIRMED", "HIGH", "MEDIUM", "LOW", "UNKNOWN")
        if f.confidence in (CONFIRMED, HIGH):
            assert f.evidence, f"{f.name}: a CONFIRMED/HIGH field must state its evidence"
        if f.confidence == UNKNOWN:
            assert f.observed, f"{f.name}: an UNKNOWN field must at least record observed values"


def test_word_0x0180_precedes_the_settings_array(good_files):
    for name, u in _units(good_files):
        assert u.u16(u.settings_offset - 2) == 0x0180, name


def test_virtual_switch_load_thresholds_are_current_in_centiamps(home_files):
    """The VEConfigure tab showed 1000 W / 750 W on a 120 V inverter; the same-period download holds 833 / 625,
    i.e. 8.33 A / 6.25 A.  Every block of Systems A to D decodes to a plausible AC current."""
    june = [u for name, u in _units(home_files) if name.startswith("system_b/system_b_2026-06-0")]
    assert len(june) >= 2, "the two early-June downloads (same period as the screenshot) must be in the corpus"
    for u in june:
        assert (u.setting(52), u.setting(56)) == (833, 625)
        assert round(u.setting(52) / 100 * 120) == 1000 and round(u.setting(56) / 100 * 120) == 750
    for name, u in _units(home_files):
        if u.setting(2) == 0:
            continue
        assert 3 <= u.setting(52) / 100 <= 30, (name, u.setting(52))
        assert 3 <= u.setting(56) / 100 <= 30, (name, u.setting(56))
        assert u.setting(51) == 40 and u.setting(50) == 60, name       # 0.40 and 0.60 at the schema's /100 scale
        assert u.setting(70) in (0, 50), name                            # VS SoC threshold: 25 % (0 on an unconfigured system)


# 128 == 191 per inverter on every GUI-authored ESS download; != on every never-started byte graft.
GUI_AUTHORED_ESS = ("system_b_", "system_c_", "system_a_2026-09-03", "system_d_2026-09-04")
NEVER_STARTED_GRAFT = ("system_a_2026-08-13", "system_a_2026-08-14", "system_d_2026-08-13", "system_d_2026-08-14")


def test_grid_code_checker_words_agree_on_gui_authored_ess_downloads(good_files, manifest):
    by_file = {e["file"]: e for e in manifest["entries"]}
    seen = {"gui": 0, "graft": 0, "graft_unequal": 0}
    for name, u in _units(good_files):
        e = by_file[name]
        base = name.split("/")[-1]
        if e["state"] != "ess" or e["origin"] not in ("download", "gui-export"):
            continue
        if base.startswith(GUI_AUTHORED_ESS):
            assert u.setting(128) == u.setting(191), (name, hex(u.setting(128)), hex(u.setting(191)))
            seen["gui"] += 1
        elif base.startswith(NEVER_STARTED_GRAFT):
            seen["graft"] += 1
            seen["graft_unequal"] += u.setting(128) != u.setting(191)
    assert seen["gui"] >= 10 and seen["graft"] >= 10, seen
    assert seen["graft_unequal"] >= 10, seen   # every graft file has at least one inverter with 128 != 191


def test_phase_bytes_in_the_corpus_and_their_angle(good_files, manifest):
    """docs/FORMAT.md 3.1.1: every phase byte in the corpus has a label, and the low nibble times 30 degrees is the
    angle the contributor named the file after (System E 120 and 240 degrees, System I 180)."""
    from mk2vsc.units import PHASE_LABELS
    seen = {u.phase_byte for _, u in _units(good_files)}
    assert seen == {0x00, 0x04, 0x08, 0x86, 0xC6} and seen <= set(PHASE_LABELS), seen
    named = {"two_phase_120": 120, "two_phase_240": 240, "split_phase_180": 180}
    checked = 0
    for e in manifest["entries"]:
        for key, angle in named.items():
            if key in e.get("contributed", ""):
                second = [u for u in unit_blocks(RvmsFile.parse(good_files[e["file"]])) if u.phase_byte][0]
                assert (second.phase_byte & 0x0F) * 30 == angle, (e["file"], hex(second.phase_byte))
                checked += 1
    assert checked == 3


def _system_of(manifest):
    return {e["file"]: e["system"] for e in manifest["entries"]}


def test_phase_bytes_unit_indexes_and_flags_of_the_contributed_systems(good_files, manifest):
    """docs/FORMAT.md 3.1.1, the table of Systems E to I: (+0x35, +0x37, +0x36) of each block, in unit-index order,
    on every file of each system."""
    system = _system_of(manifest)
    seen = collections.defaultdict(set)
    for name, data in good_files.items():
        if system[name] in ("E", "F", "G", "H", "I"):
            us = sorted(unit_blocks(RvmsFile.parse(data)), key=lambda u: u.unit_index)
            seen[system[name]].add(tuple((u.phase_byte, u.unit_index, u.assistant_flag) for u in us))

    def pair(phase, flag):
        return (0x00, 0, flag), (phase, 1, flag + 1)

    assert dict(seen) == {
        "E": {pair(0x04, 0xE4), pair(0x08, 0xE4), pair(0x04, 0xF4)},
        "F": {((0x00, 0, 0xE0),)},
        "G": {((0x00, 0, 0xE8), (0x04, 1, 0xE9), (0x08, 2, 0xEA))},
        "H": {tuple((4 * (i % 3), i, 0xE8 + i % 3) for i in range(6))},
        "I": {pair(0xC6, 0x54)},
    }


def test_settings_1_and_49_per_system(good_files, manifest):
    """docs/FIELDS.md, the observed values of settings 1 and 49; docs/FORMAT.md 7 (setting 49 on the Quattro)."""
    system = _system_of(manifest)
    s1 = collections.defaultdict(set)
    for name, data in good_files.items():
        if system[name] == "extra":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            assert u.setting(49) == (130 if system[name] == "I" else 0), (name, u.serial, u.setting(49))
            s1[system[name]].add(u.setting(1))
    assert all(s1[s] == {0x4DFE} for s in "ABCDFG"), dict(s1)
    assert s1["H"] == s1["I"] == {0x5DFE}
    assert 0xCDFE in s1["E"] and len(s1["E"]) == 6


def test_units_per_phase_and_unit_mask(good_files, manifest):
    """docs/FORMAT.md 3.1 and 3.1.1: +0x2f is the number of units on the block's phase on its phase master and 0xff
    on the others, +0x30 repeats it, +0x31 has one bit per unit, and three zero bytes follow. On every device
    download and GUI export (our prepared files include grafts whose two blocks share slot (00, 0))."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    seen = set()
    for name, data in good_files.items():
        if by_file[name]["origin"] not in ("download", "gui-export"):
            continue
        blocks = unit_blocks(RvmsFile.parse(data))
        phases = len({u.phase_byte for u in blocks})
        for u in blocks:
            at = u.header_shift
            is_master = u.unit_index == u.assistant_flag & 0x03
            assert u.units_per_phase == (len(blocks) // phases if is_master else None), (name, u.serial)
            assert u.u8(0x30 + at) == u.u8(0x2F + at), (name, u.serial)
            assert u.unit_mask == (1 << len(blocks)) - 1, (name, u.serial)
            assert u.raw[0x32 + at: 0x35 + at] == bytes(3), (name, u.serial)
            seen.add((len(blocks), u.units_per_phase, u.unit_mask))
    assert seen == {(1, 1, 0x01), (2, 1, 0x03), (3, 1, 0x07), (6, 2, 0x3F), (6, None, 0x3F)}, seen


def _schema_firmwares(f):
    return {struct.unpack_from("<I", s.payload, 4)[0] & 0xFFFFFF for s in f.sections if s.name == b"BareSettingInfo"}


def test_the_second_firmware_word_names_a_schema_of_the_file(good_files, manifest):
    """docs/FORMAT.md 3.4: on every block, +0x22 is the firmware of one of the file's BareSettingInfo sections. The
    +0x1b word differs from it on System I, the first part of System J and two of System G's three blocks; the
    parts of System J are read cut at their headers (tests/test_sections.py)."""
    system = _system_of(manifest)
    files = [(name, RvmsFile.parse(data)) for name, data in good_files.items()]
    j = os.path.join(FIXTURES, "system_j", "system_j_2026-02-06_download_ess_deviceform_1.rvms")
    data = open(j, "rb").read()
    starts = [i for i in range(len(data)) if data.startswith(MAGIC, i)]
    starts = [s - 2 for s in starts] + [len(data)]
    files += [(f"J part {n}", RvmsFile.parse(data[a:b])) for n, (a, b) in enumerate(zip(starts, starts[1:]))]
    differ = collections.defaultdict(set)
    for name, f in files:
        schemas = _schema_firmwares(f)
        for u in unit_blocks(f):
            assert u.firmware_version_2 in schemas, (name, u.serial, u.firmware_version_2, schemas)
            key = name if name.startswith("J") else system[name]
            if u.firmware_version != u.firmware_version_2 and key != "extra":   # private fixtures: the claim above only
                differ[key].add((u.unit_index, u.firmware_version, u.firmware_version_2))
    assert dict(differ) == {
        "I": {(0, 2053459, 2753459), (1, 2053459, 2753459)},
        "J part 0": {(0, 1971508, 2671508)},
        "G": {(0, 2623570, 2698570), (2, 2623570, 2698570)},
    }, dict(differ)


def test_the_header_length_at_0x26_places_the_fields_after_it(good_files, manifest):
    """docs/FORMAT.md 3.1: the u16 at +0x26 is 6 on the corpus header and 4 on the shorter one, the number of bytes
    between it and the byte at +0x2e (+0x2c on the shorter header), whose value follows the system. The reader
    takes the shift from it and requires the serial where it says (tests/test_layout.py)."""
    system = _system_of(manifest)
    seen = collections.defaultdict(set)
    for name, u in _units(good_files):
        assert u.u16(0x26) == 6 + u.header_shift, (name, u.serial)
        if system[name] != "extra":
            seen[(u.u16(0x26), u.u8(0x2E + u.header_shift))].add(system[name])
    assert dict(seen) == {(6, 0x02): set("ABCDE"), (6, 0x2F): set("FGH"), (4, 0x03): {"I"}}, dict(seen)


def test_the_phase_bytes_low_nibble_is_the_phase_angle_and_bits_6_7_the_mode(good_files, manifest):
    """docs/FORMAT.md 3.1.1: the angles each system's topology implies, 30 degrees per step of the low nibble; System
    E's files are named after their angle and System I's after its mode (the .vsc side is in tests/test_vsc.py)."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    split, three = {0, 180}, {0, 120, 240}
    expected = {"A": split, "B": split, "C": split, "D": split, "F": {0}, "G": three, "H": three, "I": split}
    modes = collections.defaultdict(set)
    for name, data in good_files.items():
        e = by_file[name]
        if e["system"] == "extra" or e["origin"] not in ("download", "gui-export"):
            continue
        blocks = unit_blocks(RvmsFile.parse(data))
        want = expected.get(e["system"]) or {0, 240 if "240" in e["contributed"] else 120}
        assert {u.phase_angle for u in blocks} == want, (name, [hex(u.phase_byte) for u in blocks])
        for u in blocks:
            assert (u.phase_mode is None) == (u.phase_angle == 0), (name, u.serial)
            if u.phase_mode:
                modes[e["system"]].add(u.phase_mode)
    assert dict(modes) == {"A": {"floating"}, "B": {"floating"}, "C": {"floating"}, "D": {"floating"},
                           "E": {"fixed"}, "G": {"fixed"}, "H": {"fixed"}, "I": {"floating with return"}}, dict(modes)
    assert "floating_with_return" in by_file[next(n for n in good_files if by_file[n]["system"] == "I")]["contributed"]
