"""
Per-inverter block model: the layout of a ``BareSettingData`` section.

All offsets in this module are **relative to the section's name start** (the ``B`` of
``BareSettingData``), because that is how every prior note, tool, and change record in this project
addressed them.  ``Section.name_start`` converts to an absolute file offset.

Layout of a device-form block (what VRM's Remote VEConfigure *download* produces)::

    +0x00  "BareSettingData"                       15 bytes, section name
    +0x0f  u32 next-section pointer                (see sections.py)
    +0x13  u32  = 3                                constant 3 in every corpus block (bolchisb/openveconfig:
                                                   the section's version)
    +0x17  u32  per-unit constant                  one value per unit; bytes +0x18..0x19 track the serial's date
                                                   code, NOT firmware (openveconfig: the VE.Bus long ID)
    +0x1b  u32  firmware word                      low 24 bits = the seven-digit VE.Bus firmware number
                                                   (2729560 == "v560" in VRM on the corpus); the high byte is
                                                   0 on every corpus block and is reported separately
                                                   (``firmware_word_high_byte``, docs/FORMAT.md 3.3)
    +0x1f  ...  header bytes, docs/FORMAT.md 3.1 (tests/test_unit_header.py)
    +0x35  u8   phase byte       00 / 86 on a split-phase pair; 00 / 04 / 08 on three-phase files (L1/L2/L3);
                                 00 on a single unit
    +0x36  u8   assistant flag   high nibble f = no assistant, e = assistant present;
                                 low nibble = a phase/role code (4|5 split-phase pair, 8|9|a three-phase, 0 single)
    +0x37  u8   unit index       0 / 1 on a pair; 0..n-1 on three-phase files; 0 on a single unit
    +0x3a  ASCII serial number  "HQ..."            11 characters, zero padded
    +0x45  10 zero bytes                            (upload form: a 16-byte blob + 4 zeros instead; +10 shift)
    +0x4f  u32 unix timestamp of file generation    new on every download; NOT an acceptance gate (docs/FORMAT.md 3.2)
    +0x53  u32 = 0
    +0x57  u16 = 0x0180                             unknown, constant
    +0x59  u16[192] VE.Bus settings array           setting ID n at +0x59 + 2n   (see fields.py);
                                                    190/191 are the grid-code LOM words (ff ff / f5 ff ...)
    +0x1d9 assistant area                           u16 length | body | tail;  bare: 00 00 ff 00 0b
    ...    u32 checksum                              last 4 bytes of the section

Upload form (what the VEConfigure/System Configurator GUI *writes* for upload) inserts 16 bytes at
+0x45 (12 constant bytes + a u32 export timestamp) followed by 4 zero bytes, in place of the 10 zeros,
so every later offset shifts by +10: settings start at +0x63 and the save timestamp sits at +0x59.
Device downloads never carry that blob (zeros).  The GUI also writes assistant records in a compact form
(no 0xff padding runs); the device stores them padded.  See docs/FORMAT.md.
"""
from __future__ import annotations

import datetime as _dt
import re
import struct
from dataclasses import dataclass
from typing import Dict, List, Optional

from .sections import RvmsFile, Section, SECTION_DATA, SECTION_INFO, SectionTooShort, UnsupportedLayout, NoInverterBlocks, DuplicateSerials
from .schema import check_payload as _check_schema_payload, schema_of as _schema_of

SERIAL_RE = re.compile(rb"HQ[0-9A-Z]{8,12}")

OFF_NEXT_PTR = 0x0F
OFF_HEADER_CONST = 0x13
OFF_UNIT_CONST = 0x17
OFF_FIRMWARE = 0x1B
OFF_FIRMWARE_2 = 0x22   # the second firmware word; names the file's schema on every block read
OFF_UNITS_PER_PHASE = 0x2F   # units on the block's phase, on the phase master; 0xff on the others
OFF_UNITS_PER_PHASE_2 = 0x30  # the same byte again on every block read
OFF_UNIT_MASK = 0x31     # one bit per unit in the system
OFF_SLOT_A = 0x35        # phase byte
OFF_ASSISTANT_FLAG = 0x36
OFF_SLOT_B = 0x37        # unit index
FIRMWARE_MASK = 0xFFFFFF  # the seven-digit firmware number never needs bits 24..31 (9,999,999 < 2**24)
OFF_SERIAL_LEN = 0x38   # u16 length of the serial that follows
OFF_SERIAL = 0x3A
SERIAL_LEN = 11
HEADER_WORD = 3          # the u32 at +0x13 on every block we have read
SETTINGS_LEN_WORD = 2 * 192   # 0x0180: the u16 just before the settings array is the array's length in bytes
UPLOAD_BLOB_PREFIX = bytes.fromhex("010008004a3981804e93d70c")   # every upload-form block we have read
OFF_BLOB = 0x45          # 10 zero bytes (device form) or 16-byte blob + 4 zeros (upload form)
OFF_SAVE_TS_DEVICE = 0x4F
OFF_SETTINGS_DEVICE = 0x59
UPLOAD_SHIFT = 10
# The shorter block header: two bytes fewer before the unit-count field, so every field this module names from the
# phase byte on sits two bytes earlier (settings at +0x57).  Observed on one format 1.30 download attached to
# mk2vsc-70, in device form only.  Told apart by the u16 at +0x26, the number of header bytes that follow it before
# the byte at +0x2e (jonrisby, mk2vsc-70): 6 on every corpus block, 4 on the shorter header.  Not by the file's
# version string.
SHORT_HEADER_SHIFT = -2
OFF_EXT_LEN = 0x26
SHIFT_BY_EXT_LEN = {6: 0, 4: SHORT_HEADER_SHIFT}   # the two declared lengths read; any other is refused
N_SETTINGS = 192          # settings 0..191 precede the assistant area; the schema has 192 records too
PREFIX_LEN = 15 + 4       # name + next pointer: the bytes of ``raw`` before the payload
SETTINGS_END_DEVICE = OFF_SETTINGS_DEVICE + 2 * N_SETTINGS          # 0x1d9: first byte after the settings array
MIN_PAYLOAD_DEVICE = SETTINGS_END_DEVICE - PREFIX_LEN               # 454: payload bytes the fixed layout reads

ASSISTANT_FLAGS = {0xE4, 0xE5}   # the split-phase pair values the writer-side tools (assistant, upload_form) handle
BARE_FLAGS = {0xF4, 0xF5}
# (phase byte, unit index) of the two blocks of every split-phase pair in the corpus: the only shape the assistant
# transforms (assistant, upload_form, experimental.ess_graft) were derived on and run on hardware.
SPLIT_PHASE_PAIR_SLOTS = ((0x00, 0), (0x86, 1))

# Phase byte (+0x35) labels.  Observed: 00 on every single-unit block; 00 / 86 on the two blocks of a split-phase
# pair (Systems A to D), 00 / c6 on the Quattro pair (System I); 00 / 04 / 08 on three-phase files, cycling with the
# unit index; 00 / 04 or 00 / 08 on the two-phase pair (System E).  Inferred: the L1/L2/L3 reading, and O1LER's
# (mk2vsc-70): the low nibble is the angle in 30-degree steps, bits 6-7 the phase mode (docs/FORMAT.md 3.1.1).
# 06, 84 and 88 are seen only in the System Configurator demo files of System L (.vsc and .vms; mk2vsc/vsc.py).
PHASE_LABELS = {0x00: "L1", 0x04: "L2", 0x08: "L3", 0x06: "L2 (split-phase)", 0x86: "L2 (split-phase)",
                0xC6: "L2 (split-phase)", 0x84: "L2", 0x88: "L3"}
PHASE_MODES = {0x00: "fixed", 0x80: "floating", 0xC0: "floating with return"}   # phase byte bits 7 and 6


def split_phase_pair_refusal(units) -> Optional[str]:
    """Why the assistant transforms do not take these blocks, or None when they are a split-phase pair.

    Removal, reinstall and the upload-form conversion were derived on, and run on, split-phase pairs only (two
    inverters in slots (00, 0) and (86, 1); System D, 2026-09-04).  Two-phase pairs carry the same flags e4/e5
    with phase byte 04 or 08 (mk2vsc-73), and split-phase pairs in other modes carry other phase bytes, so the
    flags alone do not identify the shape.  The transforms also write header bytes at the corpus header's offsets,
    so blocks with the shorter header are refused here too.  Whether the blocks carry an assistant is a separate
    check."""
    if any(u.header_shift for u in units):
        return ("the assistant transforms are derived and tested on the corpus block header only; this file's blocks "
                "have the header two bytes shorter (docs/FORMAT.md 3.1)")
    if sorted(u.slot for u in units) == sorted(SPLIT_PHASE_PAIR_SLOTS):
        return None
    flags = " ".join(f"{u.assistant_flag:02x}" for u in units)
    phases = " ".join(f"{u.phase_byte:02x}" for u in units)
    return (f"the assistant transforms are derived and tested on split-phase pairs only (two inverters, phase bytes "
            f"00 and 86); this file has {len(units)} inverter(s) with flags {flags} and phase bytes {phases}")


def high_byte_note(high: int) -> str:
    """The text `census` and `show` append to a firmware number when the stored word carries a non-zero high
    byte (docs/FORMAT.md 3.3).  Empty when it is zero, so corpus output is unchanged."""
    return f" (word high byte 0x{high:02x})" if high else ""


def firmware_note(u: "UnitBlock") -> str:
    """What `census` and `show` append to the firmware number at +0x1b: the word's high byte when set, and the
    second firmware word at +0x22 when it differs (docs/FORMAT.md 3.1, 3.3).  Empty on Systems A to D."""
    second = f" (+0x22: {u.firmware_version_2})" if u.firmware_version_2 != u.firmware_version else ""
    return high_byte_note(u.firmware_word_high_byte) + second

# Byte offsets (device form) that change on a re-save with NO setting change.  Never treat as settings.
VOLATILE_DEVICE = {OFF_NEXT_PTR, OFF_NEXT_PTR + 1, OFF_SAVE_TS_DEVICE, OFF_SAVE_TS_DEVICE + 1,
                   OFF_SAVE_TS_DEVICE + 2, OFF_SAVE_TS_DEVICE + 3}


@dataclass
class UnitBlock:
    """A view over one ``BareSettingData`` section with named accessors."""

    section: Section
    index: int  # position in the file (0-based); NOT stable across downloads, use serial

    def __post_init__(self):
        # Every fixed-offset read below ends at the settings array; refuse a block that cannot hold it, by name,
        # instead of failing inside ``struct`` (see docs/ERRORS.md, SectionTooShort).
        self._header_shift = 0
        what = SECTION_DATA.decode() + f" (inverter block {self.index})"
        have = len(self.section.payload)
        if len(self.raw) < OFF_SETTINGS_DEVICE + UPLOAD_SHIFT:     # too short to hold even the header we check
            raise SectionTooShort(what, have, MIN_PAYLOAD_DEVICE,
                                  f"the {N_SETTINGS}-entry settings array at +0x{OFF_SETTINGS_DEVICE:x} from the name "
                                  f"start, then the assistant area and the checksum")
        self._check_layout(what)
        need = MIN_PAYLOAD_DEVICE + self.shift + self.header_shift
        if have < need:
            raise SectionTooShort(what, have, need,
                                  f"the {N_SETTINGS}-entry settings array at +0x{self.settings_offset:x} from the name start, "
                                  f"then the assistant area and the checksum")

    def _check_layout(self, what: str) -> None:
        """Refuse a header that does not match a layout we have read (docs/FORMAT.md 3.1): the header word, the
        declared length at +0x26, the length-prefixed serial where that length puts it, the form marker and the
        length word in front of the settings array.  All five hold on every block in the corpus; a block that fails
        one would otherwise be read at the wrong offset and return wrong settings with valid checksums (mk2vsc-70).
        The declared length tells the shorter header (``SHORT_HEADER_SHIFT``) from the corpus one, and the serial
        must agree with it; the shorter header is read in device form only."""
        if self.u32(OFF_HEADER_CONST) != HEADER_WORD:
            raise UnsupportedLayout(what, f"header word at +0x{OFF_HEADER_CONST:x} must be {HEADER_WORD}",
                                    str(self.u32(OFF_HEADER_CONST)))
        declared = self.u16(OFF_EXT_LEN)
        if declared not in SHIFT_BY_EXT_LEN:
            raise UnsupportedLayout(what, f"the header length at +0x{OFF_EXT_LEN:x} must be 6 (the corpus header) or 4 "
                                    f"(the shorter header); mk2vsc places every field after it by that length",
                                    str(declared))
        shift = SHIFT_BY_EXT_LEN[declared]
        if not (self.u16(OFF_SERIAL_LEN + shift) == SERIAL_LEN
                and self.raw[OFF_SERIAL + shift: OFF_SERIAL + shift + 2] == b"HQ"):
            raise UnsupportedLayout(what, f"an {SERIAL_LEN}-character serial must start at +0x{OFF_SERIAL + shift:x}, "
                                    f"after its length at +0x{OFF_SERIAL_LEN + shift:x}, where the header length "
                                    f"{declared} at +0x{OFF_EXT_LEN:x} puts it",
                                    self.raw[OFF_SERIAL_LEN + shift - 2: OFF_SERIAL + shift + 4].hex(" "))
        self._header_shift = shift
        at = OFF_BLOB + self._header_shift
        blob = self.raw[at: at + len(UPLOAD_BLOB_PREFIX)]
        if any(blob[:10]) and (blob != UPLOAD_BLOB_PREFIX or self._header_shift):
            raise UnsupportedLayout(what, f"+0x{at:x} must hold 10 zero bytes (device form)"
                                    + (f" or the GUI blob {UPLOAD_BLOB_PREFIX.hex()} (upload form)" if not self._header_shift
                                       else "; an upload-form block with the shorter header has not been seen"),
                                    blob.hex())
        if self.u16(self.settings_offset - 2) != SETTINGS_LEN_WORD:
            raise UnsupportedLayout(what, f"the settings array's length word 0x{SETTINGS_LEN_WORD:04x} must sit at "
                                    f"+0x{self.settings_offset - 2:x}", f"0x{self.u16(self.settings_offset - 2):04x}")

    # ------------------------------------------------------------- raw helpers
    @property
    def raw(self) -> bytes:
        """Bytes from the name start (``B``) to the end of the section (checksum inclusive)."""
        return self.section.raw[2:]

    def u8(self, off: int) -> int:
        return self.raw[off]

    def u16(self, off: int) -> int:
        return struct.unpack_from("<H", self.raw, off)[0]

    def u32(self, off: int) -> int:
        return struct.unpack_from("<I", self.raw, off)[0]

    @property
    def length(self) -> int:
        """Length in the first-generation convention (``B`` to next ``B``): section minus its prefix
        plus the following prefix.  Bare pairs read 0x1e4 / 0x1e2 in this convention."""
        return len(self.raw) + 2 if not self.is_last else len(self.raw)

    is_last: bool = False

    # ------------------------------------------------------------- identity
    @property
    def header_shift(self) -> int:
        """0 for the corpus header; ``SHORT_HEADER_SHIFT`` (-2) for the shorter one, whose named fields from the
        phase byte on all sit two bytes earlier (docs/FORMAT.md 3.1)."""
        return self._header_shift

    @property
    def serial(self) -> str:
        m = SERIAL_RE.search(self.raw[OFF_SERIAL + self.header_shift: OFF_SERIAL + self.header_shift + 16])
        if not m:
            m = SERIAL_RE.search(self.raw[: 0x80])
        return m.group().decode() if m else "?"

    @property
    def firmware_word(self) -> int:
        """The u32 at +0x1b as stored."""
        return self.u32(OFF_FIRMWARE)

    @property
    def firmware_version(self) -> int:
        """The seven-digit VE.Bus firmware number: the low 24 bits of the firmware word (``FIRMWARE_MASK``)."""
        return self.firmware_word & FIRMWARE_MASK

    @property
    def firmware_version_2(self) -> int:
        """The low 24 bits of the second firmware word at +0x22.  Equal to ``firmware_version`` on most blocks; where
        they differ (System I, System G's first and third block, the first part of System J) it is +0x22 that names
        the firmware of one of the file's ``BareSettingInfo`` sections, on every block read (docs/FORMAT.md 3.1)."""
        return self.u32(OFF_FIRMWARE_2) & FIRMWARE_MASK

    @property
    def firmware_word_high_byte(self) -> int:
        """Bits 24..31 of the firmware word: 0 on every corpus block; 0xc7 on one GUI-saved three-unit file seen
        outside the corpus (docs/FORMAT.md 3.3).  Not part of the firmware number."""
        return self.firmware_word >> 24

    @property
    def unit_constant(self) -> int:
        return self.u32(OFF_UNIT_CONST)

    @property
    def assistant_flag(self) -> int:
        return self.u8(OFF_ASSISTANT_FLAG + self.header_shift)

    @property
    def has_assistant_flag(self) -> bool:
        """High nibble ``e`` of the flag byte: the block is configured for an assistant.

        Observed across the corpus (e4/e5, f4/f5) and the single-unit, parallel and three-phase files run
        through tools/validate_dir.py (e0, f0, e8, e9, ea): ``f`` on every bare block, and ``e`` on every
        block that carries assistant records.  ``e`` does NOT imply records: the corpus also holds ``e``
        blocks whose area is a failed-install stub, an empty container, or empty (the 2026-08 stub downloads;
        tests/test_claims.py).  For what the area actually holds, read
        ``assistants.parse_assistant_area(u)["kind"]``; the diagnose rules and the writer's stub guard do.
        """
        return (self.assistant_flag >> 4) == 0xE

    @property
    def phase_byte(self) -> int:
        return self.u8(OFF_SLOT_A + self.header_shift)

    @property
    def unit_index(self) -> int:
        return self.u8(OFF_SLOT_B + self.header_shift)

    @property
    def units_per_phase(self) -> Optional[int]:
        """+0x2f: the number of units on the block's phase, on that phase's master; ``None`` on the other units of
        the phase, which carry 0xff there.  +0x30 holds the same byte on every block read (docs/FORMAT.md 3.1;
        O1LER, mk2vsc-70)."""
        v = self.u8(OFF_UNITS_PER_PHASE + self.header_shift)
        return None if v == 0xFF else v

    @property
    def unit_mask(self) -> int:
        """+0x31: one bit per unit in the VE.Bus system, ``(1 << units) - 1`` on every block read (docs/FORMAT.md 3.1)."""
        return self.u8(OFF_UNIT_MASK + self.header_shift)

    @property
    def slot(self) -> tuple:
        """``(phase_byte, unit_index)``: the pair as the blocks are keyed by ``upload_form`` and the graft."""
        return (self.phase_byte, self.unit_index)

    @property
    def phase_label(self) -> str:
        return PHASE_LABELS.get(self.phase_byte, f"?0x{self.phase_byte:02x}")

    @property
    def phase_angle(self) -> int:
        """The angle of the unit's phase in degrees: the phase byte's low nibble in 30-degree steps (0 L1, 120, 180 the
        split-phase leg, 240).  Observed on every block of Systems A to I (docs/FORMAT.md 3.1.1; O1LER, mk2vsc-70)."""
        return (self.phase_byte & 0x0F) * 30

    @property
    def phase_mode(self) -> Optional[str]:
        """The phase mode System Configurator sets, from the phase byte's bits 6 and 7: ``fixed``, ``floating`` or
        ``floating with return``; ``None`` on an L1 unit, which carries no mode bits (docs/FORMAT.md 3.1.1)."""
        if not self.phase_angle:
            return None
        return PHASE_MODES.get(self.phase_byte & 0xC0, f"?0x{self.phase_byte & 0xC0:02x}")

    @property
    def phase_summary(self) -> str:
        """``L2, unit 1`` style text for reports: the phase label and the unit index, from +0x35 and +0x37."""
        return f"{self.phase_label}, unit {self.unit_index}"

    # ------------------------------------------------------------- form
    @property
    def is_upload_form(self) -> bool:
        """True when the 16-byte GUI export blob is present at +0x45 (VEConfigure/GUI output)."""
        at = OFF_BLOB + self.header_shift
        return any(self.raw[at: at + 10])

    @property
    def shift(self) -> int:
        return UPLOAD_SHIFT if self.is_upload_form else 0

    @property
    def settings_offset(self) -> int:
        return OFF_SETTINGS_DEVICE + self.header_shift + self.shift

    @property
    def save_timestamp(self) -> int:
        return self.u32(OFF_SAVE_TS_DEVICE + self.header_shift + self.shift)

    @property
    def save_datetime(self) -> Optional[_dt.datetime]:
        t = self.save_timestamp
        if 946684800 < t < 4102444800:
            return _dt.datetime.fromtimestamp(t, _dt.timezone.utc)
        return None

    @property
    def export_timestamp(self) -> Optional[int]:
        """Upload-form only: the u32 at +0x51 (last 4 bytes of the 16-byte blob)."""
        if not self.is_upload_form:
            return None
        return self.u32(OFF_BLOB + 12)

    # ------------------------------------------------------------- settings array
    def setting_offset(self, setting_id: int) -> int:
        if not 0 <= setting_id < N_SETTINGS:
            raise IndexError(f"setting id {setting_id} outside 0..{N_SETTINGS-1}")
        return self.settings_offset + 2 * setting_id

    def setting(self, setting_id: int) -> int:
        return self.u16(self.setting_offset(setting_id))

    def settings(self) -> List[int]:
        base = self.settings_offset
        return list(struct.unpack_from(f"<{N_SETTINGS}H", self.raw, base))

    @property
    def assistant_area_offset(self) -> int:
        return self.settings_offset + 2 * N_SETTINGS

    @property
    def assistant_area(self) -> bytes:
        """Bytes after the settings array up to (excluding) the checksum."""
        return self.raw[self.assistant_area_offset: len(self.raw) - 4]

    # ------------------------------------------------------------- summary
    def summary(self) -> Dict:
        return {
            "serial": self.serial,
            "index": self.index,
            "length": self.length,
            "form": "upload" if self.is_upload_form else "device",
            "header_shift": self.header_shift,
            "assistant_flag": f"{self.assistant_flag:02x}",
            "assistant_present": self.has_assistant_flag,
            "slot": self.slot,
            "phase": self.phase_label,
            "phase_angle": self.phase_angle,
            "phase_mode": self.phase_mode,
            "unit_index": self.unit_index,
            "firmware": self.firmware_version,
            "firmware_2": self.firmware_version_2,
            "firmware_word_high_byte": self.firmware_word_high_byte,
            "unit_constant": f"{self.unit_constant:08x}",
            "save_time_utc": self.save_datetime.isoformat() if self.save_datetime else None,
            "assistant_area_bytes": len(self.assistant_area),
            "checksum_ok": self.section.checksum_ok,
        }


def check_layout(f: RvmsFile) -> None:
    """Raise ``SectionTooShort`` if any section that parsed is too short for the layout mk2vsc reads:
    the ``BareSettingInfo`` schema (192 records) and every ``BareSettingData`` block (the settings array);
    ``ConflictingSchemas`` if the file carries several schemas whose records differ;
    ``UnsupportedLayout`` if a block's header is not one mk2vsc reads; ``NoInverterBlocks`` if there is no block;
    ``DuplicateSerials`` if two blocks carry one serial.
    A file with no ``BareSettingInfo`` at all is left to the callers' existing no-schema handling."""
    infos = [s for s in f.sections if s.name == SECTION_INFO]
    for s in infos:
        _check_schema_payload(s.payload)
    if len(infos) > 1:
        _schema_of(f)                     # ConflictingSchemas when their records differ
    if not unit_blocks(f):
        raise NoInverterBlocks()
    units_by_serial(f)                    # DuplicateSerials


def unit_blocks(f: RvmsFile) -> List[UnitBlock]:
    units = [s for s in f.sections if s.name == SECTION_DATA]
    out = []
    for i, s in enumerate(units):
        out.append(UnitBlock(section=s, index=i, is_last=(s is f.sections[-1])))
    return out


def units_by_serial(f: RvmsFile) -> Dict[str, UnitBlock]:
    """Blocks keyed by inverter serial.  Block ORDER is not stable across downloads of the same
    system (proven 2026-07-24); always compare by serial."""
    d: Dict[str, UnitBlock] = {}
    for u in unit_blocks(f):
        if u.serial in d:
            raise DuplicateSerials(u.serial)
        d[u.serial] = u
    return d
