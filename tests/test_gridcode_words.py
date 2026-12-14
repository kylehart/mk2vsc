"""Settings 190/191 are grid-code words in the settings array, not an assistant-record header."""
import collections

from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks, N_SETTINGS
from mk2vsc.assistants import grid_code_words, grid_pair_problem, parse_assistant_area
from mk2vsc.cli import main
from mk2vsc.qualify import Intent, qualify_bytes
from mk2vsc.schema import grid_table_of


def test_settings_array_has_192_entries_and_the_area_starts_after_191(good_files):
    assert N_SETTINGS == 192
    for name, data in good_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            assert u.assistant_area_offset == u.settings_offset + 384
            assert len(u.settings()) == 192


def from_our_grafts(name):
    """The System A and D ESS downloads of 2026-08-13/14: the device storing our byte-grafted installs
    (docs/ESS_INJECTION.md section 3)."""
    return "_ess_" in name and name.split("/")[1][:19] in ("system_a_2026-08-13", "system_a_2026-08-14",
                                                           "system_d_2026-08-13", "system_d_2026-08-14")


def test_grid_code_words_carry_the_code_a_counter_and_the_lom_mode(good_files, manifest):
    """docs/FIELDS.md 128 to 191. 190 is 0xffff, 0xfff5 (LOM B) or 0xfff6 (no LOM detection). Wherever 128 is
    written its low byte is the grid code. On every device download and GUI export, our grafts excepted, 191
    carries 128's high byte (the counter), and its low byte is the code plus the first byte of the code's entry in
    the file's own grid-info table (docs/FORMAT.md 2): 0 for codes 1 and 5, 1 for 17, so 191's low byte reads 1, 5
    and 18."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    seen, lom, grafts_disagree, versions = collections.Counter(), collections.Counter(), 0, {}
    for name, data in good_files.items():
        authored = by_file[name]["origin"] in ("download", "gui-export")
        f = RvmsFile.parse(data)
        for u in unit_blocks(f):
            w = grid_code_words(u, grid_table_of(f, u))
            code, w128, w191 = w["grid_code"], w["w128"], w["w191"]
            assert w["w190"] in (0xFFFF, 0xFFF5, 0xFFF6), (name, u.serial, w)
            lom[w["w190"]] += 1
            if w128 != 0xFFFF:
                assert w128 & 0xFF == code, (name, u.serial, w)
            if authored and from_our_grafts(name):
                grafts_disagree += not w["words_agree"]
            elif authored and code:
                assert w["words_agree"] and w191 >> 8 == w128 >> 8, (name, u.serial, w)
                assert w["version"] is not None and w["check_byte_ok"] and w["pair_ok"], (name, u.serial, w)
                versions.setdefault(code, set()).add(w["version"])
            seen[w["state"]] += 1
    assert seen["never"] and seen["set"] and seen["residual"], seen
    assert lom[0xFFF6] == 2 and grafts_disagree == 12, (lom, grafts_disagree)
    assert versions == {1: {0}, 5: {0}, 17: {1}}, versions


def with_setting(data, serial, setting_id, value):
    """The file with one block's setting rewritten and the section checksums recomputed, nothing else changed."""
    f = RvmsFile.parse(data)
    u = next(u for u in unit_blocks(f) if u.serial == serial)
    at = u.section.start + 2 + u.setting_offset(setting_id)
    edited = bytearray(data)
    edited[at:at + 2] = value.to_bytes(2, "little")
    return RvmsFile.parse(bytes(edited)).fixed().to_bytes()


def test_the_check_byte_fails_when_191_is_not_the_code_plus_its_version(good_files):
    """A block whose 191 carries the code without the table's version fails the check byte and the pair."""
    name = next(n for n, d in good_files.items()
                if any(u.setting(81) == 17 for u in unit_blocks(RvmsFile.parse(d))))
    f = RvmsFile.parse(good_files[name])
    u = next(u for u in unit_blocks(f) if u.setting(81) == 17)
    w = grid_code_words(u, grid_table_of(f, u))
    assert w["version"] == 1 and w["check_byte_ok"] and w["pair_ok"], w
    assert grid_code_words(u)["check_byte_ok"] is None, "without a table nothing is claimed"

    edited = RvmsFile.parse(with_setting(good_files[name], u.serial, 191, (u.setting(191) & 0xFF00) | 17))
    v = next(v for v in unit_blocks(edited) if v.serial == u.serial)
    bad = grid_code_words(v, grid_table_of(edited, v))
    assert bad["words_agree"] and bad["check_byte_ok"] is False and not bad["pair_ok"], bad
    assert "not the grid code plus its table version (1)" in bad["summary"]


def test_systems_a_to_d_grid_code_words_take_only_these_values(home_files):
    seen = collections.Counter()
    for name, data in home_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            w = grid_code_words(u)
            assert w["w190"] in (0xFFFF, 0xFFF5), (name, u.serial, w)
            assert w["w191"] in (0xFFFF, 0x0000, 0xFF00, 0x0001, 0x0101, 0x0201, 0x0301), (name, u.serial, w)
            seen[w["state"]] += 1
    assert seen["never"] and seen["set"] and seen["residual"], seen


GUI_AUTHORED = [   # ESS installs authored in VEConfigure by the installer and running (docs/ESS_INJECTION.md section 1)
    "system_b/system_b_2026-08-12_download_ess_deviceform_1.rvms",
    "system_c/system_c_2026-07-24_download_ess_deviceform_1.rvms",
    "system_a/system_a_2026-09-03_download_ess_deviceform_1.rvms",
]
GRAFTED = [        # our byte-grafted installs, stored by the device and never started
    "system_a/system_a_2026-08-13_download_ess_deviceform_1.rvms",
    "system_d/system_d_2026-08-13_download_ess_deviceform_1.rvms",
]


def test_on_gui_authored_downloads_128_equals_191_per_inverter(good_files):
    """128 == 191 on each inverter; the pair may differ (System C) or match (Systems A, B); 190 is 0xfff5 throughout."""
    per_system = {}
    for name in GUI_AUTHORED:
        vals = set()
        for u in unit_blocks(RvmsFile.parse(good_files[name])):
            w = grid_code_words(u)
            assert w["grid_code"] == 1 and w["w190"] == 0xFFF5 and w["words_agree"], (name, u.serial, w)
            assert w["w191"] in (0x0001, 0x0101)
            vals.add(w["w191"])
        per_system[name.split("/")[0]] = vals
    assert per_system == {"system_b": {0x0001}, "system_c": {0x0001, 0x0101}, "system_a": {0x0101}}, per_system


def test_grafted_installs_show_128_and_191_disagreeing_on_one_inverter(good_files):
    for name in GRAFTED:
        agree = [grid_code_words(u)["words_agree"] for u in unit_blocks(RvmsFile.parse(good_files[name]))]
        assert sorted(agree) == [False, True], (name, agree)


def test_never_coded_blocks_read_ffff_in_all_three_words(good_files):
    for name, data in good_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            w = grid_code_words(u)
            if w["state"] == "never":
                assert (w["w128"], w["w190"], w["w191"]) == (0xFFFF, 0xFFFF, 0xFFFF) and u.setting(81) == 0


OUR_BIT11_GRAFTS = {   # bit 11 set with a fixed curve: authored by our graft tooling, stored by the device; not GUI evidence
    "system_a/system_a_2026-08-12_prepared_ess_deviceform_3.rvms",
    "system_a/system_a_2026-08-13_download_ess_deviceform_2.rvms",
    "system_a/system_a_2026-08-13_download_ess_deviceform_3.rvms",
}


def test_on_systems_a_to_d_flags0_bit11_coincides_with_curve_3(home_files):
    """On every GUI- or device-authored block of Systems A to D setting 0 bit 11 is set exactly when
    charge_characteristic = 3, which alone could not tell Victron's name (EnableReducedFloat, storage mode) from
    xcellsior's reading (adaptive charge). The contributed VEConfigure chain does: tests/test_toggle_chain.py.
    The only exceptions are three blocks our own grafts produced."""
    both = collections.Counter()
    for name, data in home_files.items():
        if name in OUR_BIT11_GRAFTS:
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            both[((u.setting(0) >> 11) & 1, u.setting(10))] += 1
    assert set(both) == {(1, 3), (0, 1)}, both


def test_setting_17_is_the_relay_mode_default_on_every_block(good_files):
    for name, data in good_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            assert u.setting(17) == 6400 and u.setting(18) == 4700


def test_gui_ess_record_lengths_unchanged_under_the_new_model(home_files, manifest):
    """Systems A to D; other systems carry other record lengths (tests/test_assistants.py)."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    lengths = collections.Counter()
    for name, data in home_files.items():
        e = by_file[name]
        if e["origin"] != "download" or e["state"] != "ess":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            assert a["kind"] == "records"
            lengths[a["records"][0]["length"]] += 1
    assert set(lengths) == {704, 1152}, lengths


def test_no_device_download_or_gui_export_fails_the_grid_pair_check_but_our_grafts(good_files, manifest):
    """validate and check fail a block whose grid-code words fail ``pair_ok``.  On the corpus that is only the
    downloads of our byte-grafted installs (and files we prepared); no file a working system produced trips it."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    tripped = set()
    for name, data in good_files.items():
        if by_file[name]["origin"] not in ("download", "gui-export"):
            continue
        f = RvmsFile.parse(data)
        for u in unit_blocks(f):
            if grid_pair_problem(grid_code_words(u, grid_table_of(f, u))):
                assert from_our_grafts(name), (name, u.serial)
                tripped.add(name)
    assert set(GRAFTED) <= tripped, tripped


def test_validate_and_check_fail_the_2026_09_04_change(good_files, tmp_path, capsys):
    """docs/HISTORY.md 2026-09-04, issue #49: a GUI-authored download with only 191 changed to 0xff00 on one
    inverter.  The device stored it and the inverters sat in Fault; validate and check now refuse it."""
    name = GUI_AUTHORED[2]                       # System A, grid code 1, 128 = 191 = 0x0101
    data = good_files[name]
    serial = unit_blocks(RvmsFile.parse(data))[0].serial
    p = tmp_path / "unedited.rvms"
    p.write_bytes(data)
    assert main(["validate", str(p)]) == 0
    ok, results = qualify_bytes(data, Intent(settings={}))
    assert not any("grid-code words" in m for _, m in results), results

    edited = with_setting(data, serial, 191, 0xFF00)
    assert RvmsFile.parse(edited).all_checksums_ok
    p.write_bytes(edited)
    capsys.readouterr()
    assert main(["validate", str(p)]) == 1
    out = capsys.readouterr().out
    assert f"BAD {p} {serial} grid-code words: 128 (0x0101) and 191 (0xff00) disagree" in out, out
    ok, results = qualify_bytes(edited, Intent(settings={}))
    assert not ok and any(r == "FAIL" and serial in m and "grid-code words" in m for r, m in results), results
