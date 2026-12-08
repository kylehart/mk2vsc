"""
Mine a library of archived downloads for configuration changes.

Given any set of ``.rvms`` files, group them by system (the set of inverter serials), order each group
by the save timestamp stored in the file, and report every setting that differs between consecutive
downloads, per inverter.  This turns a folder of old downloads into a dated change log.

Caveat that must travel with every result: a download's timestamp is an UPPER bound on when the change
happened.  A setting that differs between two consecutive downloads changed somewhere in between; the
tool reports the interval, never a point.
"""
from __future__ import annotations

import datetime as _dt
from dataclasses import dataclass, field
from typing import Dict, List, Tuple

from .sections import RvmsFile, RvmsParseError
from .units import unit_blocks, units_by_serial, check_layout
from .fields import fields_of
from .assistants import parse_assistant_area


@dataclass
class Snapshot:
    path: str
    timestamp: int
    serials: Tuple[str, ...]
    file: RvmsFile

    @property
    def when(self) -> str:
        return _dt.datetime.fromtimestamp(self.timestamp, _dt.timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


@dataclass
class Change:
    system: Tuple[str, ...]
    serial: str
    what: str
    old: object
    new: object
    confidence: str
    after: Snapshot
    before: Snapshot

    def line(self) -> str:
        return (f"{self.before.when} .. {self.after.when}  {self.serial}  {self.what}: {self.old} -> {self.new}"
                f"  [{self.confidence}]  ({self.before.path.split('/')[-1]} -> {self.after.path.split('/')[-1]})")


def load_snapshots(paths: List[str]) -> Tuple[List[Snapshot], List[Tuple[str, str]]]:
    items, skipped = [], []
    for p in paths:
        try:
            items.append((p, open(p, "rb").read()))
        except OSError as e:
            skipped.append((p, str(e)))
    snaps, more = snapshots_from_bytes(items)
    return snaps, skipped + more


def snapshots_from_bytes(items: List[Tuple[str, bytes]]) -> Tuple[List[Snapshot], List[Tuple[str, str]]]:
    """Snapshots from ``[(name, bytes)]``; ``name`` stands in for the path.  The order is the save timestamp
    inside each file, not the name."""
    snaps, skipped = [], []
    for name, data in items:
        try:
            f = RvmsFile.parse(data)
            check_layout(f)
        except RvmsParseError as e:
            skipped.append((name, str(e)))
            continue
        units = unit_blocks(f)
        if not units:
            skipped.append((name, "no unit blocks"))
            continue
        if not f.all_checksums_ok:
            skipped.append((name, "invalid checksum(s); not a device file"))
            continue
        ts = max(u.save_timestamp for u in units)
        snaps.append(Snapshot(name, ts, tuple(sorted(u.serial for u in units)), f))
    return snaps, skipped


def changes(snaps: List[Snapshot]) -> List[Change]:
    by_system: Dict[Tuple[str, ...], List[Snapshot]] = {}
    for s in snaps:
        by_system.setdefault(s.serials, []).append(s)
    out: List[Change] = []
    for system, seq in by_system.items():
        seq.sort(key=lambda s: (s.timestamp, s.path))
        for a, b in zip(seq, seq[1:]):
            if a.timestamp == b.timestamp:
                # same save stamp = one of them is not a device download (a prepared/edited copy); the order
                # between them is unknowable, so record the ambiguity instead of a phantom change
                out.append(Change(system, "*", "AMBIGUOUS: two files share the save timestamp",
                                  a.path.split("/")[-1], b.path.split("/")[-1], "n/a", b, a))
                continue
            ua, ub = units_by_serial(a.file), units_by_serial(b.file)
            fa, fb = fields_of(a.file), fields_of(b.file)
            for serial in system:
                x, y = ua[serial], ub[serial]
                sx, sy = x.settings(), y.settings()
                for sid, (p, q) in enumerate(zip(sx, sy)):
                    if p != q:
                        f, g = fa.get(sid), fb.get(sid)
                        out.append(Change(system, serial, f.name if f else f"setting_{sid}",
                                          f.decode(p) if f else p, g.decode(q) if g else q,
                                          f.confidence if f else "UNKNOWN", b, a))
                ka, kb = parse_assistant_area(x)["summary"], parse_assistant_area(y)["summary"]
                if ka != kb:
                    out.append(Change(system, serial, "assistant", ka, kb, "structure", b, a))
    return out


def render(snaps: List[Snapshot], chs: List[Change], skipped) -> str:
    lines = [f"{len(snaps)} snapshots, {len({s.serials for s in snaps})} system(s); "
             f"{len(chs)} change(s).  Intervals are [previous download .. this download]; "
             f"download time is an upper bound on when a change happened."]
    for p, why in skipped:
        lines.append(f"  skipped {p}: {why}")
    for c in chs:
        lines.append("  " + c.line())
    return "\n".join(lines)
