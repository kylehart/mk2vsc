"""
mk2vsc: Victron VEConfigure .rvms files without VEConfigure.

Start here (one file downloaded from VRM > Device list > Remote VEConfigure):

    mk2vsc show     download.rvms                        what is in it, per inverter, in plain labels
                                                         (also reads a .vsc or .vms, read-only)
    mk2vsc edit     download.rvms absorption=56.8 float=54.0
                                                         writes download.edited.rvms; upload THAT through VRM
    mk2vsc verify   download.edited.rvms redownload.rvms  after the upload: did the device take exactly your change?
    mk2vsc check    redownload.rvms --expect absorption=56.8 float=54.0
                                                         values as intended, and equal on both inverters
    mk2vsc diagnose download.rvms                        what is wrong in the settings, with the evidence and a fix to take or leave

More:

    mk2vsc diff      A B                 what differs between any two files, by inverter serial
    mk2vsc history   FILE...             dated change log mined from a folder of old downloads
    mk2vsc census    FILE...             the report to paste into an issue: does the format model hold on your file?
    mk2vsc validate  FILE...             structure and checksums only (sections, assistant programs, grid-code words)
    mk2vsc fields                        the settings table with confidence levels and aliases
    mk2vsc experimental ...              assistant (ESS) injection experiments; read docs/ESS_INJECTION.md first

Nothing here uploads to a device. Field names accept aliases (absorption, float, charge_current, ac_limit,
low_shutdown, vs_entry, vs_return, capacity ...), full names, or VE.Bus setting IDs.
"""
from __future__ import annotations

import argparse
import json
import os
import sys

from . import __version__
from .sections import RvmsFile, RvmsParseError
from .parity import parity_report_bytes
from .units import unit_blocks
from .schema import grid_table_of
from .fields import FIELDS, ALIASES, lookup, CONFIRMED, HIGH
from .writer import WriteRefused, untested_on_hardware, untested_notice
from .diff import diff_files, render as render_diff
from .qualify import Intent, qualify_file, render as render_qual
from .assistants import parse_assistant_area, grid_code_words, grid_pair_problem, program_trailer
from .history import load_snapshots, changes as history_changes, render as render_history
from . import api, vsc


def _fail(msg: str, rc: int = 1) -> int:
    print(msg, file=sys.stderr)
    return rc


def _parse_value(field_name: str, text: str):
    t = text.strip()
    try:
        if t.lower().startswith("0x"):
            return int(t, 16)
        if t.lstrip("-").isdigit():
            return int(t)
        return float(t)
    except ValueError:
        raise ValueError(f"{field_name}: {text!r} is not a number")


def _assignments(items):
    out = {}
    for kv in items:
        if "=" not in kv:
            raise ValueError(f"expected FIELD=VALUE, got {kv!r}")
        k, v = kv.split("=", 1)
        fld = lookup(k)               # KeyError with a helpful message on unknown names
        out[fld.name] = _parse_value(fld.name, v)
    return out


# ----------------------------------------------------------------------------- first-use verbs
def cmd_show(a):
    rc = 0
    for p in a.files:
        try:
            with open(p, "rb") as fh:
                data = fh.read()
            if vsc.kind_of(data) != "rvms":
                if a.json:
                    raise RvmsParseError("--json reads VRM downloads only; run show without it on a .vsc or .vms")
                print(vsc.render(data, p, include_unknown=a.all))
                if len(a.files) > 1:
                    print()
                continue
            cfg = api.load(p)
        except (RvmsParseError, OSError) as e:
            rc = 1
            print(f"{p}: {e}", file=sys.stderr)
            continue
        if a.json:
            from .decode import decode_bytes
            print(json.dumps(decode_bytes(cfg.data, include_unknown=a.all), indent=1, default=str))
        else:
            print(cfg.summary(include_unknown=a.all))
            prep = parity_report_bytes(cfg.data)
            if prep.differences or not prep.comparable:
                print(prep.render())
            if len(a.files) > 1:
                print()
    return rc


def cmd_edit(a):
    try:
        changes = _assignments(a.assignments)
    except (KeyError, ValueError) as e:
        return _fail(f"error: {e}", 2)
    try:
        cfg = api.load(a.file)
    except (RvmsParseError, OSError) as e:
        return _fail(f"{a.file}: {e}")
    try:
        edits = cfg.set_many(changes, serial=a.serial, allow_unverified=a.allow_unverified,
                             allow_out_of_range=a.allow_out_of_range)
        out = cfg.save(a.output, overwrite=a.overwrite)
    except (WriteRefused, KeyError, ValueError) as e:
        return _fail(f"REFUSED: {e}")
    for e in edits:
        d = e.as_dict()
        same = " (unchanged)" if d["old"] == d["new"] else ""
        print(f"  {d['serial']}  {d['field']:28s} {d['old']} -> {d['new']} {d['unit']}{same}")
    print(f"\nwrote {out}")
    print("verified: only those bytes and their section checksums changed; the input file is untouched.\n")
    notice = untested_notice(cfg.untested_on_hardware)
    if notice:
        print(notice + "\n")
    print("Next:")
    print(f"  1. VRM > Device list > Remote VEConfigure > Upload: {os.path.basename(out)}")
    print("  2. Download again from the same page.")
    print(f"  3. mk2vsc verify {out} <the new download>")
    return 0


def cmd_verify(a):
    try:
        ok, text = api.verify(a.prepared, a.redownload)
    except (RvmsParseError, OSError, ValueError) as e:
        return _fail(f"cannot verify: {e}")
    print(text)
    return 0 if ok else 2


def cmd_check(a):
    try:
        expect = _assignments(a.expect or [])
    except (KeyError, ValueError) as e:
        return _fail(f"error: {e}", 2)
    if a.intent:
        try:
            intent = Intent.load(a.intent)
        except (OSError, ValueError) as e:
            return _fail(f"cannot load intent {a.intent}: {e}", 2)
        intent.settings.update(expect)
    else:
        intent = Intent(settings=expect, require_agreement=not a.no_agreement)
    if not intent.settings:
        print("note: no expected values given; checking structure and inverter agreement only "
              "(add --expect field=value ... or --intent file.json)")
    rc = 0
    for p in a.files:
        try:
            ok, res = qualify_file(p, intent)
        except KeyError as e:
            return _fail(f"{p}: {e}", 2)
        print(render_qual(ok, res, p))
        rc |= 0 if ok else 1
    return rc


def cmd_diff(a):
    try:
        d = diff_files(a.a, a.b)
    except (RvmsParseError, OSError, ValueError) as e:
        return _fail(f"cannot diff: {e}")
    print(json.dumps(d.as_dict(), indent=1) if a.json else render_diff(d))
    return 0 if (d.identical or d.only_bookkeeping) else 2


def cmd_diagnose(a):
    """Findings from the settings themselves; optionally a corrected file (through the writer's guards) and the
    manual change sheet for typing the same change into VEConfigure."""
    from .diagnose import diagnose_files, render, apply_fixes, dry_run, intent_for_check, sheet_rows, render_sheet, FixRefused
    try:
        assume = dict(kv.split("=", 1) for kv in (a.assume or []))
        values = _assignments(a.set or [])
    except (KeyError, ValueError) as e:
        return _fail(f"error: {e}", 2)
    rep = diagnose_files(a.files, assume=assume or None)
    wants_edit = a.fix or a.sheet
    if wants_edit:
        if len(a.files) != 1:
            return _fail("--fix and --sheet take exactly one file", 2)
        fr = rep.files[0]
        if fr.status != "ok":
            return _fail(f"{fr.name}: status {fr.status}; {fr.message}", 1)
        fixable = [f.id for f in fr.findings if f.fix and f.fix["kind"] != "gui"]
        if not a.accept:
            return _fail("nothing accepted. Findings are never applied silently: name the ones to take with --accept ID ... "
                         f"(by-file fixes available: {', '.join(fixable) or 'none'})", 2)
        data = fr._ctx.data
        try:
            if a.fix:
                out, intent = apply_fixes(data, fr, accept=a.accept, values=values, copy_from=a.copy_from)
            else:
                intent = dry_run(data, fr, a.accept, values, a.copy_from)   # same guards as --fix; the sheet never asks for a refused value
        except FixRefused as e:
            return _fail(f"REFUSED: {e}", 1)
        rep.intent = intent
        if a.fix:
            root, ext = os.path.splitext(a.files[0])
            out_path = a.output or f"{root}.corrected{ext or '.rvms'}"
            side_path = out_path + ".intent.json"
            for p in (out_path, side_path):
                if os.path.abspath(p) == os.path.abspath(a.files[0]) or (os.path.exists(p) and os.path.samefile(p, a.files[0])):
                    return _fail(f"refusing to write {p}: it is the input file, or a link to it; keep the download as your rollback", 1)
            mode = "wb" if a.overwrite else "xb"
            try:
                with open(out_path, mode) as fh:
                    fh.write(out)
                with open(side_path, mode) as fh:
                    fh.write(json.dumps(intent_for_check(intent, out), indent=1).encode())
            except FileExistsError as e:
                return _fail(f"{e.filename} exists; pass --overwrite or -o", 1)
    if a.json:
        print(json.dumps(rep.as_dict(), indent=1, default=str))
    else:
        print(render(rep))
        if wants_edit:
            print("\nManual change sheet (the same change, typed into VEConfigure):")
            print(render_sheet(sheet_rows(rep.files[0], rep.intent)))
    if a.fix and not a.json:                 # under --json stdout is exactly one report document
        print(f"\nwrote {out_path} and {out_path}.intent.json")
        print("verified: only the intended words and their section checksums changed; the input file is untouched.")
        notice = untested_notice(untested_on_hardware(data))
        if notice:
            print(notice)
        print("Next: upload through VRM > Remote VEConfigure, download again, then")
        print(f"  mk2vsc verify {out_path} <the new download>")
        print(f"  mk2vsc check  <the new download> --intent {out_path}.intent.json")
    return 0 if all(fr.status == "ok" for fr in rep.files) else 1


# ----------------------------------------------------------------------------- tools
def cmd_parity(a):
    """Report inverter parity.

    Exit 2 when the units disagree outside the documented per-unit list, 1 when a file could not be
    read or could not be compared (a not-checked file is never a pass), 0 only when every file was
    compared and agrees.  A mismatch anywhere in the batch wins over a read error, whatever the
    argument order.
    """
    rc = 0
    for p in a.files:
        try:
            data = open(p, "rb").read()
        except OSError as e:
            rc = max(rc, 1)
            print(f"{p}: {e}", file=sys.stderr)
            continue
        rep = parity_report_bytes(data)
        print(f"{p}: {rep.render()}" if len(a.files) > 1 else rep.render())
        if not rep.comparable:
            rc = max(rc, 1)
        elif not rep.ok:
            rc = max(rc, 2)
    return rc


def cmd_validate(a):
    rc = 0
    for p in a.files:
        try:
            with open(p, "rb") as fh:
                data = fh.read()
            kind = vsc.kind_of(data)
            if kind == "vms":
                ok = vsc.parse_vms(data).checksum_ok
                print(f"{'OK ' if ok else 'BAD'} {p}  (.vms, sum of bytes {'0' if ok else 'not 0'} mod 256)")
                rc = rc if ok else 1
                continue
            f = RvmsFile.parse_container(data) if kind == "vsc" else RvmsFile.parse(data)
        except (RvmsParseError, OSError) as e:
            rc = 1
            print(f"BAD {p}: {e}")
            continue
        for name, start, stored, computed, ok in f.checksum_report():
            if not ok or a.verbose:
                print(f"{'OK ' if ok else 'BAD'} {p} {name}@0x{start:x} stored={stored:08x} computed={computed:08x}")
            if not ok:
                rc = 1
        programs_ok = True
        try:
            units = unit_blocks(f) if kind != "vsc" else []
        except RvmsParseError:
            units = []      # the layout is the reader's to refuse elsewhere; validate reports what it can check
        for u in units:
            prog = program_trailer(u.assistant_area)
            if prog and (not prog["ok"] or a.verbose):
                print(f"{'OK ' if prog['ok'] else 'BAD'} {p} {u.serial} assistant program "
                      f"stored={prog['stored']} computed={prog['computed']}")
            if prog and not prog["ok"]:
                programs_ok, rc = False, 1
            problem = grid_pair_problem(grid_code_words(u, grid_table_of(f, u)))
            if problem:
                print(f"BAD {p} {u.serial} {problem}")
                programs_ok, rc = False, 1
        if f.all_checksums_ok and programs_ok:
            what = ".vsc, one unit" if kind == "vsc" else f"{len(f.unit_sections)} inverters"
            print(f"OK  {p}  ({len(f.sections)} sections, {what})")
    return rc


def cmd_fields(a):
    alias_of = {v: k for k, v in ALIASES.items()}
    if a.by_tab:
        return _fields_by_tab(alias_of)
    print(f"{'id':>3} {'offset':>7} {'name':28s} {'alias':16s} {'unit':6s} {'conf':9s} {'label':34s} in VEConfigure")
    for f in FIELDS:
        if f.confidence not in (CONFIRMED, HIGH) and not a.all:
            continue
        where = f.ui.path if f.ui else ""
        print(f"{f.id:3d} +0x{f.offset:03x} {f.name:28s} {alias_of.get(f.name, ''):16s} {f.unit:6s} {f.confidence:9s} {f.label:34s} {where}")
    if not a.all:
        print("(CONFIRMED and HIGH fields only; --all lists every named setting; --by-tab lays them out as VEConfigure does)")
    return 0


def _fields_by_tab(alias_of):
    """The settings laid out as VEConfigure's tabs and groups, with the mk2vsc name to edit each one."""
    from .fields import BY_ID
    from .ui import by_tab, TAB_LABEL, DERIVED, UNPLACED
    by_eprom = {f.eprom: f for f in FIELDS}
    rows = {}                       # tab -> group -> [line]
    for tab, groups in by_tab().items():
        for group, items in groups.items():
            seen_labels = {}
            for key, ui in items:
                if key.startswith("setting "):
                    sid, bit = int(key.split()[1]), int(key.split()[3])
                    how = f"{BY_ID[sid].name} bit {bit}" + (" (ticked = bit clear)" if ui.inverted else "")
                    conf = BY_ID[sid].confidence
                else:
                    f = by_eprom[key]
                    how = f.name + (f"  alias {alias_of[f.name]}" if f.name in alias_of else "")
                    conf = f.confidence
                cert = "" if ui.certainty == "confirmed" else f"  [{ui.certainty} placement]"
                label = ui.label
                if label in seen_labels:            # the same GUI box tied to two bits (Overruled by remote)
                    label = f"{label} (same box; one of two bits)"
                seen_labels[ui.label] = True
                rows.setdefault(tab, {}).setdefault(group, []).append(f"    {label:60s} {how:44s} {conf}{cert}")
    for tab, group, label, formula in DERIVED:
        rows.setdefault(tab, {}).setdefault(group, []).append(f"    {label:60s} computed: {formula}")
    for tab, group, label in UNPLACED:
        rows.setdefault(tab, {}).setdefault(group, []).append(f"    {label:60s} no setting known")
    for tab, _ in TAB_LABEL.items():
        if tab not in rows:
            continue
        print(TAB_LABEL[tab])
        for group, lines in rows[tab].items():
            print(f"  {group}")
            print("\n".join(lines))
    print("\nPlacement observed on VEConfigure 1.33 (talas9/rvsc-tools, MIT) unless marked; 'probable' = name match not yet exercised;"
          "\nunits are what the GUI shows (see docs/FIELDS.md for the stored quantity).")
    return 0


def cmd_history(a):
    snaps, skipped = load_snapshots(a.files)
    chs = history_changes(snaps)
    if a.json:
        print(json.dumps([{"system": c.system, "serial": c.serial, "what": c.what, "old": c.old, "new": c.new,
                           "confidence": c.confidence, "after": c.after.when, "before": c.before.when,
                           "file_after": c.after.path, "file_before": c.before.path} for c in chs], indent=1, default=str))
    else:
        print(render_history(snaps, chs, skipped))
    return 0


def cmd_census(a):
    """The report we ask contributors for: everything needed to judge whether the format model holds on
    a file, without the file itself.  One block per file; safe to paste into an issue."""
    from .census import census_text
    rc = 0
    for p in a.files:
        try:
            data = open(p, "rb").read()
        except OSError as e:
            rc = 1
            print(f"{os.path.basename(p)}: PARSE FAILED: {e}")
            continue
        text, ok = census_text(data, os.path.basename(p))
        print(text)
        rc |= 0 if ok else 1
    if rc == 0 and not a.quiet:
        print("\nTo report: paste this output into a GitHub issue together with what the values SHOULD be "
              "(as VEConfigure or VRM shows them). https://github.com/kylehart/mk2vsc/issues/new/choose")
    return rc


def cmd_assistant(a):
    from .assistant import remove_assistant, reinstall_assistant, AssistantRefused
    if not a.resets_the_vebus:
        return _fail("this file, uploaded, resets the VE.Bus: the inverters stop for the duration and the VRM tunnel is "
                     "unresponsive for about five minutes. Have someone at the switches, then pass --resets-the-vebus.", 2)
    try:
        data = open(a.file, "rb").read()
        out = remove_assistant(data) if a.what == "remove" else reinstall_assistant(data)
        if os.path.exists(a.out) and not a.overwrite:
            return _fail(f"{a.out} exists; pass --overwrite or choose another name")
        with open(a.out, "wb") as fh:
            fh.write(out)
    except (AssistantRefused, RvmsParseError, OSError) as e:
        return _fail(f"REFUSED: {e}")
    print(f"wrote {a.out} ({len(out)} bytes, upload form). Upload it through VRM within minutes: any download taken after")
    print("this file was built makes the device treat it as old (mk2vsc-36). Expect 'Resetting VE.Bus products' and, after a")
    print("few minutes, a fresh download that shows the intended assistant state on every inverter.")
    return 0


def cmd_experimental(a):
    if not a.i_accept_the_risk:
        return _fail("experimental: the graft (installing an assistant on a system that never had one) has never produced a "
                     "running system and has disrupted live systems; for removing or reinstalling an assistant use "
                     "`mk2vsc assistant`. Read docs/ESS_INJECTION.md, then pass --i-accept-the-risk", 2)
    from .experimental import graft, GraftRefused
    try:
        out, checks = graft(open(a.baseline, "rb").read(), open(a.template, "rb").read(),
                            install_state=a.install_state, capacity_ah=a.capacity_ah)
        for k, v in checks.items():
            print(f"  {k}: {v}")
        with open(a.out, "wb") as fh:
            fh.write(out)
        print(f"wrote {a.out} ({len(out)} bytes). EXPERIMENTAL: see docs/ESS_INJECTION.md before uploading.")
        return 0
    except (GraftRefused, RvmsParseError, OSError) as e:
        return _fail(f"REFUSED: {e}")


# ----------------------------------------------------------------------------- parser
def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="mk2vsc", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version", action="version", version=__version__)
    sub = ap.add_subparsers(dest="cmd", metavar="COMMAND")

    s = sub.add_parser("show", help="what is in a file, per inverter, in plain labels")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--all", action="store_true", help="include low-confidence and unknown settings")
    s.add_argument("--json", action="store_true", help="machine-readable output")
    s.set_defaults(fn=cmd_show)

    s = sub.add_parser("edit", help="change settings; writes FILE.edited.rvms (never overwrites the input)")
    s.add_argument("file", metavar="FILE")
    s.add_argument("assignments", nargs="+", metavar="FIELD=VALUE")
    s.add_argument("-o", "--output", help="output path (default: <FILE>.edited.rvms)")
    s.add_argument("--serial", help="edit one inverter only (default: all, as a shared battery needs)")
    s.add_argument("--overwrite", action="store_true", help="allow replacing an existing output file")
    s.add_argument("--allow-unverified", action="store_true", help="edit MEDIUM/LOW/UNKNOWN fields (you are the first to try)")
    s.add_argument("--allow-out-of-range", action="store_true", help="skip the plausibility and float<=absorption checks")
    s.set_defaults(fn=cmd_edit)

    s = sub.add_parser("verify", help="after uploading: does the re-download carry exactly your change?")
    s.add_argument("prepared", metavar="PREPARED")
    s.add_argument("redownload", metavar="REDOWNLOAD")
    s.set_defaults(fn=cmd_verify)

    s = sub.add_parser("check", help="values as intended and equal on every inverter; exit 1 if not")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--expect", nargs="+", metavar="FIELD=VALUE", help="expected values")
    s.add_argument("--intent", help="JSON intent file (advanced; see docs/CHANGE_CONTROL.md)")
    s.add_argument("--no-agreement", action="store_true", help="do not require the inverters to agree")
    s.set_defaults(fn=cmd_check)

    s = sub.add_parser("diagnose", help="what is wrong in the settings: findings with evidence, a fix to take or leave, the change sheet")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.add_argument("--json", action="store_true", help="report_version 1 JSON (docs/DIAGNOSE.md)")
    s.add_argument("--assume", nargs="+", metavar="KEY=VALUE", help="answer a question the file cannot: chemistry=lithium|lead-acid, shared_battery=yes|no, ess_intended=yes|no; a conditional fix is refused until its question is answered")
    s.add_argument("--accept", nargs="+", metavar="ID", help="finding ids whose fixes to take (nothing is applied silently)")
    s.add_argument("--set", nargs="+", metavar="FIELD=VALUE", help="values for fixes that need one (no generic template is offered)")
    s.add_argument("--copy-from", metavar="SERIAL", help="source inverter for a copy fix when the rule cannot choose")
    s.add_argument("--fix", action="store_true", help="write <FILE>.corrected.rvms through the writer's guards, plus .intent.json")
    s.add_argument("--sheet", action="store_true", help="print the manual change sheet for the accepted fixes without writing a file")
    s.add_argument("-o", "--output", help="output path for --fix (default: <FILE>.corrected.rvms)")
    s.add_argument("--overwrite", action="store_true", help="allow replacing an existing output file")
    s.set_defaults(fn=cmd_diagnose)

    s = sub.add_parser("diff", help="what differs between two files, compared by inverter serial")
    s.add_argument("a"); s.add_argument("b"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_diff)

    s = sub.add_parser("history", help="dated change log from a folder of old downloads")
    s.add_argument("files", nargs="+", metavar="FILE"); s.add_argument("--json", action="store_true")
    s.set_defaults(fn=cmd_history)

    s = sub.add_parser("validate", help="structure and checksums only")
    s.add_argument("files", nargs="+", metavar="FILE"); s.add_argument("-v", "--verbose", action="store_true")
    s.set_defaults(fn=cmd_validate)

    s = sub.add_parser("parity", help="do the two inverters of the pair agree where they must?")
    s.add_argument("files", nargs="+", metavar="FILE")
    s.set_defaults(fn=cmd_parity)

    s = sub.add_parser("fields", help="the settings table: names, aliases, confidence")
    s.add_argument("--all", action="store_true", help="include MEDIUM/LOW/UNKNOWN entries")
    s.add_argument("--by-tab", action="store_true", help="lay the settings out as VEConfigure's tabs and groups")
    s.set_defaults(fn=cmd_fields)

    s = sub.add_parser("census", help="the self-check report to paste into an issue: structure, schema, inverters, key values")
    s.add_argument("files", nargs="+", metavar="FILE"); s.add_argument("-q", "--quiet", action="store_true", help="omit the reporting hint")
    s.set_defaults(fn=cmd_census)

    s = sub.add_parser("assistant", help="remove the assistant, or reinstall it from an earlier download (docs/ASSISTANTS.md)")
    ss = s.add_subparsers(dest="what", required=True)
    for what, hlp in (("remove", "upload-form file that removes the assistant from every inverter"),
                      ("reinstall", "upload-form file that reinstalls the assistant carried by an earlier download of the same system")):
        p = ss.add_parser(what, help=hlp)
        p.add_argument("file", help="remove: a fresh device download; reinstall: the earlier device download of the same system that carries the assistant")
        p.add_argument("-o", "--out", required=True)
        p.add_argument("--overwrite", action="store_true")
        p.add_argument("--resets-the-vebus", action="store_true", help="acknowledge that uploading the result resets the VE.Bus")
        p.set_defaults(fn=cmd_assistant)
    x = sub.add_parser("experimental", help="assistant-injection experiments (docs/ESS_INJECTION.md)")
    xs = x.add_subparsers(dest="what", required=True)
    g = xs.add_parser("graft"); g.add_argument("baseline"); g.add_argument("template"); g.add_argument("out")
    g.add_argument("--install-state", action="store_true"); g.add_argument("--capacity-ah", type=int, default=None)
    g.add_argument("--i-accept-the-risk", action="store_true"); g.set_defaults(fn=cmd_experimental)
    return ap


def main(argv=None):
    ap = build_parser()
    a = ap.parse_args(argv)
    if not getattr(a, "fn", None):
        ap.print_help()
        return 0
    return a.fn(a)


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
