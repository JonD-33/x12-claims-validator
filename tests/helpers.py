"""Build small synthetic X12 files for tests, changing one element at a time.

A file is kept as a list of segment strings without the "~" terminator, so a
test can change one element and then turn the list into text with :func:`x12`.
"""

from __future__ import annotations

ISA_837 = ("ISA*00*          *00*          *ZZ*MAPLECLINIC    *ZZ*ACMEHEALTH     "
           "*260115*1200*^*00501*000000101*0*T*:")
ISA_835 = ("ISA*00*          *00*          *ZZ*ACMEHEALTH     *ZZ*MAPLECLINIC    "
           "*260120*0900*^*00501*000000201*0*T*:")

CLAIM_837 = [
    ISA_837,
    "GS*HC*MAPLECLINIC*ACMEHEALTH*20260115*1200*101*X*005010X222A1",
    "ST*837*0001*005010X222A1",
    "BHT*0019*00*BATCH0001*20260115*1200*CH",
    "NM1*41*2*MAPLE STREET CLINIC*****46*MAPLECLINIC",
    "NM1*40*2*ACME HEALTH PLAN*****46*ACMEHEALTH",
    "HL*1**20*1",
    "NM1*85*2*MAPLE STREET CLINIC*****XX*1234567893",
    "HL*2*1*22*0",
    "SBR*P*18*GRP1001******CI",
    "NM1*IL*1*TESTPATIENT*ALEX*J***MI*MBR100234",
    "DMG*D8*19850412*F",
    "NM1*PR*2*ACME HEALTH PLAN*****PI*99999",
    "CLM*PT1001*150***11:B:1*Y*A*Y*Y",
    "HI*ABK:J0300*ABF:R509",
    "LX*1",
    "SV1*HC:99213*100*UN*1***1:2",
    "DTP*472*D8*20260110",
    "LX*2",
    "SV1*HC:87880*50*UN*1***1",
    "DTP*472*D8*20260110",
    "SE*20*0001",
    "GE*1*101",
    "IEA*1*000000101",
]

REMIT_835 = [
    ISA_835,
    "GS*HP*ACMEHEALTH*MAPLECLINIC*20260120*0900*201*X*005010X221A1",
    "ST*835*0001*005010X221A1",
    "BPR*I*110*C*CHK************20260120",
    "TRN*1*CHK10001*1999999999",
    "N1*PR*ACME HEALTH PLAN",
    "N1*PE*MAPLE STREET CLINIC*XX*1234567893",
    "LX*1",
    "CLP*PT1001*1*150*110*10*12*ACME0001*11*1",
    "SVC*HC:99213*100*70**1",
    "CAS*CO*45*20",
    "CAS*PR*3*10",
    "SVC*HC:87880*50*40**1",
    "CAS*CO*45*10",
    "SE*13*0001",
    "GE*1*201",
    "IEA*1*000000201",
]


def x12(segments: list[str], recount: bool = True, terminator: str = "~\n") -> str:
    """Join segments into X12 text. With ``recount``, SE01 is corrected to the real count."""
    segments = list(segments)
    if recount:
        start = None
        for index, seg in enumerate(segments):
            if seg.startswith("ST*"):
                start = index
            elif seg.startswith("SE*") and start is not None:
                parts = seg.split("*")
                parts[1] = str(index - start + 1)
                segments[index] = "*".join(parts)
                start = None
    return terminator.join(segments) + terminator


def set_element(segments: list[str], seg: str, number: int, value: str,
                qualifier: str | None = None, occurrence: int = 1) -> list[str]:
    """Return a copy with ``<seg><number>`` set to ``value``.

    ``qualifier`` picks a segment by its first element, e.g. ``("NM1", 9, ..., qualifier="85")``,
    and ``occurrence`` picks the 2nd, 3rd... matching segment.
    """
    out, seen = [], 0
    for text in segments:
        parts = text.split("*")
        if parts[0] == seg and (qualifier is None or parts[1] == qualifier):
            seen += 1
            if seen == occurrence:
                parts += [""] * (number + 1 - len(parts))
                parts[number] = value
                text = "*".join(parts)
        out.append(text)
    assert seen >= occurrence, f"{seg} (qualifier {qualifier}) not found"
    return out


def without(segments: list[str], prefix: str, occurrence: int | None = None) -> list[str]:
    """Remove the segments that start with ``prefix`` (all of them, or just one)."""
    out, seen = [], 0
    for text in segments:
        if text.startswith(prefix):
            seen += 1
            if occurrence is None or seen == occurrence:
                continue
        out.append(text)
    assert seen, f"{prefix!r} not found"
    return out


def insert_after(segments: list[str], prefix: str, *new: str, occurrence: int = 1) -> list[str]:
    """Return a copy with ``new`` segments placed after the matching segment."""
    out, seen = [], 0
    for text in segments:
        out.append(text)
        if text.startswith(prefix):
            seen += 1
            if seen == occurrence:
                out.extend(new)
    assert seen >= occurrence, f"{prefix!r} not found"
    return out
