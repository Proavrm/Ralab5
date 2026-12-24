from app.services.report_filename import build_report_filename, short_chrono


def test_definitive_name_follows_a80():
    assert build_report_filename(
        report_date="2026-12-21",
        affaire_ralab="2026-RA-008",
        affaire_nge="RAP67C",
        chrono="2026-SP-PMT0004",
        chantier="Piste Cyclable VL4T7",
        indice=2,
    ) == "20261221 - 2026-RA-008 - RAP67C - PMT0004 - Piste Cyclable VL4T7 - Ind02.pdf"


def test_draft_name_adds_brouillon():
    assert build_report_filename(
        report_date="20261221",
        affaire_ralab="2026-RA-008",
        affaire_nge="RAP67C",
        chrono="PMT0004",
        chantier="Piste Cyclable VL4T7",
        indice=2,
        draft=True,
    ) == "20261221 - 2026-RA-008 - RAP67C - PMT0004 - Piste Cyclable VL4T7 - Ind02 - BROUILLON.pdf"


def test_missing_values_do_not_leave_empty_separators():
    assert short_chrono("2026-SP-PMT0004") == "PMT0004"
    assert build_report_filename(
        report_date="2026-12-21",
        affaire_ralab="2026-RA-008",
        chrono="PMT0004",
        indice=1,
    ) == "20261221 - 2026-RA-008 - PMT0004 - Ind01.pdf"


def test_missing_date_uses_paris_generation_day():
    name = build_report_filename(
        affaire_ralab="2026-RA-008",
        chrono="PMT0004",
        indice=2,
        draft=True,
    )
    assert name.endswith(" - 2026-RA-008 - PMT0004 - Ind02 - BROUILLON.pdf")
    assert name[:8].isdigit()
