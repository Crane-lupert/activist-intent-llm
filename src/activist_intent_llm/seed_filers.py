"""Seed list of well-known 13D/G filer CIKs.

Bootstraps Day 1 fetching: each CIK yields up to 50 cached filings via the
SEC daemon, so ~15-20 active filers covers the first-500 advance gate.
The project later expands by harvesting subject_cik values from parsed
Item 4 text and re-queuing those CIKs (subject companies often file too).

CIK source: SEC EDGAR full-text search + each filer's public profile.
"""

from __future__ import annotations

# (CIK, display_name, expected_filing_class)
# expected_filing_class is informational — daemon doesn't filter by it.
SEED_FILERS: list[tuple[str, str, str]] = [
    # Activist hedge funds (predominantly 13D + amendments)
    ("0001037389", "Icahn Carl C", "activist"),
    ("0001321655", "Pershing Square Capital Management", "activist"),
    ("0001345471", "Elliott Investment Management", "activist"),
    ("0001517137", "Starboard Value LP", "activist"),
    ("0001418814", "ValueAct Holdings", "activist"),
    ("0001381668", "Trian Fund Management", "activist"),
    ("0001040273", "Third Point LLC", "activist"),
    ("0001159159", "JANA Partners LLC", "activist"),
    ("0001553733", "Engine No 1 LLC", "activist"),
    ("0001535174", "Land & Buildings Investment Management", "activist"),
    ("0001559771", "Engaged Capital LLC", "activist"),
    ("0001509586", "Sachem Head Capital Management", "activist"),
    ("0001435198", "Blue Harbour Group", "activist"),
    ("0001179387", "Pentwater Capital Management", "activist"),
    ("0001358108", "Marcato Capital Management", "activist"),
    ("0001572684", "Corvex Management LP", "activist"),
    ("0001572910", "Effissimo Capital Management", "activist"),
    ("0001664032", "Mantle Ridge LP", "activist"),
    ("0001603466", "Ancora Advisors LLC", "activist"),
    ("0001457794", "Clearfield Capital Management", "activist"),
    # Large passive holders (predominantly 13G)
    ("0000102909", "Vanguard Group Inc", "passive"),
    ("0001364742", "BlackRock Inc", "passive"),
    ("0000093751", "State Street Corp", "passive"),
    ("0001067983", "Berkshire Hathaway Inc", "passive"),
    ("0000315066", "FMR LLC (Fidelity)", "passive"),
    ("0000895421", "Morgan Stanley", "passive"),
    ("0000914208", "T Rowe Price Associates", "passive"),
    ("0001029160", "Capital World Investors", "passive"),
    ("0001166559", "Wellington Management Group", "passive"),
    ("0000354204", "Dimensional Fund Advisors", "passive"),
    # Day 2 expansion — additional activist + small/mid-activist filers
    # to break sample bias toward the most-famous funds. Mix of:
    #   - mid-cap activists (Hudson Bay, Cannell, Voce, Standard General)
    #   - special-situations / event-driven (Ancora, GAMCO, Permit Capital)
    #   - international activists (Cevian, Petrus)
    #   - small-cap activists (Bandera, 22NW, Voss, North Tide)
    ("0001423053", "Hudson Bay Capital Management", "activist"),
    ("0001157601", "Cannell Capital LLC", "activist"),
    ("0001550790", "Voce Capital Management", "activist"),
    ("0001553248", "Standard General LP", "activist"),
    ("0000867626", "GAMCO Investors Inc", "activist"),
    ("0000807249", "Gabelli Funds LLC", "activist"),
    ("0001597474", "Permit Capital Enterprise Fund", "activist"),
    ("0001503290", "Cevian Capital", "activist"),
    ("0001503558", "Bandera Partners LLC", "activist"),
    ("0001628110", "22NW LP", "activist"),
    ("0001722259", "Voss Capital LLC", "activist"),
    ("0001568757", "North Tide Capital", "activist"),
    ("0001580345", "Roumell Asset Management", "activist"),
    ("0001758730", "Browning West", "activist"),
    ("0001512385", "Glenview Capital Management", "activist"),
    ("0001317661", "Highfields Capital Management", "activist"),
    ("0001284812", "Greenlight Capital (Einhorn)", "activist"),
    ("0001029160", "Capital Group International", "passive"),
    ("0000866787", "Southeastern Asset Management", "activist"),
    ("0001135730", "Atlantic Investment Management", "activist"),
]


def all_ciks() -> list[str]:
    return [c for c, _, _ in SEED_FILERS]


def by_class(cls: str) -> list[str]:
    return [c for c, _, k in SEED_FILERS if k == cls]


# Reverse lookup table built once at import.
_FILER_TYPE_INDEX: dict[str, str] = {
    str(cik).lstrip("0").zfill(10): kind for cik, _, kind in SEED_FILERS
}

# Known classes (extend when corporate / other filers enter the universe).
FILER_TYPE_VALUES: tuple[str, ...] = ("activist", "passive", "corporate", "unknown")
FINANCIAL_FIRM_TYPES: frozenset[str] = frozenset({"activist", "passive"})


def filer_type_for(cik: str | int) -> str:
    """Return the canonical filer type for a CIK.

    Lookup is by zero-padded 10-digit CIK. Returns "unknown" for any CIK
    not in the curated seed list — these should be flagged for manual
    classification or filtered out via `is_financial_firm`.
    """
    key = str(cik).lstrip("0").zfill(10)
    return _FILER_TYPE_INDEX.get(key, "unknown")


def is_financial_firm(cik: str | int) -> bool:
    return filer_type_for(cik) in FINANCIAL_FIRM_TYPES
