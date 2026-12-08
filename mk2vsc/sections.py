"""
Section-level parser and serializer for Victron VEConfigure ``.rvms`` files.

Observed file grammar (every file in the 92-file corpus, no exceptions)::

    file     := magic section*
    magic    := u16 name_len | "VEConfig setting section file"          (29 bytes, no pointer, no checksum)
    section  := u16 name_len | name | u32 next | payload | u32 checksum
    next     := absolute file offset of the NEXT section's u16 prefix; == file length for the last section
    checksum := 32-bit little-endian word sum over [section_start, checksum_start), mod 2**32.
                A trailing partial word (span not a multiple of 4) is zero-padded on the high side.

Sections seen, in this order in every corpus file (a file from another system carries a second
``BareSettingInfo`` after its first block; ``schema.schema_of``)::

    Mk2vscInfo       payload: u32 (=1) | u16 len | "1.33"          -- format/tool version
    BareSettingInfo  payload: 4001 bytes (0xfa1) on Systems A to D, one per firmware (a template/schema)
    BareSettingData  one per inverter in the VE.Bus system (our systems are pairs -> two sections)

Checking aid: the first word of a ``BareSettingData`` section, read from its length prefix, is
``0f 00 42 61``; a sum that starts at the ``B`` instead must add that word (``0x6142000F``) to agree.

This module does not know what the payloads mean.  See ``units.py`` for the per-inverter block layout
and ``fields.py`` for the settings table.
"""
from __future__ import annotations

import struct
from dataclasses import dataclass, field
from typing import List, Optional

MAGIC = b"VEConfig setting section file"
SECTION_MK2 = b"Mk2vscInfo"
SECTION_INFO = b"BareSettingInfo"
SECTION_DATA = b"BareSettingData"
SECTION_VSC = b"BareSettingDataInfo"     # the one settings section of a VEConfigure settings file (.vsc); vsc.py


class RvmsParseError(ValueError):
    """The bytes do not follow the observed section grammar."""


class SectionTooShort(RvmsParseError):
    """A section parsed, but its payload is shorter than the fixed layout mk2vsc reads from it.

    Raised by ``schema.parse_schema`` (``BareSettingInfo``) and by ``units.UnitBlock`` (``BareSettingData``),
    and by ``units.check_layout`` on a whole file.  ``section`` names the section, ``found`` is the payload
    length in bytes, ``needed`` the payload length the layout requires.  A subclass of ``RvmsParseError`` so
    every reader that refuses unparseable files refuses these the same way.
    """

    def __init__(self, section: str, found: int, needed: int, detail: str = ""):
        self.section, self.found, self.needed, self.detail = section, found, needed, detail
        msg = (f"{section} payload is {found} bytes; the layout mk2vsc reads needs at least {needed}"
               + (f" ({detail})" if detail else "")
               + ". The file may be from a tool or firmware version mk2vsc has not seen; see docs/ERRORS.md, SectionTooShort.")
        super().__init__(msg)

    def __reduce__(self):
        return (SectionTooShort, (self.section, self.found, self.needed, self.detail))


class UnsupportedLayout(RvmsParseError):
    """A ``BareSettingData`` block parsed, but its header does not match a layout mk2vsc reads.

    Raised by ``units.UnitBlock`` before any setting is read, so no reader returns values from a block whose
    settings array it cannot place.  ``section`` names the block, ``check`` the header check that failed and
    ``found`` what the block holds there.  A subclass of ``RvmsParseError``.
    """

    def __init__(self, section: str, check: str, found: str):
        self.section, self.check, self.found = section, check, found
        super().__init__(f"{section}: {check}; found {found}. mk2vsc reads only header layouts it has seen, so it "
                         "refuses this block rather than guess where its settings are; see docs/ERRORS.md, "
                         "UnsupportedLayout.")

    def __reduce__(self):
        return (UnsupportedLayout, (self.section, self.check, self.found))


class ConflictingSchemas(RvmsParseError):
    """The file carries more than one ``BareSettingInfo`` section and their records differ.

    Raised by ``schema.schema_of`` and ``units.check_layout``.  Nothing in a block says which schema it follows
    (mk2vsc-72), so mk2vsc refuses the file rather than decode or range-check a block against the wrong one.
    ``firmwares`` lists each section's firmware number, ``settings`` the setting ids whose records differ.
    """

    def __init__(self, firmwares: tuple, settings: tuple):
        self.firmwares, self.settings = tuple(firmwares), tuple(settings)
        shown = ", ".join(str(s) for s in self.settings[:10]) + (" ..." if len(self.settings) > 10 else "")
        super().__init__(f"the file carries {len(self.firmwares)} BareSettingInfo sections (firmware "
                         f"{', '.join(str(x) for x in self.firmwares)}) whose records differ at setting(s) {shown}; "
                         "nothing in a block says which one it follows, so mk2vsc refuses the file rather than decode "
                         "against the wrong one; see docs/ERRORS.md, ConflictingSchemas.")

    def __reduce__(self):
        return (ConflictingSchemas, (self.firmwares, self.settings))


class ConcatenatedConfigurations(RvmsParseError):
    """The file holds several complete configurations one after the other, each with its own magic header.

    Raised by ``RvmsFile.parse`` when the section walk meets a second ``VEConfig setting section file`` header.
    A VRM download made during a firmware update has this shape (mk2vsc-70).  mk2vsc reads one configuration per
    file, so it refuses rather than read the first and drop the rest.  ``starts`` lists the offset of every
    header in the file.
    """

    def __init__(self, starts: tuple):
        self.starts = tuple(starts)
        super().__init__(f"the file holds {len(self.starts)} configurations one after the other, each with its own "
                         f"'VEConfig setting section file' header (at {', '.join(f'{s:#x}' for s in self.starts)}). "
                         "A VRM download made during a firmware update has this shape. mk2vsc reads one configuration "
                         "per file, so it refuses this one rather than read only the first; see docs/ERRORS.md, "
                         "ConcatenatedConfigurations.")

    def __reduce__(self):
        return (ConcatenatedConfigurations, (self.starts,))


class NoInverterBlocks(RvmsParseError):
    """The file's sections parse, but none is a ``BareSettingData`` block, so it holds no inverter's settings.

    Raised by ``units.check_layout``, so every reader that reports or judges settings refuses the file by name
    instead of printing an empty table or passing a check over zero inverters; ``validate`` still reports the
    container and its checksums.
    """

    def __init__(self):
        super().__init__("the file carries no BareSettingData section, so it holds no inverter's settings to read or "
                         "check; see docs/ERRORS.md, NoInverterBlocks.")

    def __reduce__(self):
        return (NoInverterBlocks, ())


class DuplicateSerials(RvmsParseError):
    """Two inverter blocks of the file carry the same serial.

    Raised by ``units.check_layout`` and ``units.units_by_serial``.  mk2vsc compares, checks and edits blocks by
    serial, because block order is not stable between downloads; with two blocks of one serial it would have to
    guess which is which.  Every file we hold has one block per serial.
    """

    def __init__(self, serial: str):
        self.serial = serial
        super().__init__(f"two inverter blocks carry the serial {serial}; mk2vsc tells blocks apart by serial, so it "
                         "does not read or edit this file; see docs/ERRORS.md, DuplicateSerials.")

    def __reduce__(self):
        return (DuplicateSerials, (self.serial,))


class SavedSettingsFile(RvmsParseError):
    """The file is a VEConfigure settings file (``.vsc``), not a VRM download.

    Raised by ``RvmsFile.parse`` when the file carries a ``BareSettingDataInfo`` section.  A ``.vsc`` uses the same
    container, but one unit's header, schema and settings sit in that one section, with no serial and no
    ``BareSettingData`` block (docs/FORMAT.md 6).  The ``.rvms`` readers and the writer refuse it by name;
    ``mk2vsc.vsc`` reads it, read-only.
    """

    def __init__(self):
        super().__init__("the file is a VEConfigure settings file (.vsc): one unit's settings in a BareSettingDataInfo "
                         "section, not the BareSettingData blocks of a VRM download. mk2vsc reads it with `mk2vsc "
                         "show` and `mk2vsc validate` (read-only) and edits only VRM downloads; see docs/ERRORS.md, "
                         "SavedSettingsFile.")

    def __reduce__(self):
        return (SavedSettingsFile, ())


def sum32_le(data: bytes, start: int = 0, end: Optional[int] = None) -> int:
    """Sum ``data[start:end]`` as 32-bit little-endian words modulo 2**32.

    A trailing partial word is zero-padded on the high side.  This is the integrity function
    VEConfigure uses for every section trailer (validated on all 115 corpus files).
    """
    if end is None:
        end = len(data)
    total = 0
    i = start
    while i < end:
        w = 0
        for j in range(4):
            if i + j < end:
                w |= data[i + j] << (8 * j)
        total = (total + w) & 0xFFFFFFFF
        i += 4
    return total


@dataclass
class Section:
    """One ``u16 len | name | u32 next | payload | u32 checksum`` record.

    Offsets are absolute within the file the section was parsed from.  ``raw`` is the exact bytes
    ``[start, end)`` so that a parsed file can be re-emitted byte-for-byte.
    """

    start: int
    name: bytes
    next_ptr: int
    payload: bytes
    stored_checksum: int
    raw: bytes = field(repr=False)

    @property
    def name_start(self) -> int:
        """Offset of the first byte of the section name (the ``B`` in ``BareSettingData``)."""
        return self.start + 2

    @property
    def payload_start(self) -> int:
        return self.start + 2 + len(self.name) + 4

    @property
    def end(self) -> int:
        return self.start + len(self.raw)

    @property
    def checksum_offset(self) -> int:
        return self.end - 4

    @property
    def computed_checksum(self) -> int:
        return sum32_le(self.raw, 0, len(self.raw) - 4)

    @property
    def checksum_ok(self) -> bool:
        return self.computed_checksum == self.stored_checksum

    @property
    def is_unit(self) -> bool:
        return self.name == SECTION_DATA

    @staticmethod
    def build(name: bytes, next_ptr: int, payload: bytes, start: int) -> "Section":
        """Assemble a section with a freshly computed checksum."""
        head = struct.pack("<H", len(name)) + name + struct.pack("<I", next_ptr)
        body = head + payload
        ck = sum32_le(body)
        raw = body + struct.pack("<I", ck)
        return Section(start=start, name=name, next_ptr=next_ptr, payload=payload, stored_checksum=ck, raw=raw)


@dataclass
class RvmsFile:
    """A parsed ``.rvms``: the magic header plus an ordered list of sections."""

    magic_raw: bytes
    sections: List[Section]
    length: int

    # ------------------------------------------------------------------ parsing
    @classmethod
    def parse(cls, data: bytes) -> "RvmsFile":
        """Parse a VRM download (``.rvms``/``.rvsc``).  Raises ``SavedSettingsFile`` on a ``.vsc``, which shares the
        container but not the layout every reader of this class assumes."""
        f = cls.parse_container(data)
        if any(s.name == SECTION_VSC for s in f.sections):
            raise SavedSettingsFile()
        return f

    @classmethod
    def parse_container(cls, data: bytes) -> "RvmsFile":
        """The section walk alone, for any file in the container (``.rvms``, ``.rvsc`` and ``.vsc``)."""
        if len(data) < 2 + len(MAGIC):
            raise RvmsParseError("file too short to hold the magic header")
        n = struct.unpack_from("<H", data, 0)[0]
        if data[2 : 2 + n] != MAGIC:
            raise RvmsParseError(f"bad magic: {data[2:2+n]!r}")
        pos = 2 + n
        header = data[: 2 + n]
        sections: List[Section] = []
        while pos < len(data):
            if data.startswith(header, pos):
                raise ConcatenatedConfigurations(tuple(_headers_from(data, header, pos)))
            if pos + 2 > len(data):
                raise RvmsParseError(f"truncated section prefix at {pos:#x}")
            nlen = struct.unpack_from("<H", data, pos)[0]
            name = data[pos + 2 : pos + 2 + nlen]
            if nlen == 0 or nlen > 64 or not name.isalnum():
                raise RvmsParseError(f"implausible section name {name[:24]!r}... at {pos:#x} (pointer chain broken?)")
            ptr_at = pos + 2 + nlen
            if ptr_at + 4 > len(data):
                raise RvmsParseError(f"truncated next-pointer for {name!r} at {pos:#x}")
            nxt = struct.unpack_from("<I", data, ptr_at)[0]
            if nxt < ptr_at + 4 + 4 or nxt > len(data):
                raise RvmsParseError(
                    f"section {name!r} at {pos:#x} has next-pointer {nxt:#x} outside [{ptr_at+8:#x}, {len(data):#x}]"
                )
            raw = data[pos:nxt]
            payload = raw[2 + nlen + 4 : -4]
            stored = struct.unpack_from("<I", raw, len(raw) - 4)[0]
            sections.append(Section(start=pos, name=name, next_ptr=nxt, payload=payload, stored_checksum=stored, raw=raw))
            pos = nxt
        return cls(magic_raw=data[: 2 + n], sections=sections, length=len(data))

    @classmethod
    def load(cls, path: str) -> "RvmsFile":
        with open(path, "rb") as fh:
            return cls.parse(fh.read())

    # ------------------------------------------------------------------ queries
    def section(self, name: bytes) -> Section:
        for s in self.sections:
            if s.name == name:
                return s
        raise KeyError(name)

    @property
    def unit_sections(self) -> List[Section]:
        return [s for s in self.sections if s.is_unit]

    @property
    def all_checksums_ok(self) -> bool:
        return all(s.checksum_ok for s in self.sections)

    def checksum_report(self) -> List[tuple]:
        """[(name, start, stored, computed, ok)] for every section."""
        return [(s.name.decode(), s.start, s.stored_checksum, s.computed_checksum, s.checksum_ok) for s in self.sections]

    # ------------------------------------------------------------------ serializing
    def to_bytes(self) -> bytes:
        """Re-emit exactly the bytes that were parsed (no recomputation)."""
        return self.magic_raw + b"".join(s.raw for s in self.sections)

    def rebuild(self, payloads: Optional[List[bytes]] = None) -> "RvmsFile":
        """Return a new file with pointers and checksums recomputed from (possibly replaced) payloads.

        ``payloads`` replaces the payload of each section positionally; ``None`` keeps them.  This is the
        only path that changes file length, so it is what a structure-changing edit must go through.
        """
        if payloads is None:
            payloads = [s.payload for s in self.sections]
        if len(payloads) != len(self.sections):
            raise ValueError("payload count must match section count")
        out: List[Section] = []
        pos = len(self.magic_raw)
        for s, p in zip(self.sections, payloads):
            size = 2 + len(s.name) + 4 + len(p) + 4
            nxt = pos + size
            out.append(Section.build(s.name, nxt, p, pos))
            pos = nxt
        return RvmsFile(magic_raw=self.magic_raw, sections=out, length=pos)

    def fixed(self) -> "RvmsFile":
        """Same content with every checksum recomputed (pointers untouched)."""
        return self.rebuild()


def _headers_from(data: bytes, header: bytes, second: int) -> List[int]:
    """Offsets of the magic header: 0, the one the section walk met at ``second``, and any after it."""
    out, pos = [0], second
    while pos != -1:
        out.append(pos)
        pos = data.find(header, pos + len(header))
    return out


# ---------------------------------------------------------------------- forensic fallback
def scan_unit_blocks(data: bytes) -> List[tuple]:
    """Locate ``BareSettingData`` blocks by string search, ignoring the pointer chain.

    Returns ``[(name_start, end)]`` where ``end`` is the next block's name start or EOF.  This is the
    delimiting convention the first-generation tools used (a "block" runs from ``B`` to the next ``B``,
    so it *includes* the next section's 2-byte length prefix).  Use it only to inspect files whose pointer
    chain is broken; ``RvmsFile.parse`` is authoritative for well-formed files.
    """
    marks = []
    i = data.find(SECTION_DATA)
    while i >= 0:
        marks.append(i)
        i = data.find(SECTION_DATA, i + 1)
    return [(marks[k], marks[k + 1] if k + 1 < len(marks) else len(data)) for k in range(len(marks))]
