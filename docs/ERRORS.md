---
title: "What mk2vsc-36, mk2vsc-47, mk2vsc-49, Error 1303 and VE.Bus errors 6 and 10 mean"
description: "Decoder for the messages Remote VEConfigure and the device show, what was written, and what to do."
---

# Error and message decoder

What the messages mean, whether anything was written to the inverters, what to do, and how sure we are.
"Observed" means we saw it on our own systems and read the device state afterwards from a fresh
download. "Documented" means the meaning comes from Victron documentation or community posts and we
have not seen it ourselves.

The single most useful rule in this file: **if an upload is rejected and you are not sure why, download
a fresh copy from the device, then upload that (edited or not).** Most rejections we hit were mk2vsc-36 on
archived files; a fresh download of the same system was accepted every time (see mk2vsc-36).

## Remote VEConfigure upload errors (from the device's VE.Bus layer)

The `mk2vsc-NN` codes come from the MK2/MK3 protocol layer that parses the uploaded file on the GX or
inverter side, not from the VEConfigure program. They are verdicts on the bytes. Only mk2vsc-36, -47, -49 and -62
are such codes; elsewhere in these docs mk2vsc-57 and mk2vsc-70 to -73 are issues in this repository
(https://github.com/kylehart/mk2vsc/issues/70 for mk2vsc-70), and the issues numbered 36, 47, 49 and 62 are
unrelated to the codes.

### mk2vsc-36  "Incorrect grid code password or old configuration file"

On a settings-only upload the file is refused and the settings are not applied. What the device objects to
is not fully established; the record below is what we hold.

**Observed rejections of archived files.** System A 2026-08-12: right after a hand-built file carrying
assistant records and grid-code words had been accepted into the install dialog and refused at commit, the
archived bare baseline (`system_a_2026-08-12_download_bare_deviceform_1`, settings 190/191 = 0xffff) was
refused repeatedly across two GX reboots; the fresh downloads taken then (`..._2`, `..._3`) carry settings
190/191 = 0xfff5/0xff00 on both inverters, so the device had written its grid-code words during the
attempt, and uploading that fresh download unmodified was accepted at once. System C 2026-07-20: after the
half-applied install (VE.Bus error 10), every pre-incident file was refused; the post-incident download
(`system_c_2026-07-20_download_half-ess_deviceform_5`) carries 190/191 = 0xfff5/0x0000 where the refused
files carry 0xffff/0xffff.

**Observed rejections at the grid-code step.** System C 2026-07-20 and System A 2026-08-12, after the
"Resetting VE.Bus products" dialog of a hand-built assistant install (System A v4 carried grid-code words
that differed from the device's and was refused at commit, not up front).

**What it is not.** It is not a timestamp check. The u32 at block offset +0x4f (+0x59 in upload form) is
stamped when the file is generated (`system_b_2026-09-04_download_ess_deviceform_1/2/3`: unchanged content,
three increasing stamps), and on 2026-09-04 System B accepted the three-hour-old `_1` after `_2` had been
taken, and then `system_b_2026-09-04_prepared_ess_deviceform_1` (the `_2` content stamped 16:00, before a
file it had just accepted). Neither was refused.

**Cause: Unknown.** Two readings were considered, and the record has since ruled out the first. (a) The first half of
the message is literal and a device-form file whose grid-code words (81, 128, 190, 191) disagree with the
device's is refused: every refused archived file above carried words that differed from the device's. But
on 2026-08-14 System A accepted a device-form bare rollback while it held an ESS install
(`system_a_2026-08-14_download_ess_deviceform_1`: 128 = 1 on both inverters, 191 = 1 and 257). The two
candidate rollback files are in the corpus (`system_a_2026-08-14_prepared_bare_deviceform_1`, words
0xffff/0xff00, and `_2`, words 1/0xff00); which one was uploaded, and that it was accepted, come from the
operator's incident notes rather than from a re-download in the corpus (the next download, 08-19, matches
neither file: its charge profile is the pre-07-20 one, docs/HISTORY.md 2026-08-19, so the file that landed is
not in the corpus). **Inferred**, then: a device-form file with differing words
was not refused that day. (b) A transient state of the device in the minutes after an
interrupted install: both refusals of archived files happened within the same session as an install
attempt that ended at commit or in error 10, and the 08-14 acceptance came a day later. Reading (a) was
tested on 2026-09-04: a fresh System A device-form file with only setting 191 changed (0x0101 -> 0xff00,
both inverters) was not refused before the reset began: the dialog ran "Resetting VE.Bus products" and
ended in Error 1303 when the GX went offline (docs/HISTORY.md). The next download (2026-09-05, issue #49) holds
191 = 0xff00 on both inverters and every other byte as before: the device refused the file neither up front nor at
commit. That evening the pre-change download, whose 191 then differed from the device's, was uploaded unmodified and
accepted ("Success", no reset). A device-form file whose grid-code words differ from the device's is therefore not
refused for that, which rules out (a). Reading (b) is untested (an archived file uploaded long after any install
attempt).

What to do: download fresh, rebuild your edit on that file, upload; a fresh download carries the device's
current grid-code words. `mk2vsc validate` and `mk2vsc check` fail a file whose 128/191 pair does not fit
(docs/SAFETY.md). The writer refuses settings 81, 128, 129-189, 190 and 191 (`fields.GRID_CODE_LOCKED`). If the system is
in error 10, see below.

### mk2vsc-47  "More than one unknown unit detected"

A pre-write reject: the parser could not match the blocks in the file to the inverters it discovered on
the bus. *Observed* twice with different causes:

- A block copied from a GUI export (upload form) into a device-form file. The 16-byte blob at +0x45
  shifted every following field by 10 bytes, so the identity words sat at the wrong offsets (System B
  2026-07-24, v2). Fixing the file did not clear the error, because of the second cause.
- The GX itself showed one inverter's serial as "Unknown" in VRM. A GX (Cerbo) reboot restored
  enumeration and the same construction was accepted (System B 2026-07-24, v3 then v4).

Device state: nothing written. What to do: check the device list in VRM for an "Unknown" serial first;
reboot the GX if so. Then check the file with `mk2vsc validate` and `mk2vsc show` (form must be "device").
Confidence: observed.

### mk2vsc-49  "Number of units in file does not match number of units discovered"

A pre-write reject: the unit walk over the file found the wrong number of blocks. *Observed* four times,
always with a hand-built file: a wrong next-section pointer, a block shorter than the canonical length,
and blocks emitted in the wrong order so that the two-byte length prefix of the following section sat
after the wrong block. `mk2vsc validate` catches a broken pointer chain and bad checksums; it does not know the canonical block
length, so a structurally consistent but too-short block still passes it.

Device state: nothing written. What to do: run `mk2vsc validate`; if it passes and you still get this,
you have found a structural rule we do not know. Please open an issue with the file. Confidence: observed.

### mk2vsc-62  (download blocked)

Seen when trying to *download* while the VE.Bus was re-enumerating after an interrupted install
(System C 2026-07-20, `NumberOfMultis` read as none on the GX). Wait for the device list to show all
inverters again, or reboot the GX. Device state: unchanged by the download attempt. Confidence: observed
once.

### Error 745  "Cannot find VE.Bus system" (on download)

The GX cannot see the inverters over VE.Bus at this moment. Seen immediately after an upload that reset
the VE.Bus (an assistant change from any source): the bus is re-enumerating. Nothing is wrong with the
file. Wait a few minutes and download again; if it persists, check the VE.Bus cabling and the GX.

### Error 1303  "VRM connection stopped responding"

A VRM tunnel timeout, not a verdict on the file. *Observed* on both successful and failed uploads. The
device may still be working: on System A 2026-08-12 the tunnel dropped at about two minutes while the
device continued an install and telemetry stayed silent for twenty minutes. On System B 2026-07-24 it
appeared after the inverter had already returned to inverting.

Device state: unknown until you download. What to do: wait, then download fresh and diff against what
you uploaded (`mk2vsc diff uploaded.rvms fresh.rvms`). If the verdict is "only bookkeeping", the upload
took. Confidence: observed.

### Error 1391  "Installation already executing another request"

The VE.Bus write lock is held; a previous upload is still being processed. *Observed* once, about 13
minutes after an Error 1303 on an assistant install. Device state: mid-write. What to do: wait, do not
retry, watch VRM for the inverters to reappear. Confidence: observed once.

## VE.Bus errors reported by the GX after an upload

### VE.Bus error 6  "DDC program error"

The assistant program on an inverter does not pass the inverter's check. *Observed* twice, both on System C.
On 2026-10-24 an upload-form file carrying the system's own ESS program with 21 bytes edited and its program
checksum left unchanged was stored byte for byte; the inverters restarted into error 6, state Off, output dark,
with the GX still listing the assistant. On 2026-07-20 a device-form upload with the assistant records truncated
ended the same way; the download taken afterwards still carried the assistant, with a record body that is not the
program. `mk2vsc validate` fails a file whose program checksum is stale (docs/ASSISTANTS.md 1): run it on any file
that carries an assistant before uploading it. Recovery: on 2026-10-24, `mk2vsc assistant reinstall` of the
unmodified download taken before the change ended in "Success" within a minute and the system was inverting ten
seconds later; on 2026-07-20, a re-upload of a known-good file with the assistant intact and a GX reboot.
Confidence: observed.

### VE.Bus error 10  "System time synchronisation problem"

We saw this in two situations: for about 17 minutes after an assistant install was interrupted at the
grid-code step (System C 2026-07-20), and briefly while the two rocker switches on a pair were in
different positions during a manual power cycle (System A 2026-08-13). The first is the half-configured
state; the second is benign. Recovery from the first: GX reboots until all inverters re-enumerate, then
upload a fresh known-good file. Confidence: observed; the official meaning is documented by Victron.

### Off / Fault cycling every ~15 s after an upload

*Observed* on System A after hand-built ESS files whose header words were internally inconsistent with the
assistant flag. Not an error code but a pattern. Recovery: upload a fresh bare download. Confidence:
observed twice, mechanism inferred.

### Stable Off, "Active input: Disconnected", no error, after an upload

*Observed* on System A and System D after hand-built ESS files that stored correctly. Every restart
lever failed (mode toggle, VE.Bus restart, GX reboot, rocker cold boot). Recovery: upload a fresh bare
download; the installer's GUI session later loaded a working assistant. See docs/ASSISTANTS.md
section 7. Confidence: observed; cause hypothesised.

## VEConfigure and VE.Bus System Configurator dialogs

### "Resetting VE.Bus products"

The device is running its reset procedure. The inverters stop, the VE.Bus resets, and the system may take 15 to 20
minutes to re-enumerate. Do not interrupt it. *Observed* on the assistant installs and removals of July to September
2026, and on two kinds of settings-only file: one carrying a register outside the device's own range, which the
device dropped while writing the rest (System D, 2026-09-04, issue #47), and one that changed only grid-code word 191
(System A, 2026-09-04: stored, inverters in Fault until the previous file was uploaded, issue #49). An in-range
settings edit has never shown it in our record. Its absence does not mean the inverters keep running: the edited
ESS program installs of 2026-10-25 restarted them with no reset step in the dialog (docs/ASSISTANTS.md 4).
Confidence: observed.

### "This assistant requires that 'switch as group' is enabled for all AC inputs"

You added the ESS assistant before setting a grid code. The order in VE.Bus System Configurator is:
open the inverter, Grid tab, choose a grid code standard (needs the dealer password), send to all
devices; then Assistants tab. "Switch as group" is often not displayed as a checkbox; it follows from the
grid code state, so searching for it is futile. Confidence: observed on our Windows session and confirmed
by community posts.

### "Cannot determine assistant setup because not all assistants are configured yet"

An assistant was added to the list but its wizard was not completed. Open it and finish every page.
Confidence: observed.

### Saving produces a `.vsc` that cannot be uploaded

File, Save As in VEConfigure writes a `.vsc` that only applies locally over an MK3 cable. Close the
inverter window and confirm instead; that updates the `.rvms` that Remote VEConfigure uploads. `mk2vsc show`
reads a `.vsc` (read-only); no mk2vsc command edits one (SavedSettingsFile, below).
Confidence: observed.

### "Success. The system has been configured."

The upload was accepted. It is not proof the settings are right: download fresh and run `mk2vsc diff`
against what you uploaded, and `mk2vsc check` against your intent file. On 2026-08-14 a file with this
dialog reintroduced an out-of-spec charge voltage (docs/HISTORY.md).

## Messages from mk2vsc itself

### SectionTooShort  "... payload is N bytes; the layout mk2vsc reads needs at least M"

The file's sections and checksums are fine, but a `BareSettingInfo` or `BareSettingData` payload is shorter
than the fixed layout mk2vsc reads from it (the 11-byte header plus 192 ten-byte records of the schema;
the 192-entry settings array at +0x59 of a device-form block). The message names the section, the bytes
found, the bytes needed and, for the schema, how many whole records the payload holds. `show`, `census`,
`check`, `verify`, `diagnose` (status `unparseable`) and `mk2vsc.load` refuse the file with it; `history`
skips the file with the reason; `validate` still reports the container and checksums, which is what it is for.
The class is `mk2vsc.SectionTooShort`, a `RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What it means: the file is probably from a
firmware, product or tool build outside the corpus (every readable download we hold carries the 192-record schema
in a payload of 2209 to 4001 bytes; docs/FIXTURES.md lists the firmware). What to do: run `mk2vsc validate` on it, then open a "fixture wanted"
issue with the message and the `validate` output; if you can share the file, it names the layout for
everyone (CONTRIBUTING.md, "Files from hardware we do not have"). Confidence: the layout is Observed on
our corpus only; other layouts are Unknown (docs/FORMAT.md section 7).

### UnsupportedLayout  "BareSettingData (inverter block N): <check>; found <bytes>"

The file's sections and checksums are fine, but an inverter block's header is not one mk2vsc has read: the
header word at +0x13 is not 3, the header length at +0x26 is neither 6 nor 4 (the shorter header), the
11-character serial is not where that length puts it (+0x3a, or two bytes earlier), +0x45 holds neither ten zero
bytes nor the GUI blob, a block with the shorter header is in upload form, or
`0x0180` is not directly before the settings array (docs/FORMAT.md 3.1, "The layout check").
The message names the block, the check that failed and what the block holds there. `show`, `census`, `check`,
`verify`, `diagnose` (status `unparseable`), `mk2vsc.load` and `decode_bytes` refuse the file with it;
`validate` still reports the container and checksums. The class is `mk2vsc.UnsupportedLayout`, a
`RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What it means: the file comes from a firmware, product
or tool build whose block header differs from every one we hold, so mk2vsc cannot place the settings array and
will not guess. What to do: run `mk2vsc validate` on it and open a "fixture wanted" issue with the message; a
shared file names the layout for everyone. Confidence: the five checks are Observed on every block we hold.

### ConcatenatedConfigurations  "the file holds N configurations one after the other ... (at 0x0, 0x...)"

The file is several complete configurations joined end to end, each starting with its own
`VEConfig setting section file` header. A VRM download made during a firmware update has this shape
(docs/FORMAT.md 1, mk2vsc-70). mk2vsc reads one configuration per file, so every command, `validate` included,
refuses the file rather than read the first configuration and drop the rest. The message lists the offset of each
header. The class is `mk2vsc.ConcatenatedConfigurations`, a `RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What to do: download the configuration again once the
firmware update has finished. Each part, cut at a listed offset, is a complete file on the one example we hold;
which part the device runs after the update is Unknown. Confidence: the refusal is tested on corpus downloads
joined end to end.

### SavedSettingsFile  "the file is a VEConfigure settings file (.vsc): one unit's settings in a BareSettingDataInfo section ..."

The file is a `.vsc`: VEConfigure's File, Save, or the per-unit file VE.Bus System Configurator writes next to its
`.vms`. It uses the download's container, but one unit's header, schema and settings sit in a `BareSettingDataInfo`
section, with no serial and no `BareSettingData` block (docs/FORMAT.md 6). `edit`, `diff`, `check`, `verify`,
`diagnose` (status `unparseable`), `history` (skipped with the reason), `parity`, `assistant`, `mk2vsc.load` and the
writer refuse it with this message, rather than report a file with no inverters. `show`, `validate` and `census`
read it, read-only, and they also read the `.vms` (mk2vsc/vsc.py). The class is `mk2vsc.SavedSettingsFile`, a
`RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What to do: to edit settings, download the configuration
from VRM (Device list, Remote VEConfigure) and edit that. Confidence: the refusal is tested on the twelve `.vsc`
files of Systems K and L.

### ConflictingSchemas  "the file carries N BareSettingInfo sections (firmware ...) whose records differ at setting(s) ..."

The file carries more than one `BareSettingInfo` (settings schema) section and their records (scale, offset,
default, min, max) differ at the settings named. Nothing in an inverter block says which schema it follows
(docs/FORMAT.md 1, issue #72, closed), so mk2vsc does not pick one. `show`, `census`, `check`, `verify`, `edit`,
`diagnose` (status `unparseable`), `mk2vsc.load` and `decode_bytes` refuse the file with it; `validate` still
reports the container and checksums. A file whose schemas have identical records is read, and `census` says it
carries them. The class is `mk2vsc.ConflictingSchemas`, a `RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What it means: a system whose units report different
schemas; we have seen two schemas in one file only with identical records. What to do: run `mk2vsc validate` on
it and open an issue with the file, citing issue #72; a file with differing schemas is the evidence that would show how blocks
map to schemas. Confidence: the refusal is tested on a file built from a corpus download.

### NoInverterBlocks  "the file carries no BareSettingData section, so it holds no inverter's settings ..."

The file's sections parse, but none of them is an inverter block (`BareSettingData`), so there are no settings to
read or check. `show`, `census`, `check`, `verify`, `edit`, `diagnose` (status `unparseable`), `history`, `mk2vsc.load`
and `decode_bytes` refuse it with this message; `validate` still reports the container and checksums ("0
inverters"). The class is `mk2vsc.NoInverterBlocks`, a `RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What it means: no download we hold lacks a block; a file
cut short or assembled by hand can. What to do: download the configuration again from VRM. Confidence: the refusal
is tested on a corpus download with its blocks removed and on a file of the magic header alone.

### DuplicateSerials  "two inverter blocks carry the serial HQ...; mk2vsc tells blocks apart by serial ..."

Two inverter blocks in the file carry the same serial. mk2vsc compares, checks and edits blocks by serial, because
block order is not stable between downloads (docs/FORMAT.md 3.1), so it does not guess which block is which.
`show`, `census`, `check`, `verify`, `edit`, `diagnose` (status `unparseable`), `history`, `mk2vsc.load` and
`decode_bytes` refuse the file with this message; `validate` still reports the container; `parity` reports it as
not comparable. The class is `mk2vsc.DuplicateSerials`, a `RvmsParseError`.

Device state: nothing written; mk2vsc only read the file. What it means: every file we hold has one block per
serial; a block copied by hand or by a tool can produce this. What to do: download the configuration again from
VRM. Confidence: the refusal is tested on a corpus download whose second block was replaced by a copy of its first.

## Quick table

| Message | Written? | First action | Confidence |
|---|---|---|---|
| mk2vsc-36 (no reset dialog seen) | no | download fresh, rebuild edit on it | observed |
| mk2vsc-36 (after "Resetting VE.Bus products") | possibly partial | stop, GX reboot, fresh known-good upload | observed |
| mk2vsc-47 | no | check VRM device list for "Unknown"; GX reboot; check file form | observed |
| mk2vsc-49 | no | `mk2vsc validate`; fix pointers/order | observed |
| mk2vsc-62 | n/a | wait for re-enumeration | observed once |
| Error 1303 | unknown | wait, download, diff | observed |
| Error 1391 | in progress | wait | observed once |
| VE.Bus error 6 | yes, a program that fails its check | `mk2vsc assistant reinstall` of the unmodified download; `validate` before any upload | observed |
| VE.Bus error 10 | half-configured or benign | reboot until enumerated, then fresh upload | observed |
| "Resetting VE.Bus products" | in progress | do not interrupt | observed |
| "switch as group" | n/a | set grid code first | observed + documented |
| "not all assistants configured" | n/a | finish the wizard | observed |
| SectionTooShort (mk2vsc) | no (read only) | `mk2vsc validate`; open a fixture-wanted issue with the message | layout observed on our corpus only |
| ConcatenatedConfigurations (mk2vsc) | no (read only) | download again after the firmware update | one example held |
| ConflictingSchemas (mk2vsc) | no (read only) | `mk2vsc validate`; open an issue with the file, citing issue #72 | two schemas seen in one file only with identical records |
| DuplicateSerials (mk2vsc) | no (read only) | download again from VRM | every file held has one block per serial |
| NoInverterBlocks (mk2vsc) | no (read only) | download again from VRM | no download held lacks a block |
| SavedSettingsFile (mk2vsc) | no (read only) | `mk2vsc show` reads it; edit a VRM download instead | twelve `.vsc` files held |
| UnsupportedLayout (mk2vsc) | no (read only) | `mk2vsc validate`; open a fixture-wanted issue with the message | the five header checks observed on every block we hold |
