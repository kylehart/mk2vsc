---
title: "Assistants (ESS) in VEConfigure .rvms files"
description: "What the assistant records look like, what a GUI install writes, how to remove and reinstall an assistant by file, and what remains unproven."
---

# Assistants (ESS) in the file: what we know, what works, what remains unproven

An "assistant" is a small program VEConfigure loads into a MultiPlus or Quattro. ESS is the one most
people want. Assistants cannot be installed with VictronConnect, so they are the main reason people
still need a Windows machine. This document records how assistants appear in `.rvms` files and what
this toolkit can do about them: **remove an assistant, and reinstall one from an earlier download of the
same system** (`mk2vsc assistant`, section 8). An edited copy of a system's own ESS program has also been
installed by file, on all four of Systems A to D, once its program checksum was right (section 4); mk2vsc checks
that checksum and does not edit programs. Installing an assistant on a system that never had one is not proven and
stays under `mk2vsc.experimental`.

Vocabulary: CONFIRMED means observed in the fixtures and checked by a test (`tests/test_assistants.py`,
`tests/test_program_checksum.py`). HYPOTHESIS means one explanation consistent with the evidence that we could not
falsify. Systems are System A to System I (docs/FIXTURES.md); A to D are ours, and every upload described here was
to one of them. Inverters by serial.

## 1. Where the assistant lives (CONFIRMED)

Each inverter's block holds a 192-entry u16 settings array followed by an *assistant area* that runs to
the section checksum. The area is one record and a tail:

    area   := length(2) body[length] tail
    tail   := 0xff padding | ff | u16 free-space counter   (bare, container and stub blocks)

The four bytes just before the length are settings 190 and 191, the grid-code / loss-of-mains words
(`ff ff ff ff` when no grid code was ever applied; with one, the loss-of-mains word and a word carrying the code
and a save count, `f5 ff` + 0x0001 to 0x0301 on Systems A to D; see docs/FIELDS.md). They are part of the settings array, not of the assistant record.

| Block state | Area bytes (device form) | Meaning |
|---|---|---|
| bare | `00 00 ff 00 0b` (5 bytes) | length 0; free = 2816 (`ff 00 10`, 4096, on the Quattro) |
| bare, older tool build | `06 00 a7 fe 00 00 57 01 ff fa 0a` | a 6-byte empty container carrying the signature `a7 fe 00 00 57 01`; free = 2810 |
| stub | `40 00 a7 fe 00 00 57 01` + 0xff filler + `ff c0 0a` | the 64-byte empty container VEConfigure writes when it discards a transplanted assistant; free = 2752 |
| ESS (GUI installed) | `c0 02` + 704 bytes, or `80 04` + 1152 bytes, then 72 bytes (Systems A to D) | one record per inverter; other lengths on other systems, see below |

The free-space counter is 2816 (0x0b00) minus the body length on every bare, container and stub block
of Systems A to H, and 4096 (0x1000) minus the body length on the two bare blocks of the System I Quattro.
On ESS blocks the last three bytes read `ff 00 00` (`00 00 00` on System H) and the relation does not hold. There the tail carries an id
trailer and the program checksum (Observed, `tests/test_program_checksum.py`):

    tail   := 0xff padding | 0e 00 | u16 assistant id | 15 00 | checksum(4) | ff 00 00   (ESS, device form)

That tail is 72 bytes after every record of Systems A to G (59 bytes of padding). System H's device form and every
upload-form file carry an 18-byte tail ending in the same trailer and checksum and then `00 00 00`.

The checksum is a complement word sum over the program. Take the record body without its trailing 0xff bytes and pad
it with 0xff to a multiple of 4 bytes; append the trailer `0e 00 <id> 15 00`, padded in front with 0xff to a multiple
of 4 (`ff ff 0e 00 8e 01 15 00`); read the result as little-endian u32 words. The checksum is -(sum of the words +
their number + 1) mod 2^32, stored little-endian (`assistants.program_checksum`). Because the padding is stripped
first, a record's device form and the GUI's compact upload form carry the same checksum, and blocks carrying the same
body carry the same checksum (`20 51 b8 4d` after the 1152-byte record of Systems A to D, `76 c4 e8 db` after the
704-byte one). It holds on every record in the corpus, for every record length and for ids 0x018e, 0x0190 and 0x018d,
except one: the 2026-07-20 System C download taken after a removal attempt ended in VE.Bus error 6, whose record body
is not the program (section 5). A program uploaded with a checksum that did not match its body was stored, and the
inverters restarted into VE.Bus error 6 (section 4). `mk2vsc validate` and `mk2vsc check` fail such a file,
and `mk2vsc assistant reinstall` refuses it as a source. The closing `ff 00 00` is not understood.

## 2. The ESS records (CONFIRMED on Systems A to D)

Every block of every ESS download in the corpus carries exactly one record, on every system. What the record
is depends on the system.

On Systems A to D every GUI-installed ESS install carries exactly two records, one on each inverter: 704 bytes and
1152 bytes. Which inverter gets which follows its role in the pair (the slot bytes at +0x35/+0x37 and
the low nibble of the flag at +0x36). Settings 128 and 191 just before the record are grid-code words
set per inverter; on every GUI-authored install on Systems A to D they are equal on each inverter (low byte 1,
the grid code; high byte 0 to 3, a count of grid-code saves: 0x0001, 0x0101, 0x0201, 0x0301), and the two inverters
of a pair may carry different counts (Systems C and D) or the same (Systems A and B).

Aligned by role, the 1152-byte body is byte-identical across Systems A to D, and so is the 704-byte body. So the
payload is a fixed template chosen by role, not a program compiled per inverter. That observation was correct and
still did not make transplanting work; see section 4.

On the other ESS systems (mk2vsc-70) the records differ (`tests/test_assistants.py`):

| system | shape | records, by unit |
|---|---|---|
| E | two-phase pair, 230 V | 1152 on the L1 unit, 704 on the other; each body differs from System A's in 2 bytes, and so the program checksums (section 1) differ from A's, in 2 bytes after the 704-byte record and 1 after the 1152-byte one |
| F | single unit (MultiPlus-II) | 1088; the GUI export holds the same body without its last 6 bytes (`ff` padding), 1082 |
| G | three-phase, one unit per phase | 1152 on L1, 704 on the other two; the bodies differ from System A's in 923 and 503 bytes, and the tail reads `0e 00 90 01 15 00` |
| H | three-phase, two units per phase | 934 on the L1 phase master, 168 on the other two phase masters, 53 on each of the three other units; an 18-byte tail without the `ff` padding, reading `0e 00 8d 01 15 00` |

So the record differs with the system, and the u16 in the tail's id trailer (0x018e on Systems A to F, 0x0190
on G, 0x018d on H) differs with it. **Inferred:** it is the assistant's identifier as the GX reports it: VRM lists
the assistant on every inverter of Systems A to D as `18e` (operator records; not in the corpus). Whether the number
names the assistant, its version or both is Unknown. The program checksum covers it (section 1). The transforms in section 8 take only the shape of Systems A to D.

What the body is: entropy about 6.2 bits per byte, 8 % zero bytes, recurring two and three byte
sequences at regular strides, and embedded parameter values (the bytes for 48.00 V and 10 % appear
inside it). It looks like an assembled program with its settings woven in. VE.Bus error 6 is literally
"DDC program error"; truncating this region produced that error, and so did an edited body uploaded with its old
checksum (section 4). We cannot read it as a whole. The four voltages of ESS's dynamic cut-off curve are in the
1152-byte body, with slope and anchor words derived from them: the edit in section 4 rewrote 21 bytes there
(operator analysis, outside this repository).

## 3. Device form and upload form (CONFIRMED)

The GUI writes the assistant records compact (no 0xff padding runs, shorter block, a 16-byte export
blob at +0x45). The device stores them padded and returns zeros at +0x45. A transform between the two
forms exists and round-trips the installer's real export from the device's own download, byte-for-byte
per block. The form and the content together decide what the device does with the file. A device-form
upload whose assistant area is unchanged is a settings write: with every value in range it ran without a reset in
our record; a file changing only setting 191 and files carrying an out-of-range register took the reset path
(2026-09-04, issues #47 and #49).
Device-form files with an altered assistant area produced outcomes B, C and D below (a stub, a half
install, or stored-and-never-started), never a working change. Upload-form files of the system's own
content produced outcomes E and F: the install procedure ran ("Resetting VE.Bus products", inverters off
for its duration) and did what the file said. So did upload-form files carrying the system's own ESS program with
an edit and its program checksum recomputed (outcome H); with the old checksum left in place the device stored the
file and the program failed at start (outcome G). `mk2vsc assistant` builds upload-form files; the transform
lives in `mk2vsc.upload_form`.

## 4. The outcomes we observed

| Mode | What the device did | Written to device? | Examples |
|---|---|---|---|
| A. clean reject | mk2vsc-47 or mk2vsc-49 before any write | no | System C v1/v2 (07-20), System B v2/v3 (07-24), System A upload-form v1 (08-13) |
| B. accept, then stub | began an install, discarded our records, wrote a 64-byte empty container on each inverter, flipped the flags to e4/e5 | yes, a stub; rollback by re-uploading a fresh bare file works | System B v4 (07-24), System A v3 (08-12) |
| C. accept, half apply | "Resetting VE.Bus products", real install started, failed at the grid-code step with mk2vsc-36, VE.Bus error 10 for about 17 minutes | partially; GX reboots and a baseline re-upload recovered it | System C load-both v3 (07-20); System A v4 reached the same dialog and was rejected at commit, its grid-code words 190/191 written and no assistant stored |
| D. accept, store, never start | configuration stored byte-perfect and stable across cold boot, assistant advertised on both inverters, system stays Off in the connecting state with no error | yes; a fresh bare file restores operation | System A v7 and upload-form v2 (08-13), System D one-shot graft (08-13) |
| E. accept, remove | "Resetting VE.Bus products"; assistant lists empty on both inverters afterwards; the re-download is the device's canonical bare block with every setting verbatim | yes, as intended | System D removal (09-04), an upload-form file with the assistant area emptied |
| F. accept, reinstall | "Resetting VE.Bus products" for about five minutes; assistant lists populated on both, SOC limit enforced; the re-download equals the pre-removal download apart from bookkeeping | yes, as intended | System D reinstall (09-04), an upload-form file made from the system's own earlier ESS download |
| G. accept, store, program error | the dialog reached "Write assistants", then Error 1303; the inverters restarted into VE.Bus error 6 (DDC program error), state Off, output dark, the assistant still listed on both; the re-download held the edited program byte for byte | yes; `mk2vsc assistant reinstall` of the unmodified download ended in "Success" within a minute, inverting | System C (10-24), an upload-form file of the system's own ESS program with 21 bytes of the 1152-byte record edited and the old program checksum |
| H. accept, store, run | the inverters restarted within about two minutes (on System A the dialog ended in "Success" with no reset step); ESS running, the assistant listed (`18e`) on both; the re-download equals the file apart from bookkeeping | yes, as intended | Systems B and A (10-25), D and C (11-02): the same edit with the program checksum recomputed |

A device-form removal attempt on System C (07-20) was accepted and left the *running*
assistant corrupt (VE.Bus error 6) while the stored file still showed it present. Outcomes B, C and D came
from device-form files with an altered assistant area or from transplanted records (one of them, System A
upload-form v2, was an upload-form transplant); the two upload-form files of the system's own content
(E, F) both did what they said.

The edited program was the same in G and H; only its checksum differed. The grafts behind outcome D carried
correct checksums (`tests/test_program_checksum.py`), so the checksum does not explain D. G and H edited a program
the system already ran; mk2vsc does not edit assistant programs, and those files were built outside this repository.

## 5. Evidence table

| Date | System | File shape | Device response | Outcome |
|---|---|---|---|---|
| 2026-07-20 | System C | ESS block truncated to bare, v1/v2 | mk2vsc-49 | rejected; taught pointer and length rules |
| 2026-07-20 | System C | truncated, v3, correct shape | accepted | VE.Bus error 6, ESS dropped, inverter off; recovered by baseline + reboot |
| 2026-07-20 | System C | ESS block transplanted onto second inverter, v3 | accepted, "Resetting VE.Bus products", mk2vsc-36 | VE.Bus error 10, 17 min; recovered by reboots; pre-incident files then also rejected |
| 2026-07-24 | System B | both blocks with transplanted records, v2/v3 | mk2vsc-47 | GX showed a serial as Unknown; GX reboot fixed it |
| 2026-07-24 | System B | same, v4, after reboot | accepted | 64-byte stubs on both inverters; rolled back |
| 2026-08-12 | System A | records byte-identical to System C's, v3 | accepted, Error 1303 mid-write | stubs on both inverters, VE.Bus reset; rolled back |
| 2026-08-12 | System A | v4 with seven "grid code" header bytes stamped | "Resetting VE.Bus products", mk2vsc-36 at commit | grid-code words 190/191 written (0xfff5/0xff00 in the next download), no assistant stored; the archived baseline was then refused until a fresh download was uploaded |
| 2026-08-13 | System A | v5/v6/v7 header normalisation | accepted | v7 stopped a 15 s off/fault cycle; system stable Off, connecting, no error; survived cold boot |
| 2026-08-13 | System A | device form converted to upload form, v1 | mk2vsc-49 | block order and framing; fixed |
| 2026-08-13 | System A | upload form v2, fresh timestamps | accepted | stored; did not start |
| 2026-08-13 | System D | one-shot graft with all known header values | accepted (Error 1303 at end) | stored; did not start; telemetry dark 6 h; building on bypass |
| 2026-09-02 | System A | installer's GUI session, healthy BMS, third module installed | accepted | ESS running on both inverters |
| 2026-09-04 | System D | own ESS download in upload form, assistant area emptied (`mk2vsc assistant remove`) | accepted, "Resetting VE.Bus products" | ESS removed from both inverters; re-download is the canonical bare block |
| 2026-09-04 | System D | own earlier ESS download in upload form (`mk2vsc assistant reinstall`) | accepted, "Resetting VE.Bus products" | ESS running on both inverters again |
| 2026-10-24 | System C | upload form, own ESS program with 21 bytes of the 1152-byte record edited, old program checksum | accepted; "Write assistants"; Error 1303 | stored byte for byte; inverters restarted into VE.Bus error 6, output dark about 14 min; recovered by `mk2vsc assistant reinstall` of the unmodified download |
| 2026-10-25 | Systems B, A | the same edit, program checksum recomputed | accepted | stored and running on both pairs; re-downloads match the file apart from bookkeeping |
| 2026-11-02 | Systems D, C | the same | accepted | stored and running, verified by re-download |
| 2026-11-06 | System A | no upload: a planned grid outage | n/a | battery cut-off at 48.94 V at 15.3 A, 0.20 V under the lowered curve |

## 6. The grid code and the dealer password (stated carefully)

Victron gates grid-code selection in VEConfigure behind a password held by dealers. ESS will not use
the battery to support loads on grid unless a grid code is set. We do not have a way to bypass that
gate, we did not look for one, and this toolkit will not include one. What we observed is narrower:

- Setting 81 (`grid_code`) is the grid code's number: 0 on every bare download, 1 ("Other") on every
  GUI-authored ESS block of Systems A to D, 17 on Systems E and F, 5 on System G. Setting 128
  (`grid_settings_valid_checker_a`) moves from 0xffff to a word with the code in its low byte and a count of
  grid-code saves in its high byte (docs/FIELDS.md). The install also writes ordinary settings (7, 8, 10, 15, 60,
  62, 64 and bit 11 of setting 0, storage mode; docs/ESS_INJECTION.md 1). Those are not a credential.
- **Inferred:** the password is not stored in the file. No setting we have mapped carries it; the corpus holds no
  two GUI exports of one session that would show it directly.
- mk2vsc-36 reads "Incorrect grid code password or old configuration file". We hit it in two situations:
  twice when a real install reached the grid-code step (mode C: System C 2026-07-20, System A 2026-08-12), and
  repeatedly when uploading archived
  files; a fresh download of the same system was accepted each time. The second is the common case and
  the fix is a fresh download. See docs/ERRORS.md.

If you need a grid code set, that is a job for whoever holds the password, in VEConfigure. Everything
else in the file, including every charge and Virtual Switch setting, can be edited without it.

## 7. The BMS-gate hypothesis (HYPOTHESIS)

After the System A and System D installs stored correctly and did not start, we diffed the full live
runtime state of a running system against a non-starter. The one discriminator we could not remove was
battery data on the CAN bus: both runners had a live BMS; System A's CAN bus had been physically broken since
2026-07-20 (no RX packets, error-passive transmitter), and System D had no BMS connected then. Both
non-starters sat with `SwitchoverInfo/Connecting = 1`, main state 2, zero errors. Things we falsified as
the blocker: the file bytes (stable across cold boot), GX grid-metering settings (fixed, no change),
DVCC on or off, every restart lever.

System A now runs ESS after the installer's GUI session on a repaired bus. That is consistent with the
hypothesis and does not test it, because the file was GUI-authored. The clean test would be uploading a
transformed file to a healthy-BMS system, and we have not done it.

What the 2026-09-04 cycle adds: a transformed file (the system's own ESS download in upload form) started
ESS on System D, whose CAN-bus BMS was connected and reporting by then. That is consistent with the
hypothesis and does not isolate it: the same test on a system without a BMS has not been run. What the
cycle does rule out is the alternative that our upload-form files were structurally unable to start an
install; they were not.

## 8. Removing and reinstalling an assistant by file (`mk2vsc assistant`)

```
mk2vsc assistant remove    <fresh download>.rvms -o remove.rvms    --resets-the-vebus
mk2vsc assistant reinstall <earlier download with the assistant>.rvms -o reinstall.rvms --resets-the-vebus
```

`remove` takes a fresh device download whose inverters carry an assistant and writes an upload-form file
with the assistant flag cleared, the grid code and its words (81, 128, 190, 191) cleared, and an empty
assistant area. `reinstall` takes an earlier download of the same system that had the assistant and writes
it in upload form; settings, grid code and records travel with it. Both, uploaded, reset the VE.Bus.

Both take split-phase pairs only: two inverters whose blocks sit in slots (phase byte `00`, unit 0) and (`86`,
unit 1), the shape of every system they were derived on and run on. Any other file is refused, saying so and
naming its flags and phase bytes (`units.split_phase_pair_refusal`). That includes two-phase pairs, which carry
the same assistant flags e4/e5 with phase byte `04` or `08` and whose records follow the same template
(mk2vsc-73), split-phase pairs in another phase mode (phase byte other than `86`), single units and three-phase
systems. Whether the transforms are right for those shapes is Unknown: no file built for one has been uploaded.
The experimental graft takes the same shape only.

What happens on upload, as observed on System D on 2026-09-04, is the device's normal behaviour for any
assistant change and is not specific to files from this toolkit: a file saved from VEConfigure's GUI goes
through the same reset and the same delays. The dialog shows "Configuring, Status: Resetting VE.Bus
products" for one to five minutes and then usually ends in "Error 1303, VRM connection stopped
responding", although the device has completed; downloads fail for about five minutes ("Cannot
find VE.Bus system", Error 745); GX-based monitoring shows the site disconnected and stale inverter
states in that window. Judge the result by a fresh download (`mk2vsc verify` against the file you
uploaded) and by the GX's assistant list per device (VRM diagnostics "Device N assistant list": empty
after a removal, populated after a reinstall). Build the file on a fresh download and upload it soon
after: archived files have been refused with mk2vsc-36, and the cause is Unknown (docs/ERRORS.md).

Preconditions: a system nobody depends on for the duration, someone able to power-cycle the inverters if
the bus does not come back, battery well charged, grid present, and the reinstall file ready before the
removal. Recovery order if a step goes wrong: upload the reinstall file; GX reboot; physical power cycle
(confirm the VE.Bus service went silent); reinstall again.

What this toolkit still does not do:

- Edit an assistant program. The cut-off edits in section 4 were built outside this repository; mk2vsc checks the
  program checksum of every file it validates, qualifies or reinstalls from (section 1).
- Install an assistant on a system that never had one. The records are a fixed template on Systems A to D and
  differ on other systems (section 2); a
  GUI install also normalises a set of settings and writes the grid code; no by-file install of that kind
  has run. The graft stays under `mk2vsc.experimental`, gated, with docs/ESS_INJECTION.md as the record.
- Treat upload-form files as an input for settings edits. The writer refuses them; edit the device-form
  download and let `mk2vsc assistant` build the upload form.
- Anything involving the grid-code password. `reinstall` carries the grid code the system already had.

## 9. What a contributor could safely investigate offline

- The record body: compare the 704 and 1152 byte bodies across the fixtures (Systems A to E and G), and the
  other lengths of Systems F and H (section 2); locate the embedded parameters (48.00 V is `c0 12`, 10 % is `0a 00`) and see
  whether they track the ESS settings shown on the GX.
- What the id in the tail's trailer names (section 2), and the `ff 00 00` that closes the device-form ESS tail.
- Assistant records on other topologies: Systems F, G and H carry one record per block, its length set by the
  unit's role (section 2), and files run outside the repository carry other lengths, up to 2048 bytes. Which
  assistant each length is remains open. docs/donate.md says how to send such a file.
- Files with other assistants (AC PV, generator start/stop, relay assistants) to see how the record
  length and body identify the assistant.
- A GUI export and its post-upload device download, from a session where exactly one thing was changed.
  Pairs like that are what moved this project forward; see docs/QA.md on contributing fixtures.
