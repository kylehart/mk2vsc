import collections

from mk2vsc.sections import RvmsFile
from mk2vsc.units import unit_blocks
from mk2vsc.assistants import parse_assistant_area


def test_bare_blocks_have_the_empty_header(good_files):
    """free + body is 2816 on every block of Systems A to H, 4096 on the System I Quattro (docs/ASSISTANTS.md 1)."""
    budgets = collections.defaultdict(set)
    for name, data in good_files.items():
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            if not u.has_assistant_flag:
                assert a["kind"] in ("none", "container"), (name, u.serial, a)
                if "free" in a:
                    budgets[name.split("/")[0] == "system_i"].add(a["free_plus_used"])
    assert budgets == {False: {2816}, True: {4096}}, budgets


def test_free_space_counter_on_stub_blocks(good_files, manifest):
    by_file = {e["file"]: e for e in manifest["entries"]}
    for name, data in good_files.items():
        if by_file[name]["state"] != "stub":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            assert a["records"][0]["length"] == 64 and a["free_plus_used"] == 2816, (name, a)


def test_every_block_of_an_ess_download_carries_one_record(good_files, manifest):
    """On every system, split-phase, two-phase, single-unit and three-phase alike: one record per block, never a stub."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    systems = set()
    for name, data in good_files.items():
        e = by_file[name]
        if e["origin"] != "download" or e["state"] != "ess":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            assert a["kind"] == "records" and not a["stub"] and len(a["records"]) == 1, (name, u.serial, a)
        systems.add(name.split("/")[0])
    assert systems >= {"system_a", "system_b", "system_c", "system_d", "system_e", "system_f", "system_g", "system_h"}


def test_systems_a_to_d_ess_downloads_have_704_and_1152_byte_records(home_files, manifest):
    """On Systems A to D every device download of a GUI-authored ESS install carries exactly two records,
    one 704 B and one 1152 B (one per inverter). Other systems carry other lengths (docs/ASSISTANTS.md 2)."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    seen = 0
    for name, data in home_files.items():
        e = by_file[name]
        if e["origin"] != "download" or e["state"] != "ess":
            continue
        lengths = []
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            assert a["kind"] == "records" and not a["stub"], (name, u.serial, a)
            lengths += [r["length"] for r in a["records"]]
        assert sorted(lengths) == [704, 1152], (name, lengths)
        seen += 1
    assert seen >= 5


def test_record_bodies_are_the_same_template_across_systems_a_to_d(home_files, manifest):
    """On Systems A to D the 1152-byte body is byte-identical; the 704-byte body differs only in one flag byte.
    The System E and System G records of the same lengths have other bodies (docs/ASSISTANTS.md 2)."""
    by_file = {e["file"]: e for e in manifest["entries"]}
    bodies = collections.defaultdict(set)
    for name, data in home_files.items():
        e = by_file[name]
        if e["origin"] != "download" or e["state"] != "ess":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            for r in parse_assistant_area(u)["records"]:
                bodies[r["length"]].add(r["body_sha8"])
    assert len(bodies[1152]) == 1, bodies
    assert len(bodies[704]) <= 2, bodies


def test_stub_signature_detected(good_files, manifest):
    by_file = {e["file"]: e for e in manifest["entries"]}
    n = 0
    for name, data in good_files.items():
        if by_file[name]["state"] != "stub":
            continue
        for u in unit_blocks(RvmsFile.parse(data)):
            a = parse_assistant_area(u)
            assert a["kind"] == "stub" and u.has_assistant_flag, (name, a)
            n += 1
    assert n == 6, "three stub downloads x two inverters"


def test_record_length_beyond_area_is_reported_as_malformed(good_files):
    """A hand-built 2026-07-20 file carries a record length that exceeds the area."""
    name = "system_c/system_c_2026-07-20_prepared_half-ess_deviceform_4.rvms"
    kinds = [parse_assistant_area(u)["kind"] for u in unit_blocks(RvmsFile.parse(good_files[name]))]
    assert "malformed" in kinds, kinds


def _records(good_files, name):
    """(unit serial, record length, body, tail) for each block, in file order."""
    out = []
    for u in unit_blocks(RvmsFile.parse(good_files["system_" + name])):
        area = u.assistant_area
        n = int.from_bytes(area[:2], "little")
        out.append((u.serial, n, area[2:2 + n], area[2 + n:]))
    return out


def test_records_on_the_contributed_systems(good_files):
    """docs/ASSISTANTS.md 2: what the record is depends on the system (mk2vsc-70 files)."""
    a = {n: body for _, n, body, _ in _records(good_files, "a/system_a_2026-09-03_download_ess_deviceform_1.rvms")}

    def against_a(recs):
        return [(n, sum(x != y for x, y in zip(body, a[n]))) for _, n, body, _ in recs]

    def _after_word(tail):
        i = tail.index(b"\x0e\x00")
        return tail[i + 6: i + 10]

    a_tail = {n: _after_word(tail) for _, n, _, tail in _records(good_files, "a/system_a_2026-09-03_download_ess_deviceform_1.rvms")}

    def tail_word(recs):
        return {tail[tail.index(b"\x0e\x00") + 2: tail.index(b"\x0e\x00") + 4].hex() for *_, tail in recs}

    for e in ("e/system_e_2026-08-14_download_ess_deviceform_1.rvms", "e/system_e_2026-11-17_download_ess_deviceform_1.rvms"):
        recs = _records(good_files, e)
        assert sorted(against_a(recs)) == [(704, 2), (1152, 2)] and tail_word(recs) == {"8e01"}
        assert sorted((n, sum(x != y for x, y in zip(_after_word(tail), a_tail[n]))) for _, n, _, tail in recs) == \
               [(704, 2), (1152, 1)]
    g = _records(good_files, "g/system_g_2026-11-18_download_ess_deviceform_1.rvms")
    assert against_a(g) == [(1152, 923), (704, 503), (704, 503)] and tail_word(g) == {"9001"}
    h = _records(good_files, "h/system_h_2026-07-11_download_ess_deviceform_1.rvms")
    assert [(s[-3:], n, len(t)) for s, n, _, t in h] == [("006", 168, 18), ("007", 53, 18), ("005", 934, 18),
                                                         ("004", 53, 18), ("008", 168, 18), ("009", 53, 18)]
    assert tail_word(h) == {"8d01"}
    (_, n, dev, tail), = _records(good_files, "f/system_f_2026-11-17_download_ess_deviceform_1.rvsc")
    assert n == 1088 and len(tail) == 72 and tail_word([(0, 0, 0, tail)]) == {"8e01"}
    for k in (1, 2):
        (_, m, gui, _), = _records(good_files, f"f/system_f_2026-11-17_gui-export_ess_uploadform_{k}.rvsc")
        assert m == 1082 and dev == gui + b"\xff" * 6
