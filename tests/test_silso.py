from solar_wind.data.providers.silso import parse_monthly_sunspot_text


def test_silso_parser_reads_monthly_value_uncertainty_and_provisional_marker():
    payload = """
# WDC-SILSO monthly mean total sunspot number
2026 10 2026.792  125.4  12.3  184 *
2026 11 2026.875   98.2  10.1  179
"""
    october = parse_monthly_sunspot_text(payload, 2026, 10)
    assert october is not None
    assert october["average"] == 125.4
    assert october["count"] == 184
    assert october["standard_deviation"] == 12.3
    assert october["provisional"] is True

    november = parse_monthly_sunspot_text(payload, 2026, 11)
    assert november is not None
    assert november["provisional"] is False
    assert november["data_marker"] == "definitive"


def test_silso_parser_preserves_missing_month_and_rejects_bad_month():
    payload = "2026 10 2026.792 -1.0 -1.0 0 *"
    assert parse_monthly_sunspot_text(payload, 2026, 10) is None
    assert parse_monthly_sunspot_text(payload, 2026, 11) is None
    try:
        parse_monthly_sunspot_text(payload, 2026, 13)
    except ValueError as exc:
        assert "1–12" in str(exc)
    else:
        raise AssertionError("invalid month was accepted")


def test_smoothed_silso_provider_uses_dedicated_official_series():
    from solar_wind.data.providers.silso import SILSO_SMOOTHED_MONTHLY_URL

    assert SILSO_SMOOTHED_MONTHLY_URL.endswith("/SN_ms_tot_V2.0.txt")
    assert SILSO_SMOOTHED_MONTHLY_URL != (
        "https://www.sidc.be/SILSO/DATA/SN_m_tot_V2.0.txt"
    )
