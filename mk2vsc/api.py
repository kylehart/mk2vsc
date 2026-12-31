"""
The one-object API.  Everything a first-time user needs, without knowing setting IDs or section layout::

    import mk2vsc
    cfg = mk2vsc.load("download.rvms")
    cfg.units                      # {"HQ0000A0001": <Unit>, "HQ0000A0002": <Unit>}
    cfg["HQ0000A0001"]["absorption"]          # 56.0   (volts)
    cfg.set("absorption", 56.8)               # every inverter (a shared battery wants them equal)
    cfg.set("float", 54.0, serial="HQ0000A0001")
    out = cfg.save()                          # writes download.edited.rvms, never overwrites the input
    cfg.check(absorption=56.8, float=54.0)    # (ok, [(level, message), ...])
    mk2vsc.verify("download.edited.rvms", "redownload.rvms")   # after the VRM upload + re-download

Field names accept the short aliases in ``mk2vsc.fields.ALIASES`` (absorption, float, charge_current,
ac_limit, low_shutdown, vs_entry, vs_return, capacity ...), the full names from the settings table, or
a numeric VE.Bus setting ID.  The lower-level modules (sections, units, writer, diff, qualify) remain
available for anything this facade does not cover.
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Iterable, List, Optional, Tuple

from .sections import RvmsFile
from .units import UnitBlock, units_by_serial, check_layout, firmware_note
from .fields import lookup, Field, CONFIRMED, HIGH, MEDIUM, ALIASES, format_value, fitted, fields_of
from .writer import set_settings, WriteRefused, Edit, untested_on_hardware
from .diff import diff_bytes, FileDiff, render as render_diff
from .qualify import Intent, qualify_bytes
from .assistants import parse_assistant_area
from .schema import schema_of
from .align import check as align_check
from .limits import at_limits

# Human grouping for `show`.  Field names are those in fields.py.
GROUPS: List[Tuple[str, List[str]]] = [
    ("Charger", ["absorption_V", "float_V", "charge_current_A", "charge_characteristic", "repeated_absorption_time",
                 "repeated_absorption_interval", "max_absorption_time", "charge_efficiency"]),
    ("Inverter / AC input", ["inverter_output_V", "output_frequency_Hz", "ac1_input_limit_A", "ac2_input_limit_A", "dc_low_shutdown_V",
                             "dc_low_restart_offset_V"]),
    ("Battery monitor", ["battery_capacity_Ah", "soc_at_bulk_end_pct"]),
    ("Virtual Switch (ignore AC input)", ["vs_dont_ignore_load_above_A", "vs_load_above_for_s", "vs_ignore_load_below_A",
                                          "vs_load_below_for_min", "vs_ignore_ac_below_V", "vs_udc_below_for_s",
                                          "vs_dont_ignore_soc_below_pct", "vs_accept_battery_above_V", "vs_udc_above_for_min",
                                          "aes_low_current_limit_A", "aes_current_hysteresis_A"]),
    ("Grid / ESS related", ["grid_code", "grid_settings_valid_checker_a", "general_grid_settings_int", "grid_settings_valid_checker_b", "flags2", "ubat_dont_charge_V",
                            "inverter_current_limit_during_assist_A"]),
    ("Flag registers", ["flags0", "flags1", "flags2"]),
]
_GROUPED = {n for _, names in GROUPS for n in names}


class Unit:
    """Read-only view of one inverter's settings, by field name, alias, or ID.  ``fields`` is the field table
    fitted to the file's own schema (``fields.fields_of``); without it the fixed table is used."""

    def __init__(self, block: UnitBlock, fields: Optional[Dict[int, Field]] = None):
        self._b = block
        self._fields = fields if fields is not None else fitted(None)
        self.serial = block.serial

    def field(self, key) -> Field:
        """The field as this file decodes it (offset from the file's own schema)."""
        return self._fields[lookup(key).id]

    def __getitem__(self, key) -> object:
        f = self.field(key)
        return f.decode(self._b.setting(f.id))

    def get(self, key, default=None):
        try:
            return self[key]
        except (KeyError, IndexError):
            return default

    def raw(self, key) -> int:
        return self._b.setting(lookup(key).id)

    @property
    def block(self) -> UnitBlock:
        return self._b

    @property
    def assistant(self) -> str:
        return parse_assistant_area(self._b)["summary"]

    @property
    def form(self) -> str:
        return "upload" if self._b.is_upload_form else "device"

    def as_dict(self, include_unknown: bool = False) -> Dict[str, object]:
        out: Dict[str, object] = {}
        for f in self._fields.values():
            if f.id >= 190:
                continue
            if f.confidence in (CONFIRMED, HIGH, MEDIUM) or include_unknown:
                out[f.name] = f.decode(self._b.setting(f.id))
        return out

    def __repr__(self) -> str:
        return f"<Unit {self.serial} absorption={self.get('absorption')} float={self.get('float')} assistant={self.assistant!r}>"


@dataclass
class Config:
    """A parsed file plus pending edits."""

    path: Optional[str]
    data: bytes
    edits: List[Edit] = field(default_factory=list)

    # ----------------------------------------------------------------- reading
    @property
    def file(self) -> RvmsFile:
        return RvmsFile.parse(self.data)

    @property
    def units(self) -> Dict[str, Unit]:
        f = self.file
        fields = fields_of(f)
        return {s: Unit(u, fields) for s, u in units_by_serial(f).items()}

    def __getitem__(self, serial: str) -> Unit:
        return self.units[serial]

    @property
    def serials(self) -> List[str]:
        return sorted(self.units)

    @property
    def valid(self) -> bool:
        return self.file.all_checksums_ok

    @property
    def form(self) -> str:
        forms = {u.form for u in self.units.values()}
        return forms.pop() if len(forms) == 1 else "mixed"

    def value(self, key) -> Dict[str, object]:
        """``{serial: value}`` for one field across all inverters."""
        return {s: u[key] for s, u in self.units.items()}

    def agree(self, key) -> bool:
        return len(set(self.value(key).values())) == 1

    @property
    def untested_on_hardware(self) -> List[str]:
        """How this file differs from the systems every uploaded edit ran on (``writer.untested_on_hardware``);
        empty for those.  Raises ``WriteRefused`` when the writer would refuse the file outright."""
        return untested_on_hardware(self.data)

    # ----------------------------------------------------------------- editing
    def set(self, key, value, serial: Optional[str] = None, **kw) -> List[Edit]:
        """Change one setting on every inverter (default) or on one.  Raises WriteRefused on anything
        outside the proven-safe surface (unknown field, low confidence, implausible value, stub, upload form)."""
        out, edits = set_settings(self.data, [(serial, lookup(key).name, value)], **kw)
        self.data = out
        self.edits.extend(edits)
        return edits

    def set_many(self, changes: Dict[str, object], serial: Optional[str] = None, **kw) -> List[Edit]:
        out, edits = set_settings(self.data, [(serial, lookup(k).name, v) for k, v in changes.items()], **kw)
        self.data = out
        self.edits.extend(edits)
        return edits

    def save(self, path: Optional[str] = None, overwrite: bool = False) -> str:
        """Write the current bytes.  Default name: ``<input>.edited.rvms`` next to the input.  Refuses to
        overwrite the input file or any existing file unless ``overwrite=True``."""
        if path is None:
            if not self.path:
                raise ValueError("no input path; give save(path=...)")
            root, ext = os.path.splitext(self.path)
            path = f"{root}.edited{ext or '.rvms'}"
        if self.path and os.path.abspath(path) == os.path.abspath(self.path):
            raise WriteRefused("refusing to overwrite the input file; keep the download as your rollback")
        if os.path.exists(path) and not overwrite:
            raise WriteRefused(f"{path} exists; pass overwrite=True or choose another name")
        with open(path, "wb") as fh:
            fh.write(self.data)
        return path

    # ----------------------------------------------------------------- checking
    def check(self, agree: bool = True, serials: Optional[Iterable[str]] = None, **expect) -> Tuple[bool, List[Tuple[str, str]]]:
        """Structure + inverter agreement + expected values, e.g. ``cfg.check(absorption=56.8, float=54.0)``."""
        settings = {lookup(k).name: v for k, v in expect.items()}
        intent = Intent(settings=settings, serials=list(serials) if serials else None, require_agreement=agree)
        return qualify_bytes(self.data, intent)

    def diff(self, other: "Config") -> FileDiff:
        return diff_bytes(self.data, other.data)

    def summary(self, include_unknown: bool = False) -> str:
        return render_summary(self, include_unknown)


def load(path: str) -> Config:
    with open(path, "rb") as fh:
        data = fh.read()
    check_layout(RvmsFile.parse(data))   # fail early with a clear parse error (RvmsParseError / SectionTooShort)
    return Config(path=path, data=data)


def loads(data: bytes) -> Config:
    check_layout(RvmsFile.parse(data))
    return Config(path=None, data=data)


def verify(prepared: str, redownload: str) -> Tuple[bool, str]:
    """After an upload: does the device's re-download match what you uploaded, apart from bookkeeping?"""
    return verify_bytes(load(prepared).data, load(redownload).data)


def verify_bytes(prepared: bytes, redownload: bytes) -> Tuple[bool, str]:
    """``verify`` on bytes already in hand (the web page holds files, not paths)."""
    d = diff_bytes(prepared, redownload)
    ok = d.identical or d.only_bookkeeping
    text = render_diff(d)
    if ok:
        text = "VERIFIED: the re-download carries your settings; only pointers, timestamps and checksums differ.\n" + text
    else:
        text = "NOT VERIFIED: the re-download differs in content. Read the lines below before trusting the system.\n" + text
    return ok, text


# ----------------------------------------------------------------------- rendering
def _fmt(f: Field, raw: int) -> str:
    v = f.decode(raw)
    if f.bits:
        on = [f.bits[b] for b in f.bits if raw & (1 << b)]
        return f"0x{raw:04x}" + (f"  ({'; '.join(on)})" if on else "")
    return format_value(v, f.unit) + (" !" if f.schema_mismatch else "")


def render_summary(cfg: Config, include_unknown: bool = False) -> str:
    f = cfg.file
    units = units_by_serial(f)
    lines = [f"{cfg.path or '<bytes>'}: {len(cfg.data)} bytes, {len(units)} inverter(s), form={cfg.form}, "
             f"checksums {'OK' if f.all_checksums_ok else 'INVALID'}"]
    serials = sorted(units)
    try:
        schema = schema_of(f)
    except Exception:  # noqa: BLE001  (no usable BareSettingInfo: show values without the self-checks)
        schema = None
    fields = fitted(schema)
    notes: Dict[Tuple[str, int], str] = {}
    for s in serials:
        u = units[s]
        lines.append(f"  {s}: firmware {u.firmware_version}{firmware_note(u)}, phase {u.phase_summary}, "
                     f"saved {u.save_datetime.isoformat() if u.save_datetime else '?'}, "
                     f"assistant: {parse_assistant_area(u)['summary']}")
        if schema is not None:
            lines.append(f"    {align_check(u, schema).summary}")
            for hit in at_limits(u, schema):
                notes[(s, hit.field.id)] = hit.message
    lines.extend(settings_table(fields, units, notes, include_unknown, schema))
    return "\n".join(lines)


def settings_table(fields: Dict[int, Field], units, notes: Dict[Tuple[str, int], str], include_unknown: bool,
                   schema) -> List[str]:
    """The grouped settings rows, legend and self-check notes of ``show``: one column per entry of ``units``
    (anything with ``setting(id)``), in key order."""
    lines: List[str] = []
    serials = sorted(units)
    conf_mark = {CONFIRMED: "", HIGH: "", MEDIUM: "  ?", "LOW": "  ??", "UNKNOWN": "  ???"}
    width = max((len(s) for s in serials), default=0)
    for title, names in GROUPS:
        rows = []
        for n in names:
            fld = fields[lookup(n).id]
            if fld.confidence not in (CONFIRMED, HIGH, MEDIUM) and not include_unknown:
                continue
            vals = [_fmt(fld, units[s].setting(fld.id)) for s in serials]
            flag = "" if len(set(vals)) == 1 else "   <- inverters differ"
            limit = [notes[(s, fld.id)] for s in serials if (s, fld.id) in notes]
            if limit:
                flag += "   <- " + limit[0]
            label = fld.label if fld.label and fld.label != fld.name else ""
            rows.append(f"    {fld.name:28s} {label:34s} " + "  ".join(f"{v:>{max(width, 14)}}" for v in vals)
                        + conf_mark.get(fld.confidence, "") + flag)
        if rows:
            lines.append(f"  {title}")
            lines.extend(rows)
    if include_unknown:
        rest = [x for x in fields.values() if x.name not in _GROUPED and x.id < 190 and x.confidence != "UNKNOWN"]
        lines.append("  Other named settings (below HIGH confidence; reserved and grid-code slots omitted)")
        for fld in rest:
            vals = [_fmt(fld, units[s].setting(fld.id)) for s in serials]
            lines.append(f"    {fld.name:28s} {('id ' + str(fld.id)):34s} " + "  ".join(f"{v:>{max(width, 14)}}" for v in vals)
                        + conf_mark.get(fld.confidence, ""))
    lines.append("  Legend: ? = MEDIUM confidence, ?? = LOW, ??? = UNKNOWN; no mark = CONFIRMED/HIGH. "
                 "Names are what `mk2vsc edit` takes; `--all` shows every setting.")
    mismatched = sorted({fld.name for fld in fields.values() if fld.schema_mismatch})
    if mismatched:
        lines.append("  ! = this file's schema gives the setting another scale than mk2vsc decodes with, so the value "
                     f"shown is unverified and the writer will not edit it: {', '.join(mismatched)}")
    if schema is not None:
        lines.append("  Self-checks: 'alignment' = do the values fall inside the ranges the file's own schema declares "
                     "(if the line says SUSPECT, do not trust the numbers; a setting it lists as out of range is a finding about "
                     "that value); 'at minimum/maximum of allowed range' = a physical setting "
                     "typed as the extreme value VEConfigure accepts, which is not the default.")
    return lines
