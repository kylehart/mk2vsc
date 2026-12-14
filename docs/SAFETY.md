---
title: "Safety and responsible use"
description: "What is proven, what is not, the guards in the writer, and how to recover."
---

# Safety and responsible use

## Who this is for

People who are already responsible for configuring the Victron systems they work on: owners,
installers, technicians, and integrators who today do this job in VEConfigure. The toolkit gives
that person a scriptable, diffable, reviewable way to make the same settings edits. It does not
give anyone access they did not have. Every file still travels through Victron's authenticated
Remote VEConfigure path on VRM, with the same account and permissions as before.

The library never uploads. It has no network code. It reads a file, writes a file, and tells you
what it changed.

## The proven-safe surface

What we have done repeatedly on live systems without incident:

- Length-preserving edits to u16 values in the settings array, on a device-form download taken
  minutes earlier, with every section checksum recomputed. This is exactly and only what `mk2vsc edit`
  does.
- Fields at CONFIRMED or HIGH confidence (docs/FIELDS.md). CONFIRMED fields (absorption, float, the
  two Virtual Switch DC thresholds) have been written by this toolchain, uploaded, and read back.
  HIGH fields are read correctly on every block we hold but have not been written by us.
- Both inverters of a pair edited together for anything that must match on a shared battery. The
  writer edits every inverter by default; use `--serial` only when you mean a per-inverter value.
- `mk2vsc diagnose --fix` builds its corrected file through exactly these guards, plus one more: it writes
  only the findings named with `--accept`, never a default. A value the file cannot supply is yours to
  enter; the tool proposes no chemistry numbers of its own. The change sheet it prints is the same change
  for VEConfigure, so declining the file costs nothing but typing. Bit-level writes touch one qualified
  flag bit (the LithiumBattery bit); docs/DIAGNOSE.md says what qualifies a bit.

In-range settings edits did not reset the VE.Bus or interrupt loads on any of our uploads. Two settings-only files
did: one carrying a register above the device's own range (System D, 2026-09-04: the device dropped that register,
wrote the rest and reset the bus; issue #47), and one that changed only grid-code word 191 (System A, the same day;
see the grid-code section). `mk2vsc edit` refuses a value outside the device's range unless you pass
`--allow-out-of-range`.

All of those uploads were to split-phase pairs of 48 V, 120 V MultiPlus units on firmware 2729560, in files of
format 1.33. The writer also edits files from other systems once every guard passes, because the change is the
same u16 write with recomputed checksums on every layout mk2vsc reads, and it verifies the byte diff the same way.
No such file has been uploaded. `mk2vsc edit`, `mk2vsc diagnose --fix` and `Config.untested_on_hardware` say so,
naming how the file differs (topology, firmware, format version, battery voltage, AC voltage). Treat such an edit
as a first test: upload only where you can restore the system, and verify the re-download.

## Assistant changes: what works, what is unproven, what has broken live systems

Removing an assistant, and reinstalling one from an earlier download of the same system, work by file
(`mk2vsc assistant`). Both produce upload-form files, and uploading one resets the VE.Bus: the inverters
stop for the duration, the tunnel is unresponsive for about five minutes afterwards, GX-based monitoring
shows the site disconnected and stale inverter states, and the dialog can end in an error although the
device completed. None of that is specific to this toolkit: an assistant change saved from VEConfigure's
GUI and uploaded through VRM behaves the same way. Do it only with someone able to power-cycle the
inverters, the battery well charged and the reinstall file ready before the removal.

An edited copy of a system's own ESS program has been installed by file. An upload-form file of each system's fresh
download, with the dynamic cut-off curve inside the program lowered and the program checksum recomputed, was stored
and run on all four of Systems A to D (2026-10-25 and 2026-11-02), and a planned outage on System A then stopped on
the lowered curve. The first such file, on System C on 2026-10-24, kept the old checksum: the device stored it byte
for byte, the inverters restarted into VE.Bus error 6, and the output was dark for about 14 minutes until the
unmodified program was reinstalled. `mk2vsc validate`, `mk2vsc check` and `mk2vsc assistant reinstall` fail a stale
program checksum. mk2vsc does not edit assistant programs; those files were built outside this repository
(docs/ASSISTANTS.md sections 1 and 4).

Installing an assistant on a system that never had one (a graft of another system's records) is
unproven, and the attempts produced: clean rejection before write (harmless); accepted then a 64-byte
stub written and the payload discarded; accepted, install started, failed at the grid-code step with
VE.Bus error 10 for about 17 minutes; accepted and stored byte-perfectly with the inverters never
starting. Those grafts carried correct program checksums, so the checksum does not explain them. A device-form removal attempt left a corrupt assistant program (VE.Bus error 6): device form
is a settings write and cannot remove an assistant. docs/ASSISTANTS.md has the evidence table. The
settings writer refuses to change block length, and the qualifier fails any file that carries the stub.

Fields below HIGH confidence. `mk2vsc edit` refuses them unless you pass
`--allow-unverified`. If you do, you are the first person to test that offset on hardware:
do it on a system you can watch, one field at a time, with the baseline ready.

Upload-form files. The GUI's export form has a different layout after +0x45. The writer refuses
upload-form input; edit a device download instead.

## Charge-voltage edits touch a real battery

Absorption and float are the first thing most people want to change and the one edit that can
damage hardware. Before writing them:

- Take the values from the battery manufacturer's specification for your chemistry and module
  count, not from another site's file.
- Know whether a CAN-bus BMS with DVCC is active. If it is, the BMS charge-voltage limit overrides
  the file's values while the link is up, and the file's values are the fallback when it is not.
  That fallback is exactly when a wrong value bites.
- Keep the baseline. Rollback is uploading `00_baseline/`.
- Check the re-download on both inverters. A mismatch between the two inverters on a shared battery
  is a defect in itself; our qualifier fails on it.

## The grid code: what the writer never touches

Victron gates the grid code (country standard, loss-of-mains behaviour, feed-in) behind a password held
by the dealer or distributor. That is their credential and their responsibility. This project does not
attempt to reproduce, derive, or bypass it, and will not accept contributions that do.

In the file the grid code is setting 81, a settings block 129 to 189, and three words the firmware keeps
with it: 128 and 191, which VEConfigure names `GridSettingsValidCheckerA/B`, which carry the grid code and a count
of grid-code saves, and whose counts agree on every inverter that carries a grid code, in every device download and
GUI export in the corpus except our never-started grafts (`tests/test_gridcode_words.py`), and 190, the loss-of-mains detection. `set_settings` refuses all
of them (`fields.GRID_CODE_LOCKED`) and there is no override flag. Observed: on 2026-09-04 a live
System A, ESS running, grid code set, took a device-form file that changed only setting 191 from
0x0101 to 0xff00 on both inverters; the file was not refused before the reset began, the dialog ran
"Resetting VE.Bus products", and the device stored the word on both inverters and held them in Fault: the AC
output was dead, and with it the Wi-Fi the GX reaches the network through, for about 17 hours, until someone on
site switched the loads to bypass. Uploading the pre-change download unmodified brought the inverters back within
two minutes ("Success", no reset). Inferred: the inconsistent 128/191 pair held them in Fault (issue #49;
docs/HISTORY.md, 2026-09-04 evening). The 08-14 rollback on the same system, whose 191 also read 0xff00 against
the device's words, was accepted and left the system not running (docs/ESS_INJECTION.md).

`mk2vsc validate` and `mk2vsc check` fail a block that carries a grid code whose 128 and 191 disagree on the count
or the code, or whose 191 low byte is not the grid code plus the version byte of its entry in the file's grid-info
table (docs/FIELDS.md 191). bolchisb/openveconfig reads VEConfigure as writing 191 last, after the code, 128 and
the parameter words, so this is the state an unfinished grid-code write leaves. On the corpus the check trips
only on the downloads of our byte-grafted installs and the files we prepared for them, never on a file a working
system produced (`tests/test_gridcode_words.py`).

While a named grid code is selected (setting 81 above 1), VEConfigure also locks the settings its Grid tab governs:
inverter output voltage (5), system frequency (62), and the AC input low and high disconnect and connect levels (44
to 47), as O1LER reports from VEConfigure (mk2vsc-70; not seen by us). `set_settings` refuses those six on a block
with such a grid code (`fields.GRID_TAB_LOCKED`), with no override; with no grid code or "Other" (0 or 1, every
block of Systems A to D) they stay editable. The transfer-switch options VEConfigure locks with them are flag bits,
which the writer does not edit.

A grid code reaches a device through VEConfigure with the password, or by file only as a complete
device-authored block: a fresh download of the same system, or `mk2vsc assistant remove/reinstall`,
which write 81/128/190/191 as a set exactly as the device or the GUI last wrote them. That path has
never needed the password (docs/ASSISTANTS.md §8). `mk2vsc experimental graft` copies 190/191 from its
template and, with `--install-state`, sets 81 = 1 and 128 = 1 as well; it is gated, has never started a
system, and is the one path in the package that writes these words piecemeal.

## Recovery playbook

In the order we have found to work:

1. Download a fresh file from the device and upload that file back, unmodified or with the minimal
   edit. Archived files have been refused with mk2vsc-36, each time in the same session as a failed
   install attempt; a fresh download of the same system was accepted every time (docs/ERRORS.md; the
   cause is not established). This alone recovered a system we had spent an afternoon believing was
   grid-code-locked.
2. If the portal shows an inverter as "Unknown" or the download is blocked (mk2vsc-62), reboot the
   GX device (Cerbo) and wait for the VE.Bus to re-enumerate. This fixed a run of mk2vsc-47 rejects.
3. Physical power cycle of the inverters, last. Confirm from telemetry that the VE.Bus service
   actually went silent; the display board can go dark while the control board stays up.
4. If the installation has a manual bypass or transfer switch, it keeps loads powered while the
   inverters are down. Remember that a system in bypass is blind in telemetry; do not evaluate a
   change while it is bypassed.

## First-use protocol

1. Run `mk2vsc validate` and `mk2vsc show` on your own downloads for a while, read-only. Compare
   absorption, float and the AC input limit with what VEConfigure or VRM shows.
2. Download twice a minute apart and run `mk2vsc diff`. Expect "ONLY BOOKKEEPING". If you see
   anything else, stop and open an issue with both files.
3. First live edit: one innocuous step, for example float 54.0 to 54.1 V, on a system someone is
   watching, with the battery in a state where a wrong value cannot hurt (our first test was on a
   full battery in daylight).
4. Keep the baseline and the prepared file in the change folder. Diff the re-download against the
   prepared file. Only then trust the tool with the change you actually wanted.

## Things we got wrong, so you do not have to

- We said "uploads do not interrupt the inverters", which was true for our in-range settings edits, and then
  applied it to an assistant install, which resets the VE.Bus. Distinguish the two upload classes
  before every upload.
- We treated a structurally valid file as a safe file. Two incidents proved that valid and
  checksummed is necessary and not sufficient. A file the device accepts is a higher-risk event
  than one it rejects.
- We read mk2vsc-36 as "the device now demands a grid-code password" and spent hours on it. It was
  an archived file; a fresh download was accepted at once. Download fresh first, theorize second.
- We then explained that rejection as a save-timestamp check. Tested on 2026-09-04, it is not: older
  stamps with current content are accepted. Test the mechanism before writing it into a rule.
- We built a rollback from a month-old baseline and reverted a correction without noticing. Keep
  intended values outside the file and check every upload against them.
- We compared downloads by file position and saw dozens of spurious differences. Block order is not
  stable. Compare by serial.
- We treated the bytes after the assistant record as inert because the device had never objected to them, edited
  the program in front of them, and stopped System C's inverters with VE.Bus error 6. They were its checksum.
  Bytes you cannot explain are not safe to leave stale.
- We treated a word named "valid checker" as bookkeeping and changed one of the pair on a live system
  to see whether the device would refuse the file. It did not refuse: it reset the bus, stored the word
  and held the inverters in Fault, and the loads were without power for 17 hours. A test whose expected
  outcome is a refusal is still a write.
