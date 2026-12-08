"""The VEConfigure files O1LER contributed in mk2vsc-70 (Systems E and F): a chain of exports in which each file
changes one option on the L1 unit, named by the option the contributor changed. Consecutive files are a
fixture pair: the bytes say which settings changed, the file name says which VEConfigure option did it.
The names are the contributor's account of their own VEConfigure session; the diffs are checked here."""
import pytest

from mk2vsc.sections import RvmsFile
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
