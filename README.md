# mk2vsc

[![tests](https://github.com/kylehart/mk2vsc/actions/workflows/test.yml/badge.svg)](https://github.com/kylehart/mk2vsc/actions/workflows/test.yml) [![PyPI](https://img.shields.io/pypi/v/mk2vsc.svg)](https://pypi.org/project/mk2vsc/) [![license](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

An open-source tool to read, validate, decode, diff, edit and verify Victron VEConfigure `.rvsc` and `.rvms`
configuration files (the files VRM Remote VEConfigure downloads and uploads for MultiPlus and Quattro
inverter/chargers, single-unit and multi-unit) on macOS, Linux or Windows, without VEConfigure. Zero dependencies, Python 3.9+. Includes the file format as we
understand it, the per-section checksum, the settings table with Victron's names, and what the
`mk2vsc-36`, `mk2vsc-47` and `mk2vsc-49` upload errors mean. Documentation: https://kylehart.github.io/mk2vsc/

## The problem

Victron MultiPlus and Quattro inverter/chargers are configured with VEConfigure and VE.Bus System
Configurator. Those tools run only on Windows. VictronConnect is replacing them but does not support
assistants (ESS, AC PV and the rest), so anyone maintaining a real installation still needs a Windows
machine or a virtual machine. The configuration itself travels as a small binary file: `.rvsc` for a
single unit, `.rvms` for parallel and multi-phase systems, downloaded and uploaded through VRM's Remote
VEConfigure. A Victron Community thread titled "RVSC File Format Specification" asked Victron to publish
the format so people could write their own editors; it received no answer. When we started (June 2026) we
found no open-source parser, specification or editor for these files. Two have since appeared (see Related
projects below): a viewer for the single-unit `.rvsc` format, and a Go port of the VE.Bus tools whose file reader
builds on this one. Where they overlap with this project, they agree with it.

We operate four two-inverter systems and needed to change charge voltages and Virtual Switch
thresholds on them remotely, repeatably, and with a record of what changed. This repository is what we
built to do that, together with everything we learned about the file along the way.

## What this is

* A zero-dependency Python 3.9+ library and a CLI (`mk2vsc`) that:
  * parses the file's section structure and verifies every integrity checksum,
  * decodes the per-inverter settings array into labelled values with a confidence level per field,
  * compares two files by inverter serial and tells you whether they differ only in bookkeeping,
  * edits settings in place, self-verifies that nothing else changed, and never changes file length,
  * qualifies a file against the values you intended before you upload and after you re-download,
  * mines a library of archived downloads into a dated, per-inverter change log (`mk2vsc history`).
* A corpus of 129 real configuration files with a manifest (92 from our own four systems, 37 contributed from
  six others), 18 contributed `.vsc` and `.vms` files, three synthetic single-unit and three-phase files, and a test suite that checks every
  documented claim against the corpus (1045 tests).
* A written account of the format as we understand it, and of what we do not understand.

## What this is not

* It does not upload anything. You upload through VRM, exactly as before.
* It does not install an assistant on a system that never had one. On a split-phase pair it can remove an
  assistant and reinstall one from an earlier download of the same system (`mk2vsc assistant`, docs/ASSISTANTS.md);
  the graft for a first-time install stays under `mk2vsc.experimental`, gated and unproven.
* It does not set a grid code or handle the dealer password: the writer refuses the grid-code settings, and only
  the gated `mk2vsc experimental graft` writes any of them (docs/SAFETY.md).
* It is not affiliated with or endorsed by Victron Energy.

## Status and confidence

| Capability | Status | Evidence |
|---|---|---|
| Section grammar and integrity checksum | Proven | Validates on every section of the 125 well-formed fixture files (and of each part of the refused firmware-update download); edited files accepted by the device on 4 systems |
| Settings array = VE.Bus setting IDs at +0x59 + 2n | High | Reference IDs reproduce the installed values on Systems A to D: 120 V output on all 178 blocks, a 50.0 A limit on the 172 that are not zeroed or stub-installed, and 95 % or 98 % SoC on each of those with a battery capacity set (85 %, the schema default, on the 19 without); setting 5 lies inside its schema range on all 252 blocks of the 125 well-formed fixtures |
| Field table (192 entries) | Partial | every ID carries VEConfigure's identifier; 96 settings and bits placed on VEConfigure's tabs (`mk2vsc fields --by-tab`); decode confidence 4 CONFIRMED, 68 HIGH, 10 MEDIUM, 11 LOW, 99 UNKNOWN (reserved and grid-code slots) |
| Guarded writer (`mk2vsc edit`) | Proven live | Absorption, float and Virtual Switch thresholds written and read back on 4 systems, July to August 2026 |
| By-serial diff (`mk2vsc diff`) | Proven | Consecutive downloads, including a pair whose blocks swapped position, classify as bookkeeping only |
| Checker (`mk2vsc check`) | Proven | Reproduces the incident that motivated it (a rollback that reverted a charge-voltage fix) |
| Assistant area | Read; remove and reinstall | Record structure, stub signature and program checksum recognised (`validate` fails a stale checksum); record bodies not understood. `mk2vsc assistant remove` and `reinstall` removed and re-installed ESS on one live system (2026-09-04), re-downloads matching byte for byte apart from bookkeeping |
| Upload-form (GUI export) files | Read only | Detected and decoded; the writer refuses them |
| First-time ESS install (`mk2vsc experimental graft`) | Experimental, never ran | Grafts of another system's records stored but never started; the upload-form transform they rely on is now proven by `mk2vsc assistant` |

The confidence vocabulary (CONFIRMED, HIGH, MEDIUM, LOW, UNKNOWN) is defined in `mk2vsc/fields.py` and
docs/FIELDS.md. The writer edits CONFIRMED and HIGH fields; anything lower needs an explicit override.

## Install

```
pip install mk2vsc
```

Or from source, with the fixture corpus and tests:

```
git clone https://github.com/kylehart/mk2vsc.git && cd mk2vsc
python3 -m venv .venv && .venv/bin/pip install -e ".[test]"
.venv/bin/pytest          # 1045 tests against the fixture corpus
```

## Quickstart: one download, one change

Download the file from VRM (Device list, Remote VEConfigure, Download). Then:

```
mk2vsc show download.rvms
```
```
download.rvms: 5055 bytes, 2 inverter(s), form=device, checksums OK
  HQ0000A0001: firmware 2729560, phase L1, unit 0, saved 2026-07-20T18:41:28+00:00, assistant: no assistant
    alignment OK (+0x059, 138/138 in range)
  HQ0000A0002: firmware 2729560, phase L2 (split-phase), unit 1, saved 2026-07-20T18:41:36+00:00, assistant: no assistant
    alignment OK (+0x059, 138/138 in range)
  Charger
    absorption_V                 UBatAbsorption                               56 V          57.6 V   <- inverters differ
    float_V                      UBatFloat                                    54 V          55.2 V   <- inverters differ
    charge_current_A             IBatBulk                                     35 A            35 A
    charge_characteristic        Charge characteristic                      1 enum          3 enum   <- inverters differ
    ...
```

Change what needs changing. The output is written next to the input; the input is never touched:

```
mk2vsc edit download.rvms absorption=56.8 float=54.0
```
```
  HQ0000A0002  absorption_V   57.6 -> 56.8 V
  HQ0000A0001  absorption_V   56.0 -> 56.8 V
  HQ0000A0002  float_V        55.2 -> 54.0 V
  HQ0000A0001  float_V        54.0 -> 54.0 V (unchanged)

wrote download.edited.rvms
verified: only those bytes and their section checksums changed; the input file is untouched.

Next:
  1. VRM > Device list > Remote VEConfigure > Upload: download.edited.rvms
  2. Download again from the same page.
  3. mk2vsc verify download.edited.rvms <the new download>
```

After the upload, prove the device took exactly your change and nothing else, and that the values are
what you intended on both inverters:

```
mk2vsc verify download.edited.rvms redownload.rvms
mk2vsc check  redownload.rvms --expect absorption=56.8 float=54.0
```

That is the whole loop. `show`, `edit`, `verify`, `check`; plus `diagnose` (below), `diff` for any two files,
`history` for a folder of old downloads, `validate`, `fields`, and `experimental` (read docs/ESS_INJECTION.md first).
Field names take aliases (`absorption`, `float`, `charge_current`, `ac_limit`, `low_shutdown`,
`vs_entry`, `vs_return`, `capacity`), full names from `mk2vsc fields`, or VE.Bus setting IDs.

## Diagnose: what is wrong, with the evidence

```
mk2vsc diagnose download.rvms
```
```
download.rvms: status ok; 2 inverter(s) HQ0000A0001, HQ0000A0002; 48 V system; chemistry lithium (flag:HQ0000A0001)
  [DEGRADES] D1 Lead-acid factory profile on a lithium bank  (HQ0000A0002; decode HIGH, evidence device-confirmed)
      HQ0000A0002: flags2 = 0x0000 bitmask: LithiumBattery flag clear
      HQ0000A0002: absorption_V = 57.6 V (schema 48 to 64, default 57.6): at the lead-acid schema default
      HQ0000A0002: charge_characteristic = 3 enum (schema 1 to 3, default 3): curve 3 = adaptive + BatterySafe
      ...
      fix: copy absorption_V, float_V, charge_characteristic from HQ0000A0001 to HQ0000A0002; set the LithiumBattery flag
```

Nothing is applied silently. Name the findings to take, and the corrected file is built through the same
guards as `edit`, next to the input, with a manual change sheet for typing the same change into VEConfigure:

```
mk2vsc diagnose download.rvms --fix --accept D1:HQ0000A0002
```

A fix that needs a value the file cannot supply asks for it (`--set absorption=56.8 float=54.0 ...`); no
generic chemistry template is offered. `--json` is the `report_version` 1 contract. The rules, their evidence
and their corpus hit counts are in docs/DIAGNOSE.md.

From Python, the same loop:

```python
import mk2vsc

cfg = mk2vsc.load("download.rvms")
print(cfg["HQ0000A0001"]["absorption"])        # 56.0
cfg.set("absorption", 56.8)                      # every inverter
cfg.set("float", 54.0)
path = cfg.save()                                # download.edited.rvms
# upload through VRM, download again, then:
ok, report = mk2vsc.verify(path, "redownload.rvms")
ok, results = mk2vsc.load("redownload.rvms").check(absorption=56.8, float=54.0)
```

## When you run a fleet: the change-control loop

Uploading a file replaces the whole configuration of every inverter in the system. These five steps
are how we make that safe; docs/CHANGE_CONTROL.md explains each one and the incident behind it.

1. Download a fresh file from VRM (Remote VEConfigure) into `00_baseline/`. Never start from an
   archived copy: old files carry old values, and archived files have been refused with mk2vsc-36 (docs/ERRORS.md).
2. `mk2vsc edit` the baseline into `01_prepared/`, then `mk2vsc check` it against the values you intend
   (on the command line, or an intent file that lives outside the file under test).
3. Upload `01_prepared/` through VRM.
4. Download again into `02_downloaded/`.
5. `mk2vsc verify` prepared against downloaded and `mk2vsc check` the download. "Success" in the upload dialog is not the same as "the settings are right".

## Corpus and tests

The `fixtures/` directory holds 92 unique files from 4 split-phase MultiPlus systems (8 inverters,
firmware 2729560, format version 1.33) collected between June and September 2026, including device
downloads, GUI exports, files our tools produced, and three deliberately broken files kept as negative
controls; 37 downloads and VEConfigure exports from six other systems and 18 `.vsc` and `.vms` files, all
contributed in mk2vsc-70 (docs/FIXTURES.md); and three synthetic files built from those blocks for the single-unit `.rvsc` and the three- and
six-unit three-phase shapes (`fixtures/synthetic/`). `fixtures/manifest.json` records each file's hash,
origin, state and inverters. The tests in `tests/` check structure, checksums, byte-exact round trips, every
documented field claim, the writer, the diff, the qualifier and the CLI against that corpus. Files we may not
publish are run through `tools/validate_dir.py`, which prints aggregate counts only; the latest table is in
docs/QA.md. docs/QA.md also describes how to verify the same things on your own system before trusting the
tool with it.

## Documentation

| File | Contents |
|---|---|
| docs/FORMAT.md | The file format as we understand it: sections, checksum, unit block layout, device vs upload form, assistant area |
| docs/FIELDS.md | The settings table: every field's offset, label, scale, confidence, presumed purpose and evidence |
| docs/CHANGE_CONTROL.md | The baseline / prepared / downloaded pattern, the rules, and the incidents that produced them |
| docs/DIAGNOSE.md | The diagnose rules, their evidence class and corpus hits, the report_version 1 contract, fixes and the change sheet |
| docs/WORKFLOW.md | Working with VRM Remote VEConfigure, and what still needs the Windows GUI |
| docs/SAFETY.md | Responsible use, the proven-safe surface, recovery, first-use protocol |
| docs/QA.md | How to decide whether to trust this: the test suite, the corpus, and a verify-it-yourself recipe |
| docs/ASSISTANTS.md | What we know and do not know about ESS and other assistants in the file |
| docs/ERRORS.md | What mk2vsc-36, mk2vsc-47, mk2vsc-49, Error 1303 and the VE.Bus errors mean |
| docs/HISTORY.md | How this came to be, in order, including the things we got wrong |
| docs/ESS_INJECTION.md | The ESS-by-file experiment in full: what a GUI install writes, every attempt, hypotheses, the next test |
| docs/FIXTURES.md | What every file in the corpus is |
| docs/PRACTICES.md | How the project is run: public record, evidence rules, safety rules, AI-assistance disclosure |

## Limits and unknowns

* Covered: configuration files of VE.Bus inverter/chargers behind a GX device, single-unit (`.rvsc`) and
  multi-unit (`.rvms`: parallel, split-phase, three-phase), as VRM Remote VEConfigure downloads them and as
  Venus OS 3.60+ writes them to `/data/conf/` for its VE.Bus backup (same file, same GX program). Every
  Observed claim is tested on the corpus: our own four split-phase pairs (firmware 2729560, format 1.33)
  and six systems contributed in mk2vsc-70 (two-phase, single-unit, three-phase of three and six units, a
  Quattro split-phase pair; 230 V and 120 V; format 1.30 and 1.33). Files from other systems that we may not publish (single
  units, a parallel pair, three-phase systems of three and six units; firmware families 19, 20, 26 and 27;
  format versions 1.30 to 1.33; 12 V and 48 V; 120 V and 230 V) parse, validate and round-trip with the same
  code. All align; one holds a value outside its schema range, which `census` names. The aggregate table is in docs/QA.md and the per-topology byte patterns in docs/FORMAT.md.
  No live upload of an edited single-unit or three-phase file has been made.
* Read only: VEConfigure's local `.vsc` save and VE.Bus System Configurator's `.vms` (`mk2vsc show`,
  `validate`, `census`; docs/FORMAT.md 6), checked on one 12 V MultiPlus and the System Configurator's demo
  units. No command edits them.
* Not covered: VictronConnect settings files (`.vsc`, any product), VE.Bus Quick Configure files, and
  installations configured only over an MK3 cable with no GX. There is no sample and no specification for
  any of those here.
* A file whose `BareSettingInfo` or `BareSettingData` payload is shorter than the layout we read (another
  firmware or tool build) is refused as `SectionTooShort`, naming the section and the byte counts
  (docs/ERRORS.md); every file seen so far carries the 192-record schema.
* 110 of the 192 settings are decoded at LOW or UNKNOWN confidence, most of them the grid-code parameter block
  (129 to 189) and slots VEConfigure itself leaves undefined. docs/FIELDS.md lists what each value looks like even
  where we cannot say what it does.
* The assistant record bodies, the bytes after the schema records in BareSettingInfo and parts of the block header
  are not understood. docs/FORMAT.md keeps an explicit Observed / Inferred / Unknown list.
* Installing an assistant on a system that never had one has not been done by file. Removal and
  reinstall from the system's own earlier download have (docs/ASSISTANTS.md section 8), and so has an edited
  copy of a system's own ESS program, built outside this repository (docs/ASSISTANTS.md section 4).

## How to help

Run it on your own system and report what it says:

```
pip install mk2vsc
mk2vsc census <your download>.rvms
```

Open a "Census report" issue with the output and what the values should be according to VEConfigure or
VRM. That is the contribution: it tests every claim here on hardware we do not have, and a disagreement
is a finding. A pair of downloads with one setting changed between them (and which) names a field. See
CONTRIBUTING.md, and docs/donate.md if you can send a file.

## License and responsible use

MIT, see LICENSE. This tool is for people who are already responsible for, and authorized to
configure, the systems they apply it to. It produces files; the decision to upload one, and the
consequences on a live battery system, remain yours. Read docs/SAFETY.md first.

## How this project is run

Every change goes through a public pull request, every open question is a labelled issue, and every
format claim is tied to a test on real files. The project is developed with AI assistance, disclosed
in commits and in docs/PRACTICES.md.

## Related projects

What this project took from each of them, and where it landed, is in [ACKNOWLEDGEMENTS.md](ACKNOWLEDGEMENTS.md).

* [talas9/rvsc-tools](https://github.com/talas9/rvsc-tools) (July 2026): a read-only viewer and format
  specification for single-unit `.rvsc` files, with VEConfigure's internal setting identifiers extracted
  from the application binary. It decoded the same settings schema independently; we adopted its
  identifier table (MIT) for the `VEConfigure identifier` column in docs/FIELDS.md. It does not cover
  multi-unit `.rvms`, assistants, or editing. It reports no checksum on `.rvsc`; every real single-unit file
  we have run (System F's three in the corpus and six outside the repository, docs/QA.md) carries the same
  per-section word sum as `.rvms`.
* [xcellsior/ve-bus-programming](https://github.com/xcellsior/ve-bus-programming): the same settings
  over an MK3 cable, live, on Linux.
* [bolchisb/openveconfig](https://github.com/bolchisb/openveconfig) (October 2026): an open-source Go port of
  VEConfigure, VE.Bus Quick Configure, System Configurator and VEFlash that talks to units over an MK2/MK3 cable,
  with a desktop app. Its `.rvsc`/`.rvms` reader adapts this project's grammar, checksum and block offsets. It
  reverse-engineered VEConfigure itself, and its readings of the grid-info table, setting 191 and the unit-block
  header are cited here where the corpus confirms them. Its own README calls it early development, and no write
  feature has been recorded on hardware.

## Acknowledgements

* Victron's public document "Interfacing with VE.Bus products, MK2 Protocol 3.14" names settings 0 to 65,
  every flag bit, and the setting-info record that turned out to be the `BareSettingInfo` section.
* github.com/xcellsior/ve-bus-programming documented the VE.Bus setting IDs and scales over the MK2/MK3
  protocol before we found the Victron document; it is what led us to the setting-ID mapping.
* The Victron Community threads on `.rvsc`/`.rvms` files, Remote VEConfigure and the "switch as group"
  error saved us time and confirmed the demand for this work.
