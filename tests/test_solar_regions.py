from solar_wind.data.providers.solar_regions import (
    match_donki_region,
    parse_active_regions,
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
