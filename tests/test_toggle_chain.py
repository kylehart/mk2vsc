"""The VEConfigure files O1LER contributed in mk2vsc-70 (Systems E and F): a chain of exports in which each file
changes one option on the L1 unit, named by the option the contributor changed. Consecutive files are a
fixture pair: the bytes say which settings changed, the file name says which VEConfigure option did it.
The names are the contributor's account of their own VEConfigure session; the diffs are checked here."""
import pytest

from mk2vsc.sections import RvmsFile
from mk2vsc.ui import UI_BITS
from mk2vsc.units import unit_blocks

TOGGLES = "mk2vsc-70 samples/veconfigure-toggles/"


@pytest.fixture(scope="module")
def contributed(good_files, manifest):
    """Original attachment path (as in the manifest's "contributed" key, without the prefix) -> corpus path."""
    return {e["contributed"][len("mk2vsc-70 samples/"):]: e["file"] for e in manifest["entries"] if "contributed" in e}


def settings(good_files, contributed, original, phase_byte=0x00):
    """The settings of the block with this phase byte (0x00: the L1 unit, the one the chain edits)."""
    blocks = [u for u in unit_blocks(RvmsFile.parse(good_files[contributed[original]])) if u.phase_byte == phase_byte]
    assert len(blocks) == 1
    return blocks[0].settings()


def test_setting_81_holds_the_grid_code_the_contributor_selected(good_files, contributed):
    """docs/FIELDS.md 81: the stored value is the grid code's number, not its position in VEConfigure's list."""
    chain = [("veconfigure-toggles/08_overruled_by_remote_off.rvms", 17),
             ("veconfigure-toggles/09_gridcode_other_and_stop_charger_below_off.rvms", 1),        # "Other"
             ("veconfigure-toggles/23_gridcode_other_lom_off.rvms", 1),
             ("veconfigure-toggles/24_gridcode_en50549_lom_b.rvms", 17),                          # EN 50549-1
             ("veconfigure-toggles/25_gridcode_en50549_lom_off.rvms", 17),
             ("veconfigure-toggles/30_l1_reset_to_defaults.rvms", 0),                            # none
             ("device-form/ess_multiplus2_device_form.rvsc", 17),
             ("veconfigure-toggles/40_ess_gridcode_vde_ar_n_4105.rvsc", 5)]                      # VDE-AR-N 4105
    assert [(name, settings(good_files, contributed, name)[81]) for name, _ in chain] == chain
    # the chain edits the L1 unit only: the System E L2 unit keeps the baseline's code throughout
    for name, _ in chain[:6]:
        assert settings(good_files, contributed, name, phase_byte=0x04)[81] == 17


def test_setting_81_values_in_the_corpus(good_files):
    seen = {u.setting(81) for data in good_files.values() for u in unit_blocks(RvmsFile.parse(data))}
    assert seen == {0, 1, 5, 17}, seen


def test_grid_code_words_count_every_grid_code_save(good_files, contributed):
    """docs/FIELDS.md 128 to 191, O1LER's table: 190 follows the loss-of-mains choice, the high byte of 128 and 191
    rises by one on every grid-code save (a LOM-only change and a reset to defaults included), the low byte of
    128 is the code, and 191's low byte is 18 for code 17."""
    chain = [("08_overruled_by_remote_off.rvms", 17, 0xFFF5, 0x0011, 0x0012),
             ("09_gridcode_other_and_stop_charger_below_off.rvms", 1, 0xFFF5, 0x0101, 0x0101),
             ("23_gridcode_other_lom_off.rvms", 1, 0xFFF6, 0x0201, 0x0201),
             ("24_gridcode_en50549_lom_b.rvms", 17, 0xFFF5, 0x0311, 0x0312),
             ("25_gridcode_en50549_lom_off.rvms", 17, 0xFFF6, 0x0411, 0x0412),
             ("30_l1_reset_to_defaults.rvms", 0, 0xFFF5, 0x0500, 0x0500)]
    got = []
    for name, *_ in chain:
        s = settings(good_files, contributed, "veconfigure-toggles/" + name)
        got.append((name, s[81], s[190], s[128], s[191]))
    assert got == chain


def test_units_of_one_system_differ_only_in_the_counter(good_files, contributed):
    """System G: the three units carry grid code 5 with counters 0, 2 and 0 (O1LER's file name says so)."""
    f = RvmsFile.parse(good_files[contributed["device-form/three_phase_gridcode_counter_differs.rvms"]])
    words = [(u.setting(81), u.setting(190), u.setting(128), u.setting(191)) for u in unit_blocks(f)]
    assert words == [(5, 0xFFF5, 0x0005, 0x0005), (5, 0xFFF5, 0x0205, 0x0205), (5, 0xFFF5, 0x0005, 0x0005)]


# Each step of the chain: the file, then every change on the L1 unit against the file before it. A flag register
# lists its bits ("+11" set, "-11" cleared); another setting its (before, after); "129-189" the count of changed
# words. The reset to defaults (30) changes 30 settings at once and is not listed; 31 is compared with it.
CHAIN = [
    ("00_baseline.rvms", None),
    ("01_aes_type_search_mode.rvms", {1: ["+15"]}),
    ("02_powerassist_off.rvms", {0: ["-5"]}),
    ("03_shutdown_on_soc_off.rvms", {83: (20, 0), 84: (40, 0)}),
    ("04_enable_aes_off.rvms", {0: ["+8"]}),
    ("05_do_not_restart_after_short_circuit_off.rvms", {82: ["-0"]}),
    ("06_battery_monitor_off.rvms", {0: ["+4"], 64: (300, 0)}),
    ("07_dynamic_current_limiter_on.rvms", {1: ["+12"]}),
    ("08_overruled_by_remote_off.rvms", {1: ["-14"]}),
    ("09_gridcode_other_and_stop_charger_below_off.rvms",
     {81: (17, 1), 86: (51, 0), 128: (0x0011, 0x0101), 191: (0x0012, 0x0101), "129-189": 38}),
    ("10_ups_function_off.rvms", {0: ["+3", "-7"]}),
    ("11_wide_input_frequency_off.rvms", {1: ["-11"]}),
    ("12_charger_off.rvms", {0: ["+6"]}),
    ("13_charger_on_weak_ac_off.rvms", {0: ["-6", "-14"]}),
    ("14_stop_after_excessive_bulk_on_forces_battery_monitor_weak_ac_on.rvms", {0: ["-4", "+14"], 64: (0, 300)}),
    ("15_weak_ac_off.rvms", {0: ["-14"]}),
    ("16_stop_after_excessive_bulk_off.rvms", {0: ["+4"]}),
    ("17_disable_vsense_off.rvms", {60: ["-8"]}),
    ("18_lithium_off.rvms", {60: ["-4"]}),
    ("19_storage_mode_on_adaptive.rvms", {0: ["+11"], 7: (2, 4), 8: (4, 28), 10: (1, 2)}),
    ("20_equalization_on_adaptive_batterysafe.rvms", {0: ["-11"], 1: ["+13"], 10: (2, 3)}),
    ("21_vebus_bms_on.rvms", {1: ["-13"], 9: (2, 1), 10: (3, 1), 60: ["+4", "+7"]}),
    ("22_prioritize_other_sources_on.rvms", {60: ["+9"], 88: (5200, 5502)}),
    ("23_gridcode_other_lom_off.rvms", {128: (0x0101, 0x0201), 190: (0xFFF5, 0xFFF6), 191: (0x0101, 0x0201)}),
    ("24_gridcode_en50549_lom_b.rvms",
     {81: (1, 17), 128: (0x0201, 0x0311), 190: (0xFFF6, 0xFFF5), 191: (0x0201, 0x0312), "129-189": 38}),
    ("25_gridcode_en50549_lom_off.rvms", {128: (0x0311, 0x0411), 190: (0xFFF5, 0xFFF6), 191: (0x0312, 0x0412)}),
    ("30_l1_reset_to_defaults.rvms", None),
    ("31_ground_relay_off.rvms", {0: ["+13"]}),
    ("40_ess_gridcode_vde_ar_n_4105.rvsc", None),
    ("41_ess_external_current_sensor_on.rvsc", {60: ["+6"]}),
]
FLAG_REGISTERS = (0, 1, 60, 82)


def changes(a, b):
    out = {}
    for i in range(129):
        if a[i] != b[i]:
            if i in FLAG_REGISTERS:
                x = a[i] ^ b[i]
                out[i] = [f"{'+' if b[i] >> k & 1 else '-'}{k}" for k in range(16) if x >> k & 1]
            else:
                out[i] = (a[i], b[i])
    n = sum(x != y for x, y in zip(a[129:190], b[129:190]))
    if n:
        out["129-189"] = n
    for i in (190, 191):
        if a[i] != b[i]:
            out[i] = (a[i], b[i])
    return out


def test_each_step_of_the_chain_changes_exactly_these_settings(good_files, contributed):
    """docs/FIELDS.md: the VEConfigure option each flag bit answers to. Every step changes only the L1 unit."""
    prev = None
    for name, expected in CHAIN:
        cur = settings(good_files, contributed, "veconfigure-toggles/" + name)
        if expected is not None:
            assert changes(prev, cur) == expected, name
        if prev is not None and name.endswith(".rvms"):            # the .rvsc steps are System F's single unit
            l2_prev = settings(good_files, contributed, "veconfigure-toggles/" + prev_name, phase_byte=0x04)
            assert settings(good_files, contributed, "veconfigure-toggles/" + name, phase_byte=0x04) == l2_prev, name
        prev, prev_name = cur, name


def test_flags0_bit11_is_storage_mode_not_the_charge_curve(good_files, contributed):
    """docs/FIELDS.md setting 0 bit 11. The step that ticks storage mode sets the bit (with curve 2, Adaptive); the
    next step, equalization with curve 3, clears it. On Systems A to D bit 11 is set exactly when the curve is 3,
    which could not tell the two readings apart (tests/test_gridcode_words.py)."""
    s19 = settings(good_files, contributed, "veconfigure-toggles/19_storage_mode_on_adaptive.rvms")
    s20 = settings(good_files, contributed, "veconfigure-toggles/20_equalization_on_adaptive_batterysafe.rvms")
    assert (s19[0] >> 11 & 1, s19[10]) == (1, 2) and (s20[0] >> 11 & 1, s20[10]) == (0, 3)


def test_every_bit_the_chain_toggles_has_a_confirmed_placement():
    """mk2vsc.ui: a differential export ties a bit to its GUI option, so each bit the chain moves is placed and
    confirmed."""
    toggled = {(sid, int(b[1:])) for _, step in CHAIN if step for sid, bits in step.items()
               if sid in FLAG_REGISTERS for b in bits}
    assert toggled == {(0, 3), (0, 4), (0, 5), (0, 6), (0, 7), (0, 8), (0, 11), (0, 13), (0, 14), (1, 11), (1, 12),
                       (1, 13), (1, 14), (1, 15), (60, 4), (60, 6), (60, 7), (60, 8), (60, 9), (82, 0)}
    for key in toggled - {(0, 7)}:                    # bit 7 is the inverse of bit 3, placed with it (UPS function)
        assert UI_BITS[key].certainty == "confirmed", key


def test_a_reset_to_defaults_leaves_setting_74_at_200_and_returns_65_to_its_default(good_files, contributed):
    """mk2vsc/fields.py settings 65 and 74 (O1LER, mk2vsc-70): step 30 resets the L1 unit to defaults."""
    before = settings(good_files, contributed, "veconfigure-toggles/25_gridcode_en50549_lom_off.rvms")
    after = settings(good_files, contributed, "veconfigure-toggles/30_l1_reset_to_defaults.rvms")
    assert (before[65], before[74], before[81]) == (190, 200, 17)
    assert (after[65], after[74], after[81]) == (170, 200, 0)
