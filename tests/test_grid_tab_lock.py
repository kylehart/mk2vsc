"""The settings VEConfigure locks on its Grid tab while a named grid code is selected (fields.GRID_TAB_LOCKED,
docs/SAFETY.md; O1LER, mk2vsc-70): the writer refuses them on a block whose setting 81 is above 1, and only there."""
import glob
import os

import pytest

from mk2vsc.fields import GRID_TAB_LOCKED, fitted
from mk2vsc.schema import schema_of
from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks
from mk2vsc.writer import WriteRefused, set_settings
from tests.conftest import FIXTURES

CODED = {  # device downloads whose blocks carry a named grid code
    "system_e/system_e_2026-11-17_download_ess_deviceform_1.rvms": 17,
    "system_f/system_f_2026-11-17_download_ess_deviceform_1.rvsc": 17,
    "system_g/system_g_2026-11-18_download_ess_deviceform_1.rvms": 5,
}
HOME = sorted(p for d in "abcd" for p in glob.glob(os.path.join(FIXTURES, f"system_{d}", "*download*deviceform*.rvms")))


def _read(name):
    with open(os.path.join(FIXTURES, name), "rb") as fh:
        return fh.read()


def _current(data, sid):
    """The first block's value, decoded with the file's own schema (setting 46 is +200 on the 230 V units)."""
    f = RvmsFile.parse(data)
    return fitted(schema_of(f))[sid].decode(unit_blocks(f)[0].setting(sid))


def test_the_locked_set_is_the_grid_tab():
    assert GRID_TAB_LOCKED == {5, 44, 45, 46, 47, 62}


@pytest.mark.parametrize("name", sorted(CODED))
@pytest.mark.parametrize("sid", sorted(GRID_TAB_LOCKED))
def test_refused_on_a_block_with_a_named_grid_code(name, sid):
    data = _read(name)
    assert {u.setting(81) for u in unit_blocks(RvmsFile.parse(data))} == {CODED[name]}
    with pytest.raises(WriteRefused, match=r"locked in VEConfigure while a named grid code is selected"):
        set_settings(data, [(None, sid, _current(data, sid))], allow_out_of_range=True)
    with pytest.raises(WriteRefused, match=r"locked in VEConfigure"):      # before the value is even encoded
        set_settings(data, [(None, sid, 10 ** 9)], allow_out_of_range=True)


@pytest.mark.parametrize("name", sorted(CODED))
def test_a_setting_outside_the_grid_tab_is_still_edited(name):
    data = _read(name)
    new, edits = set_settings(data, [(None, "charge_current_A", _current(data, 4) - 1)])
    assert edits and new != data


def test_systems_a_to_d_carry_no_named_grid_code_and_keep_every_grid_tab_setting_editable():
    for p in HOME:
        data = open(p, "rb").read()
        assert {u.setting(81) for u in unit_blocks(RvmsFile.parse(data))} <= {0, 1}, p
    data = open(HOME[0], "rb").read()
    for sid in sorted(GRID_TAB_LOCKED):
        set_settings(data, [(None, sid, _current(data, sid))], allow_out_of_range=True)   # no refusal
