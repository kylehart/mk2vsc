"""The assistant program checksum: the four bytes after a record's id trailer (docs/ASSISTANTS.md sections 1 and 4).

The claim: on every record in the corpus the stored checksum is the complement word sum ``program_checksum``
computes, in device form and in the GUI's compact upload form alike, for every assistant id seen (0x018e, 0x0190,
0x018d).  The one exception is the 2026-07-20 System C download taken after the removal attempt that ended in
VE.Bus error 6: from byte 3 on, its record body differs from the downloads before and after it in 1085 of 1152 bytes.  ``validate`` and the qualifier fail a file whose checksum is stale.
"""
import struct

from mk2vsc.assistants import program_checksum, program_trailer, parse_assistant_area
from mk2vsc.cli import main
from mk2vsc.qualify import Intent, qualify_bytes
from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks

ERROR_6_DOWNLOAD = "system_c/system_c_2026-07-20_download_half-ess_deviceform_4.rvms"
ESS_DOWNLOAD = "system_b/system_b_2026-08-12_download_ess_deviceform_1.rvms"
# the byte grafts of another system's records that were stored and never started (docs/ASSISTANTS.md 4, outcome D),
# and what they were built from
GRAFTS = [
    "system_a/system_a_2026-08-13_prepared_ess_deviceform_1.rvms",
    "system_a/system_a_2026-08-13_prepared_ess_deviceform_2.rvms",
    "system_a/system_a_2026-08-13_prepared_ess_uploadform_1.rvms",
    "system_a/system_a_2026-08-13_download_ess_deviceform_7.rvms",
    "system_d/system_d_2026-08-13_prepared_ess_deviceform_1.rvms",
    "system_d/system_d_2026-08-13_download_ess_deviceform_1.rvms",
]


def _programs(data):
    return [(u.serial, program_trailer(u.assistant_area)) for u in unit_blocks(RvmsFile.parse(data))]


def test_the_checksum_holds_on_every_record_but_the_error_6_download(good_files):
    seen, ids, forms = 0, set(), set()
    for name, data in good_files.items():
        for serial, prog in _programs(data):
            if prog is None:
                continue
            seen += 1
            ids.update(prog["ids"])
            if name == ERROR_6_DOWNLOAD:
                assert not prog["ok"], (name, serial, prog)
                continue
            assert prog["ok"], (name, serial, prog)
            forms.add("uploadform" if "uploadform" in name else "deviceform")
    assert seen >= 90 and {0x018E, 0x0190, 0x018D} <= ids and forms == {"deviceform", "uploadform"}, (seen, ids, forms)


def test_the_grafts_that_never_started_carried_a_correct_checksum(good_files):
    """A stale checksum does not explain outcome D: the grafted records were copied with their own checksums."""
    for name in GRAFTS:
        progs = [p for _, p in _programs(good_files[name])]
        assert progs and all(p and p["ok"] for p in progs), (name, progs)


def test_parse_assistant_area_reports_the_checksum(good_files):
    ok = [parse_assistant_area(u) for u in unit_blocks(RvmsFile.parse(good_files[ESS_DOWNLOAD]))]
    assert all(a["program"]["ok"] and a["program"]["ids"] == [0x018E] for a in ok), ok
    bad = [parse_assistant_area(u) for u in unit_blocks(RvmsFile.parse(good_files[ERROR_6_DOWNLOAD]))]
    assert any("program checksum STALE" in a["summary"] for a in bad), [a["summary"] for a in bad]


def _edit_one_record_byte(data):
    """Change one byte inside the 1152-byte record (an ESS table point) and recompute the section checksums only."""
    u = next(u for u in unit_blocks(RvmsFile.parse(data)) if struct.unpack_from("<H", u.assistant_area, 0)[0] == 1152)
    body = bytes(u.assistant_area[2:2 + 1152])
    at = data.index(body) + 688
    edited = bytearray(data)
    edited[at] ^= 0x01
    return RvmsFile.parse(bytes(edited)).fixed().to_bytes(), u.serial


def test_validate_and_check_fail_a_stale_program_checksum(good_files, tmp_path, capsys):
    stale, serial = _edit_one_record_byte(good_files[ESS_DOWNLOAD])
    assert RvmsFile.parse(stale).all_checksums_ok, "section checksums are recomputed; only the program checksum is stale"
    p = tmp_path / "stale.rvms"
    p.write_bytes(stale)
    assert main(["validate", str(p)]) == 1
    assert f"BAD {p} {serial} assistant program" in capsys.readouterr().out
    ok, results = qualify_bytes(stale, Intent(settings={}))
    assert not ok and any(r == "FAIL" and "program checksum stale" in m for r, m in results), results

    # with the checksum the function computes written in, the same edit validates again
    prog = next(pr for s, pr in _programs(stale) if s == serial)
    f = bytearray(stale)
    at = f.index(bytes.fromhex(prog["stored"]), stale.index(b"\x0e\x00\x8e\x01\x15\x00"))
    f[at:at + 4] = bytes.fromhex(prog["computed"])
    fixed = RvmsFile.parse(bytes(f)).fixed().to_bytes()
    p.write_bytes(fixed)
    assert main(["validate", str(p)]) == 0
    assert all(pr["ok"] for _, pr in _programs(fixed) if pr)


def test_program_checksum_matches_a_hand_computed_case():
    """A two-word stream: body 01 00 00 00 (no padding), trailer 0e 00 8e 01 15 00 padded to ff ff 0e 00 8e 01 15 00."""
    words = [0x00000001, 0x000EFFFF, 0x0015018E]
    expect = struct.pack("<I", -(sum(words) + len(words) + 1) & 0xFFFFFFFF)
    assert program_checksum(b"\x01\x00\x00\x00", [0x018E]) == expect


def test_reinstall_refuses_a_source_with_a_stale_program_checksum(good_files):
    import pytest
    from mk2vsc.assistant import AssistantRefused, reinstall_assistant
    stale, serial = _edit_one_record_byte(good_files[ESS_DOWNLOAD])
    with pytest.raises(AssistantRefused, match=f"{serial}: the assistant program checksum is stale"):
        reinstall_assistant(stale)
    reinstall_assistant(good_files[ESS_DOWNLOAD])      # the unedited source still goes through
