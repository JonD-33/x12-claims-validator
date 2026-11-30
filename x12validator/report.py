"""The result of a validation run: a list of issues, each pointing at one segment and element."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field

from .parser import Segment

ERROR = "error"
WARNING = "warning"


@dataclass
class Issue:
    severity: str      # "error" or "warning"
    code: str          # short stable id, e.g. "CLAIM_TOTAL_MISMATCH"
    location: str      # element in X12 notation, e.g. "CLM02", "SV107-1" or "SE01"
    message: str
    segment: int = 0   # position of the segment in the file (ISA = 1); 0 means the whole file

    def __str__(self) -> str:
        where = f"seg {self.segment}" if self.segment else "file"
        return f"{self.severity.upper():7} {where:8} {self.location:9} {self.code:24} {self.message}"


@dataclass
class Report:
    transactions: list[str] = field(default_factory=list)   # e.g. ["837P"] or ["835"]
    claims: int = 0
    issues: list[Issue] = field(default_factory=list)

    # --- adding issues ---------------------------------------------------------------
    def error(self, code: str, where: Segment | None, location: str, message: str) -> None:
        self.issues.append(Issue(ERROR, code, location, message, where.position if where else 0))

    def warning(self, code: str, where: Segment | None, location: str, message: str) -> None:
        self.issues.append(Issue(WARNING, code, location, message, where.position if where else 0))

    # --- reading the result ----------------------------------------------------------
    @property
    def errors(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == ERROR]

    @property
    def warnings(self) -> list[Issue]:
        return [i for i in self.issues if i.severity == WARNING]

    @property
    def is_valid(self) -> bool:
        return not self.errors

    def codes(self) -> set[str]:
        return {i.code for i in self.issues}

    @property
    def label(self) -> str:
        """Short description for the summary line, e.g. ``837P``."""
        return "+".join(dict.fromkeys(self.transactions)) or "?"

    def to_dict(self) -> dict:
        return {
            "transactions": self.transactions,
            "claims": self.claims,
            "valid": self.is_valid,
            "errors": len(self.errors),
            "warnings": len(self.warnings),
            "issues": [asdict(i) for i in self.issues],
        }


def loc(segment: Segment, number: int, comp: int | None = None) -> str:
    """X12 notation for an element: ``loc(clm, 5, 3)`` gives ``CLM05-3``."""
    text = f"{segment.id}{number:02d}"
    return text if comp is None else f"{text}-{comp}"
