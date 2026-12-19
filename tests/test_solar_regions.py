from solar_wind.data.providers.solar_regions import (
    latest_active_regions,
    match_donki_region,
    parse_active_regions,
    parse_noaa_location,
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
