from solar_wind.data.providers.solar_regions import (
    latest_active_regions,
    match_donki_region,
    parse_active_regions,
    parse_noaa_location,
    parse_solar_region_summary,
)


def sample_region(**changes):
    row = {
        "observed_date": "2026-12-19",
        "region": 4592,
        "latitude": 17,
        "longitude": -31,
        "location": "N17W31",
        "area": 10,
        "spot_class": "Hrx",
        "mag_class": "A",
        "number_spots": 1,
        "c_flare_probability": 0,
        "m_flare_probability": 5,
        "x_flare_probability": 1,
        "proton_probability": 0,
        "c_xray_events": 0,
        "m_xray_events": 0,
        "x_xray_events": 0,
        "first_date": "2026-12-12T09:49:55",
    }
    row.update(changes)
    return row


def test_parse_active_region():
    regions = parse_active_regions([sample_region()])

    assert len(regions) == 1
    region = regions[0]
    assert region.region == 4592
    assert region.nasa_region_number == 14592
    assert region.location == "N17W31"
    assert region.area == 10
    assert region.magnetic_class == "A"


def test_invalid_records_are_skipped():
    payload = [
        sample_region(),
        sample_region(region="invalid"),
        sample_region(observed_date=None),
        "not a record",
        None,
    ]

    assert len(parse_active_regions(payload)) == 1


def test_regions_are_sorted():
    regions = parse_active_regions([
        sample_region(region=4595),
        sample_region(region=4592),
    ])

    assert [item.region for item in regions] == [4592, 4595]


def test_match_donki_region():
    regions = parse_active_regions([
        sample_region(region=4592),
        sample_region(region=4595),
    ])

    match = match_donki_region(14592, regions)

    assert match is not None
    assert match.region == 4592


def test_unmatched_donki_region_returns_none():
    regions = parse_active_regions([sample_region()])

    assert match_donki_region(14599, regions) is None
    assert match_donki_region(None, regions) is None


def test_missing_optional_values():
    regions = parse_active_regions([
        sample_region(
            latitude=None,
            longitude=None,
            area=None,
            number_spots=None,
            mag_class=None,
        )
    ])

    assert len(regions) == 1
    assert regions[0].latitude is None
    assert regions[0].area is None
    assert regions[0].magnetic_class == "—"


def test_parse_noaa_location_west():
    assert parse_noaa_location("N17W31") == (17.0, 31.0)


def test_parse_noaa_location_east_and_south():
    assert parse_noaa_location("S08E23") == (-8.0, -23.0)


def test_parse_noaa_location_accepts_limbed_marker():
    assert parse_noaa_location("N12W0*") == (12.0, 0.0)


def test_parse_noaa_location_rejects_invalid_values():
    assert parse_noaa_location("N99W20") is None
    assert parse_noaa_location("not-a-location") is None
    assert parse_noaa_location(None) is None


def test_latest_active_regions_keeps_latest_row_per_region():
    regions = parse_active_regions([
        sample_region(observed_date="2026-12-17", area=12),
        sample_region(observed_date="2026-12-18", area=20),
        sample_region(region=4593, observed_date="2026-12-18"),
    ])

    latest = latest_active_regions(regions)

    assert [(item.region, item.observed_date) for item in latest] == [
        (4592, "2026-12-18"),
        (4593, "2026-12-18"),
    ]
    assert latest[0].area == 20


SRS_SAMPLE = """:Product: Summary of Space Weather Observations dayobs.txt
:Issued: 2026 Dec 19 0030 UTC
:Solar_Region_Summary: 2026 Dec 18
# Region   Location         Sunspot Characteristics
#           Helio                      Spot  Spot  Mag.
# Num   Lat.,CMD  Long.  Area  Extent  class count class
 4592    N17W17    350     10     1     HRX    1      A
 4593    S18E16    316     20     3     CAO   10      B
 4594    N14E44    289     10     2     BXO    2      B
 4595    S01W36      9     10     2     BXO    2      B
"""


def test_parse_daily_solar_region_summary():
    regions = parse_solar_region_summary(SRS_SAMPLE)

    assert [region.region for region in regions] == [4592, 4593, 4594, 4595]
    assert regions[0].observed_date == "2026-12-18"
    assert regions[0].latitude == 17
    assert regions[0].location == "N17W17"
    assert regions[0].longitude == 350
    assert regions[0].area == 10
    assert regions[0].number_spots == 1
    assert regions[0].spot_class == "HRX"
    assert regions[0].magnetic_class == "A"
    assert regions[0].m_flare_probability is None


def test_srs_parser_ignores_non_region_lines_and_sorts():
    content = SRS_SAMPLE.replace(
        " 4592    N17W17    350     10     1     HRX    1      A",
        "No active regions today\\n"
        " 4592    N17W17    350     10     1     HRX    1      A",
    )
    regions = parse_solar_region_summary(content)
    assert [region.region for region in regions] == [4592, 4593, 4594, 4595]


def test_srs_parser_rejects_missing_or_invalid_report_date():
    assert parse_solar_region_summary("No report") == []
    invalid = SRS_SAMPLE.replace("2026 Dec 18", "2026 Foo 18")
    assert parse_solar_region_summary(invalid) == []
