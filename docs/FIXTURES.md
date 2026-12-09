---
title: "The fixture corpus"
description: "129 real .rvms and .rvsc files from ten systems (92 from our own four, 37 contributed in mk2vsc-70), 18 contributed .vsc and .vms files, what each is, the negative controls, and the three synthetic single-unit and three-phase files."
---

# The fixture corpus

`fixtures/` holds 129 real configuration files, plus three synthetic files built from them (below):

* 92 `.rvms` files: every distinct file we collected while operating four inverter systems between June and
  September 2026 (duplicates by SHA-256 were dropped);
* 37 `.rvms` and `.rvsc` files a contributor attached publicly to mk2vsc-70 in November 2026, from six other
  systems.

Every corpus test in `tests/` runs against the real files except the malformed and refused ones listed under
"Negative controls", and `fixtures/manifest.json` records what each one is.

It also holds 18 files that are not VRM downloads, attached to mk2vsc-70 by the same contributor: twelve
VEConfigure settings files (`.vsc`) and six VE.Bus System Configurator files (`.vms`), as Systems K and L (below).
The download readers refuse them, and `mk2vsc/vsc.py` reads them, read-only; tests/test_vsc.py runs on them and
the corpus tests do not.

## Where the files come from

### Systems A to D: our own

Four two-inverter, split-phase MultiPlus systems, each with its own battery. They are referred to
as System A to D throughout this repository; the letters are public aliases, not the systems' names.
Inverter serials in the files are pseudonyms of the same shape as real ones (`HQ0000A0001` = System A,
first inverter): the 11 serial bytes in each block were replaced and the section checksums recomputed;
every other byte is as downloaded. The three negative controls (below) keep their broken checksums and pointers.

| system | inverters |
|---|---|
| System A | HQ0000A0001, HQ0000A0002 |
| System B | HQ0000B0001, HQ0000B0002 |
| System C | HQ0000C0001, HQ0000C0002 |
| System D | HQ0000D0001, HQ0000D0002 |

All eight inverters run firmware 2729560 (shown as "v560" in VRM) and every file from them carries format
version 1.33 in its `Mk2vscInfo` section. Tests that state a fact about these four systems rather than about
the format use the `home_files` fixture.

### Systems E to J: contributed in mk2vsc-70

The contributor replaced each serial with `HQ00ANONnnn` (same length; one unit keeps its number across files)
and recomputed the section checksums; nothing else was changed, and the files here are byte for byte the
public attachments. We did not rename the serials again. The manifest's `contributed` key gives each file's
original path in the attachment. What each system is comes from the contributor's description and is not
something the bytes alone establish; the firmware, format version and block shape are read from the files.

| system | inverters | what the files show | firmware | format |
|---|---|---|---|---|
| System E | HQ00ANON001, HQ00ANON002 | two MultiPlus units, 230 V: two device downloads (two-phase at 240° and at 120°), and 28 VEConfigure exports of a chain that changes one option per file on the L1 unit | 2673556 | 1.33 |
| System F | HQ00ANON003 | one MultiPlus-II with ESS, as `.rvsc`: a device download and two VEConfigure exports (grid code VDE-AR-N 4105, then the external current sensor turned on) | 2601560 | 1.33 |
| System G | HQ00ANON010 to 012 | three-phase, one unit per phase, ESS; the units' grid-code counters differ; a second `BareSettingInfo` after the first block | 2623570 (first schema 2698570) | 1.33 |
| System H | HQ00ANON004 to 009 | three-phase, two units per phase, ESS | 2627560 | 1.33 |
| System I | HQ00ANON013, HQ00ANON014 | Quattro, split-phase, the shorter block header (docs/FORMAT.md 3.1) | 2053459 | 1.30 |
| System J | HQ00ANON015 | one unit; a VRM download made during a firmware update: two configurations in one file, refused by the reader (below) | 2671508, then 2671556 (each part's schema) | 1.32 |

### Systems K and L: `.vsc` and `.vms` files, contributed in mk2vsc-70

These files carry no serial. They are byte for byte the public attachments, renamed with the system's prefix; the
manifest's `contributed` key gives each one's original path. The contributor attached 19; one `.vsc` was
byte-identical to another and is kept once (its manifest entry says which).

| system | files | what they are | firmware | format |
|---|---|---|---|---|
| System K | 3 `.vsc` | one MultiPlus 12/800 saved by VEConfigure (`saved_by_veconfigure`), and two copies the contributor edited by hand to see which copy of the settings VEConfigure loads: `test_a` (setting 4 in the settings array) and `test_b` (key 4 in the `DatafileSection`, check byte not updated; docs/FORMAT.md 6.1) | 2661556 | 1.33 |
| System L | 6 `.vms`, 9 `.vsc` | VE.Bus System Configurator with demo units: split-phase sets in fixed, floating and floating-with-return mode, an unlinked split-phase `.vms`, and three-phase sets in fixed and floating mode, each `.vms` with the `.vsc` of its units | 0 (demo units) | 1.12 |

## Classification

Each file name encodes four facts, all derived from the bytes rather than from where the file was
found:

**origin**

* `download`: a device download through VRM Remote VEConfigure. This is what the device holds.
* `gui-export`: a file written by VEConfigure / VE.Bus System Configurator for upload. On System C these
  are the installer's GUI exports; on Systems E and F, the contributor's. They are the only files in the
  corpus authored by Victron's own tool.
* `prepared`: a file our tools produced. Some were uploaded (and the corresponding download follows
  them in the manifest), some were never uploaded, and a few are known-defective early attempts
  kept precisely because they were rejected.
* `experiment`: one file with deliberately stale checksums, kept as a negative control.
* `synthetic`: built from corpus blocks by `tools/gen_synthetic_fixtures.py` (see "Synthetic files").

**state**

* `bare`: no assistant on either inverter (flag byte f4/f5, empty assistant area).
* `half-ess`: an assistant record on one inverter only. System C ran like this for weeks after a
  one-inverter install, which is how we learned it matters.
* `ess`: assistant records on both inverters.
* `stub`: both blocks carry the empty 64-byte container that VEConfigure writes after accepting a
  transplanted assistant and discarding it. A download in this state is the signature of a failed
  by-file install.

**form**

* `deviceform`: ten zero bytes at block offset +0x45. All device downloads are this form.
* `uploadform`: the 16-byte blob VEConfigure inserts at +0x45 followed by four zeros, which shifts
  every later offset by ten bytes. GUI exports are this form; so are six of our prepared files: five early
  files that imitated it, and the 2026-09-04 System D removal that `mk2vsc assistant` writes in this form.

**date** is the newest save timestamp found inside the file (block offset +0x4f, unix time, UTC),
so it is the day the device or the GUI last saved the configuration, not the day the file was
copied. The 2026-09-02 post-service download therefore appears as `2026-09-03` because the save
happened after midnight UTC.

The original file names were dropped. VRM names downloads after the installation's portal ID, which
identifies a specific VRM site and has no place in a public corpus. The manifest keeps the SHA-256 of
each file so a copy found elsewhere can still be matched.

## Negative controls

Three files are malformed on purpose and are listed in `KNOWN_BAD` in `tests/conftest.py`. The tests
assert that they fail, and how:

| file | defect | what it taught us |
|---|---|---|
| system_a/system_a_2026-06-18_experiment_bare_deviceform_1.rvms | both unit checksums left stale after editing two bytes | the device checks the trailer; an edited file needs the checksum recomputed |
| system_a/system_a_2026-07-21_prepared_ess_uploadform_1.rvms | an upload-form block from another system grafted into a device-form file; the pointer chain is broken | forms cannot be mixed; block offsets shift by ten after +0x45 |
| system_c/system_c_2026-07-20_prepared_ess_deviceform_1.rvms | the last section's pointer lands inside the file | rejected by the device as mk2vsc-49; the pointer must equal the file length |

Keep them. A parser that accepts these is wrong.

One file is well formed but is not one configuration, and is listed in `REFUSED` in `tests/conftest.py`. The
tests assert that the reader refuses it by name, and that each of its parts, cut at its own header, parses and
validates on its own:

| file | shape | refused as |
|---|---|---|
| system_j/system_j_2026-02-06_download_ess_deviceform_1.rvms | two complete configurations one after the other, each with its own magic header; a VRM download made during a firmware update | `ConcatenatedConfigurations` (docs/ERRORS.md) |

## Synthetic files

`fixtures/synthetic/` holds three files that are not device downloads. They are built from System A blocks
by `tools/gen_synthetic_fixtures.py` with the same section code the writer uses, and a test checks that the
files on disk are what the generator produces. They exist so that the single-unit and three-phase code paths
have a fixture in the repository; the evidence for those shapes is the real files of Systems F, G and H and the
files run outside the repository (docs/QA.md, docs/FORMAT.md 3.1.1). The manifest marks them `origin: synthetic` with a `source` key, and the
corpus claim tests exclude them.

| file | what it is |
|---|---|
| synthetic/system_a_2026-07-20_synthetic_bare_deviceform_1.rvsc | the byte prefix of `system_a_2026-07-20_download_bare_deviceform_1.rvms` up to its second block: one `BareSettingData` (HQ0000A0001). Nothing was rewritten; a section's pointer is the start of the next section, so the first block's pointer already equals its own end. Flag byte `f4` as downloaded; real single-unit files carry `f0`/`e0` |
| synthetic/system_a_2026-09-03_synthetic_ess_deviceform_1.rvms | the HQ0000A0001 ESS block of `system_a_2026-09-03_download_ess_deviceform_1.rvms` cloned three times, serials HQ0000A0003 to A0005, phase byte +0x35 = `00`/`04`/`08`, unit index +0x37 = 0..2, flags `e8`/`e9`/`ea`; pointers and checksums rebuilt. Every block carries the same 1152-byte record, so it says nothing about assistants on three-phase systems |
| synthetic/system_a_2026-09-03_synthetic_ess_deviceform_2.rvms | the same with six clones (HQ0000A0003 to A0008, two per phase, unit index 0..5) |

Serials HQ0000A0003 to HQ0000A0008 exist only in these files.

## Files worth reading

* **The first live proof.** `system_d/system_d_2026-07-20_download_bare_deviceform_1.rvms` is
  the baseline, `system_d_2026-07-20_prepared_bare_deviceform_1.rvms` is the file we produced with
  float raised from 54.0 V to 54.1 V on both inverters, and the later `download_bare_deviceform_*`
  files of the same day are what the device sent back after the upload. `mk2vsc diff` between the
  prepared file and the re-download shows only bookkeeping bytes.
* **The swapped-order pair.** `system_b/system_b_2026-07-24_download_bare_deviceform_2.rvms` and
  `system_b_2026-07-24_download_bare_deviceform_3.rvms` are consecutive downloads of the same
  unchanged system in which the two inverter blocks exchanged positions. A positional byte diff shows
  dozens of differences; compared by serial there are six bookkeeping bytes per block. This is why
  every tool in the repository matches blocks by serial.
* **The stub downloads.** `system_b/system_b_2026-07-24_download_stub_deviceform_1.rvms` and
  `system_a/system_a_2026-08-12_download_stub_deviceform_{1,2}.rvms` show what the device holds after it
  accepted a transplanted assistant: flags flipped to e4/e5, a 64-byte empty container on each
  inverter, and our payload gone. docs/ASSISTANTS.md tells the story.
* **The installer's GUI exports.** `system_c/system_c_2026-07-13_gui-export_half-ess_uploadform_1.rvms`
  is a VEConfigure export with the ESS assistant on one inverter only (the first, defective attempt);
  `system_c_2026-07-21_gui-export_ess_uploadform_1.rvms` is the corrected export with the assistant on
  both. They are the only upload-form files of Systems A to D not made by us, and `system_c_2026-07-24_download_ess_deviceform_1.rvms`
  is the device's own download after the second one was applied: the same settings, the same
  assistant records in padded form, zeros at +0x45.
* **The older-build layout.** `system_b/system_b_2026-06-08_download_bare_deviceform_{1,2}.rvms` were written
  by an older tool build. Their assistant area is 15 bytes instead of 9 (a six-byte empty container)
  and a few header settings differ. They are the only files of that shape we have.
* **The post-service download.** `system_a/system_a_2026-09-03_download_ess_deviceform_1.rvms` is System A
  after the installer's GUI session of 2026-09-02: ESS records on both inverters (704 and 1152
  bytes), absorption corrected to 56.8 V on both, and the first System A file to pass our qualifier.

## Regenerating the table

`examples/gen_fixture_table.py` prints the table below from the manifest. Re-run it after adding a
fixture and paste the output here.

| file | bytes | state | form | origin | inverters (block length, flag) |
|---|---:|---|---|---|---|
| synthetic/system_a_2026-07-20_synthetic_bare_deviceform_1.rvsc | 4571 | bare | deviceform | synthetic | HQ0000A0001 (482, f4) |
| synthetic/system_a_2026-09-03_synthetic_ess_deviceform_1.rvms | 9202 | ess | deviceform | synthetic | HQ0000A0003 (1705, e8), HQ0000A0004 (1705, e9), HQ0000A0005 (1703, ea) |
| synthetic/system_a_2026-09-03_synthetic_ess_deviceform_2.rvms | 14317 | ess | deviceform | synthetic | HQ0000A0003 (1705, e8), HQ0000A0004 (1705, e9), HQ0000A0005 (1705, ea), HQ0000A0006 (1705, e8), HQ0000A0007 (1705, e9), HQ0000A0008 (1703, ea) |
| system_a/system_a_2026-06-18_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000A0002 (484, f5), HQ0000A0001 (482, f4) |
| system_a/system_a_2026-06-18_experiment_bare_deviceform_1.rvms | 5055 | bare | deviceform | experiment | HQ0000A0002 (484, f5), HQ0000A0001 (482, f4) |
| system_a/system_a_2026-06-19_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-07-13_prepared_half-ess_uploadform_1.rvms | 6182 | half-ess | uploadform | prepared | HQ0000A0001 (484, f4), HQ0000A0002 (1609, e4) |
| system_a/system_a_2026-07-13_prepared_half-ess_uploadform_2.rvms | 6182 | half-ess | uploadform | prepared | HQ0000B0001 (484, f5), HQ0000B0002 (1609, e4) |
| system_a/system_a_2026-07-20_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-07-20_download_bare_deviceform_2.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-07-20_download_bare_deviceform_3.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-07-20_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-07-21_prepared_ess_uploadform_1.rvms | 6877 | ess | uploadform | prepared | HQ0000A0002 (1177, e5), HQ0000A0001 (1611, e4) |
| system_a/system_a_2026-08-12_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000A0002 (484, f5), HQ0000A0001 (482, f4) |
| system_a/system_a_2026-08-12_download_bare_deviceform_2.rvms | 5055 | bare | deviceform | download | HQ0000A0002 (484, f5), HQ0000A0001 (482, f4) |
| system_a/system_a_2026-08-12_download_bare_deviceform_3.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-08-12_download_bare_deviceform_4.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-08-12_download_stub_deviceform_1.rvms | 5183 | stub | deviceform | download | HQ0000A0002 (548, e5), HQ0000A0001 (546, e4) |
| system_a/system_a_2026-08-12_download_stub_deviceform_2.rvms | 5183 | stub | deviceform | download | HQ0000A0001 (548, e4), HQ0000A0002 (546, e5) |
| system_a/system_a_2026-08-12_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_a/system_a_2026-08-12_prepared_ess_deviceform_2.rvms | 7049 | ess | deviceform | prepared | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-12_prepared_ess_deviceform_3.rvms | 7049 | ess | deviceform | prepared | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_a/system_a_2026-08-13_download_ess_deviceform_2.rvms | 7049 | ess | deviceform | download | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_a/system_a_2026-08-13_download_ess_deviceform_3.rvms | 7049 | ess | deviceform | download | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_download_ess_deviceform_4.rvms | 7049 | ess | deviceform | download | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_a/system_a_2026-08-13_download_ess_deviceform_5.rvms | 7049 | ess | deviceform | download | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_download_ess_deviceform_6.rvms | 7049 | ess | deviceform | download | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_download_ess_deviceform_7.rvms | 7049 | ess | deviceform | download | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_a/system_a_2026-08-13_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-08-13_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_prepared_ess_deviceform_2.rvms | 7049 | ess | deviceform | prepared | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-13_prepared_ess_uploadform_1.rvms | 6877 | ess | uploadform | prepared | HQ0000A0001 (1611, e4), HQ0000A0002 (1177, e5) |
| system_a/system_a_2026-08-14_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000A0001 (1705, e4), HQ0000A0002 (1255, e5) |
| system_a/system_a_2026-08-14_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-08-14_prepared_bare_deviceform_2.rvms | 5055 | bare | deviceform | prepared | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-08-19_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000A0001 (484, f4), HQ0000A0002 (482, f5) |
| system_a/system_a_2026-09-03_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000A0002 (1257, e5), HQ0000A0001 (1703, e4) |
| system_b/system_b_2026-06-08_download_bare_deviceform_1.rvms | 5067 | bare | deviceform | download | HQ0000B0002 (490, f4), HQ0000B0001 (488, f5) |
| system_b/system_b_2026-06-08_download_bare_deviceform_2.rvms | 5067 | bare | deviceform | download | HQ0000B0002 (490, f4), HQ0000B0001 (488, f5) |
| system_b/system_b_2026-06-18_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-20_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-20_download_bare_deviceform_2.rvms | 5055 | bare | deviceform | download | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-20_download_bare_deviceform_3.rvms | 5055 | bare | deviceform | download | HQ0000B0002 (484, f4), HQ0000B0001 (482, f5) |
| system_b/system_b_2026-07-20_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-20_prepared_half-ess_deviceform_1.rvms | 7497 | half-ess | deviceform | prepared | HQ0000B0002 (1705, e4), HQ0000B0001 (1703, e4) |
| system_b/system_b_2026-07-21_prepared_ess_uploadform_1.rvms | 6877 | ess | uploadform | prepared | HQ0000B0001 (1179, e5), HQ0000B0002 (1609, e4) |
| system_b/system_b_2026-07-24_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-24_download_bare_deviceform_2.rvms | 5055 | bare | deviceform | download | HQ0000B0001 (484, f5), HQ0000B0002 (482, f4) |
| system_b/system_b_2026-07-24_download_bare_deviceform_3.rvms | 5055 | bare | deviceform | download | HQ0000B0002 (484, f4), HQ0000B0001 (482, f5) |
| system_b/system_b_2026-07-24_download_stub_deviceform_1.rvms | 5183 | stub | deviceform | download | HQ0000B0001 (548, e5), HQ0000B0002 (546, e4) |
| system_b/system_b_2026-07-24_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000B0001 (1257, e5), HQ0000B0002 (1703, e4) |
| system_b/system_b_2026-07-24_prepared_ess_deviceform_2.rvms | 7049 | ess | deviceform | prepared | HQ0000B0001 (1257, e5), HQ0000B0002 (1703, e4) |
| system_b/system_b_2026-08-12_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000B0002 (1705, e4), HQ0000B0001 (1255, e5) |
| system_b/system_b_2026-09-04_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000B0002 (1705, e4), HQ0000B0001 (1255, e5) |
| system_b/system_b_2026-09-04_download_ess_deviceform_2.rvms | 7049 | ess | deviceform | download | HQ0000B0002 (1705, e4), HQ0000B0001 (1255, e5) |
| system_b/system_b_2026-09-04_download_ess_deviceform_3.rvms | 7049 | ess | deviceform | download | HQ0000B0001 (1257, e5), HQ0000B0002 (1703, e4) |
| system_b/system_b_2026-09-04_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000B0002 (1705, e4), HQ0000B0001 (1255, e5) |
| system_c/system_c_2026-06-18_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000C0001 (484, f4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-06-23_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000C0002 (484, f5), HQ0000C0001 (482, f4) |
| system_c/system_c_2026-07-13_gui-export_half-ess_uploadform_1.rvms | 6182 | half-ess | uploadform | gui-export | HQ0000C0002 (484, f5), HQ0000C0001 (1609, e4) |
| system_c/system_c_2026-07-17_download_half-ess_deviceform_1.rvms | 6276 | half-ess | deviceform | download | HQ0000C0002 (484, f5), HQ0000C0001 (1703, e4) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_1.rvms | 6276 | half-ess | deviceform | download | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_2.rvms | 6276 | half-ess | deviceform | download | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_3.rvms | 6276 | half-ess | deviceform | download | HQ0000C0002 (484, f5), HQ0000C0001 (1703, e4) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_4.rvms | 6276 | half-ess | deviceform | download | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_5.rvms | 6276 | half-ess | deviceform | download | HQ0000C0002 (484, f5), HQ0000C0001 (1703, e4) |
| system_c/system_c_2026-07-20_download_half-ess_deviceform_6.rvms | 6276 | half-ess | deviceform | download | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_prepared_ess_deviceform_1.rvms | 7495 | ess | deviceform | prepared | HQ0000C0002 (1703, e4), HQ0000C0001 (1703, e4) |
| system_c/system_c_2026-07-20_prepared_half-ess_deviceform_1.rvms | 6276 | half-ess | deviceform | prepared | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_prepared_half-ess_deviceform_2.rvms | 6276 | half-ess | deviceform | prepared | HQ0000C0001 (1705, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-20_prepared_half-ess_deviceform_3.rvms | 7497 | half-ess | deviceform | prepared | HQ0000C0002 (1705, e4), HQ0000C0001 (1703, e4) |
| system_c/system_c_2026-07-20_prepared_half-ess_deviceform_4.rvms | 5055 | half-ess | deviceform | prepared | HQ0000C0001 (484, e4), HQ0000C0002 (482, f5) |
| system_c/system_c_2026-07-21_gui-export_ess_uploadform_1.rvms | 6877 | ess | uploadform | gui-export | HQ0000C0001 (1611, e4), HQ0000C0002 (1177, e5) |
| system_c/system_c_2026-07-24_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000C0002 (1257, e5), HQ0000C0001 (1703, e4) |
| system_d/system_d_2026-06-18_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0002 (484, f4), HQ0000D0001 (482, f5) |
| system_d/system_d_2026-07-20_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-07-20_download_bare_deviceform_2.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-07-20_download_bare_deviceform_3.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-07-20_download_bare_deviceform_4.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-07-20_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-07-23_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0002 (484, f4), HQ0000D0001 (482, f5) |
| system_d/system_d_2026-07-23_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000D0002 (484, f4), HQ0000D0001 (482, f5) |
| system_d/system_d_2026-08-12_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-08-12_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000D0001 (1257, e5), HQ0000D0002 (1703, e4) |
| system_d/system_d_2026-08-13_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0002 (484, f4), HQ0000D0001 (482, f5) |
| system_d/system_d_2026-08-13_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000D0001 (1257, e5), HQ0000D0002 (1703, e4) |
| system_d/system_d_2026-08-13_prepared_ess_deviceform_1.rvms | 7049 | ess | deviceform | prepared | HQ0000D0002 (1705, e4), HQ0000D0001 (1255, e5) |
| system_d/system_d_2026-08-14_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000D0001 (1257, e5), HQ0000D0002 (1703, e4) |
| system_d/system_d_2026-08-14_prepared_bare_deviceform_1.rvms | 5055 | bare | deviceform | prepared | HQ0000D0002 (484, f4), HQ0000D0001 (482, f5) |
| system_d/system_d_2026-08-14_prepared_bare_deviceform_2.rvms | 5055 | bare | deviceform | prepared | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-09-04_download_bare_deviceform_1.rvms | 5055 | bare | deviceform | download | HQ0000D0001 (484, f5), HQ0000D0002 (482, f4) |
| system_d/system_d_2026-09-04_download_ess_deviceform_1.rvms | 7049 | ess | deviceform | download | HQ0000D0002 (1705, e4), HQ0000D0001 (1255, e5) |
| system_d/system_d_2026-09-04_download_ess_deviceform_2.rvms | 7049 | ess | deviceform | download | HQ0000D0001 (1257, e5), HQ0000D0002 (1703, e4) |
| system_d/system_d_2026-09-04_prepared_bare_uploadform_1.rvms | 5079 | bare | uploadform | prepared | HQ0000D0002 (496, f4), HQ0000D0001 (494, f5) |
| system_e/system_e_2026-08-14_download_ess_deviceform_1.rvms | 7018 | ess | deviceform | download | HQ00ANON001 (1257, e5), HQ00ANON002 (1703, e4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_1.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_10.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_11.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_12.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_13.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_14.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_15.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_16.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_17.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_18.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_19.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_2.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_20.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_21.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_22.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_23.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_24.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_25.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_26.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_27.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_28.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_3.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_4.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_5.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_6.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_7.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_8.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-08-14_gui-export_bare_uploadform_9.rvms | 5050 | bare | uploadform | gui-export | HQ00ANON001 (494, f5), HQ00ANON002 (498, f4) |
| system_e/system_e_2026-11-17_download_ess_deviceform_1.rvms | 7018 | ess | deviceform | download | HQ00ANON001 (1257, e5), HQ00ANON002 (1703, e4) |
| system_f/system_f_2026-11-17_download_ess_deviceform_1.rvsc | 5728 | ess | deviceform | download | HQ00ANON003 (1639, e0) |
| system_f/system_f_2026-11-17_gui-export_ess_uploadform_1.rvsc | 5678 | ess | uploadform | gui-export | HQ00ANON003 (1589, e0) |
| system_f/system_f_2026-11-17_gui-export_ess_uploadform_2.rvsc | 5678 | ess | uploadform | gui-export | HQ00ANON003 (1589, e0) |
| system_g/system_g_2026-11-18_download_ess_deviceform_1.rvms | 12332 | ess | deviceform | download | HQ00ANON011 (1705, e8), HQ00ANON010 (1257, e9), HQ00ANON012 (1255, ea) |
| system_h/system_h_2026-07-11_download_ess_deviceform_1.rvms | 8510 | ess | deviceform | download | HQ00ANON006 (667, ea), HQ00ANON007 (552, ea), HQ00ANON005 (1433, e8), HQ00ANON004 (552, e8), HQ00ANON008 (667, e9), HQ00ANON009 (550, e9) |
| system_i/system_i_2026-11-15_download_bare_deviceform_1.rvms | 3259 | bare | deviceform | download | HQ00ANON013 (482, 55), HQ00ANON014 (480, 54) |
| system_j/system_j_2026-02-06_download_ess_deviceform_1.rvms | 10076 | ess | deviceform | download | HQ00ANON015 (1639, e0), HQ00ANON015 (546, e0) |
| system_k/system_k_saved_by_veconfigure.vsc | 5954 |  | vsc | veconfigure-save | no serial; one unit |
| system_k/system_k_test_a_settings_array_25A.vsc | 5954 |  | vsc | experiment | no serial; one unit |
| system_k/system_k_test_b_datafilesection_20A.vsc | 5954 |  | vsc | experiment | no serial; one unit |
| system_l/system_l_3phase_fixed.vms | 206 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_3phase_fixed_unit1.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_3phase_fixed_unit2.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_3phase_fixed_unit3.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_3phase_floating.vms | 206 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_3phase_floating_unit2.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_3phase_floating_unit3.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_split_fixed.vms | 152 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_split_floating.vms | 152 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_split_floating_with_return.vms | 152 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_split_unconfigured.vms | 152 |  | vms | system-configurator | no serial; the system's layout, no settings |
| system_l/system_l_split_unit1_l1.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_split_unit2_fixed.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_split_unit2_floating.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
| system_l/system_l_split_unit2_floating_with_return.vsc | 6078 |  | vsc | system-configurator | no serial; one unit |
