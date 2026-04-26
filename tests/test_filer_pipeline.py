"""Smoke tests for the Y-1/Y-2/Y-3 filer-type pipeline.

These run without OpenRouter or SEC calls — they exercise the in-process
data flow: seed lookup → chain record → event-study stratification → filter
audit. Designed to catch regressions if anyone changes the seed list shape
or drops the filer_type field at any propagation step.
"""

from __future__ import annotations

from activist_intent_llm.analysis_filter import (
    filter_to_financial_firms,
    split_by_filer_type,
)
from activist_intent_llm.chains import FilingRecord, ResolvedFiling
from activist_intent_llm.event_study import (
    CARResult,
    stratify_by_filer_type,
    stratify_by_label_x_filer_type,
)
from activist_intent_llm.metadata import FilingMetadata
from activist_intent_llm.parse import ParseResult
from activist_intent_llm.seed_filers import (
    FINANCIAL_FIRM_TYPES,
    filer_type_for,
    is_financial_firm,
)


def _make_record(filer_cik: str, form: str = "SC 13D") -> FilingRecord:
    md = FilingMetadata("Issuer", "issuer", "123456789", None, form)
    pr = ParseResult(True, "Item 4 text body", "ok", 1000, 200)
    return FilingRecord(
        filer_cik=filer_cik,
        form=form,
        accession=f"acc-{filer_cik}",
        filing_date="2024-01-15",
        metadata=md,
        parse=pr,
        filer_type=filer_type_for(filer_cik),
    )


def test_seed_lookup_known_activist():
    assert filer_type_for("0001037389") == "activist"  # Icahn
    assert filer_type_for("1037389") == "activist"     # un-padded
    assert is_financial_firm("0001037389")


def test_seed_lookup_known_passive():
    assert filer_type_for("0000102909") == "passive"   # Vanguard
    assert is_financial_firm("0000102909")


def test_seed_lookup_unknown_falls_through():
    assert filer_type_for("9999999999") == "unknown"
    assert not is_financial_firm("9999999999")


def test_filing_record_carries_filer_type():
    rec = _make_record("0001037389")
    assert rec.filer_type == "activist"
    rec2 = _make_record("9999999999")
    assert rec2.filer_type == "unknown"


def test_financial_firm_filter_drops_unknown():
    rows = [
        _make_record("0001037389"),  # activist (Icahn)
        _make_record("0000102909"),  # passive  (Vanguard)
        _make_record("9999999999"),  # unknown  (would be corporate IRL)
    ]
    kept, audit = filter_to_financial_firms(rows)
    assert audit.n_input == 3
    assert audit.n_kept == 2
    assert audit.n_dropped == 1
    assert audit.drop_reason_counts.get("unknown") == 1


def test_split_by_filer_type():
    rows = [
        _make_record("0001037389"),
        _make_record("0001037389"),
        _make_record("0000102909"),
        _make_record("9999999999"),
    ]
    bucket = split_by_filer_type(rows)
    assert len(bucket["activist"]) == 2
    assert len(bucket["passive"]) == 1
    assert len(bucket["unknown"]) == 1


def test_resolved_filing_filter_works_too():
    rec = _make_record("0001037389")
    rf = ResolvedFiling(record=rec, item4_text=rec.parse.item4_text,
                        item4_inherited=False, inherited_from_accession=None)
    kept, audit = filter_to_financial_firms([rf])
    assert audit.n_kept == 1


def test_event_study_stratify_by_filer_type():
    rows = [
        CARResult("t1", "2024-01-15", 60, 0.05, 0.01, 5, "ff3",
                  filer_cik="a1", filer_type="activist", intent_label="hostile"),
        CARResult("t2", "2024-02-15", 60, 0.07, 0.02, 5, "ff3",
                  filer_cik="a2", filer_type="activist", intent_label="strategic"),
        CARResult("t3", "2024-03-15", 60, 0.00, 0.00, 5, "ff3",
                  filer_cik="p1", filer_type="passive", intent_label="pure_investment"),
    ]
    s = stratify_by_filer_type(rows)
    assert s["activist"].n == 2
    assert s["passive"].n == 1
    # Both members of "activist" → mean = 0.06
    assert abs(s["activist"].car_mean - 0.06) < 1e-9


def test_event_study_label_x_filer_type_interaction():
    rows = [
        CARResult("t1", "2024-01-15", 60, 0.10, 0.0, 5, "ff3",
                  filer_type="activist", intent_label="hostile"),
        CARResult("t2", "2024-02-15", 60, 0.08, 0.0, 5, "ff3",
                  filer_type="activist", intent_label="hostile"),
        CARResult("t3", "2024-03-15", 60, 0.02, 0.0, 5, "ff3",
                  filer_type="activist", intent_label="strategic"),
    ]
    table = stratify_by_label_x_filer_type(rows)
    assert table[("hostile", "activist")].n == 2
    assert abs(table[("hostile", "activist")].car_mean - 0.09) < 1e-9
    assert table[("strategic", "activist")].n == 1


def test_financial_firm_types_constant():
    assert "activist" in FINANCIAL_FIRM_TYPES
    assert "passive" in FINANCIAL_FIRM_TYPES
    assert "corporate" not in FINANCIAL_FIRM_TYPES
    assert "unknown" not in FINANCIAL_FIRM_TYPES
