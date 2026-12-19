from solar_wind.analysis.solar_wcs import parse_helioviewer_jp2_header


def _xml(fields: str) -> str:
    return f"<meta><fits>{fields}</fits><helioviewer /></meta>"


def test_parse_complete_wcs_and_observer_metadata():
    parsed = parse_helioviewer_jp2_header(_xml("""
      <CTYPE1>HPLN-TAN</CTYPE1><CTYPE2>HPLT-TAN</CTYPE2>
      <CRPIX1>2048.5</CRPIX1><CRPIX2>2048.5</CRPIX2>
      <CRVAL1>0</CRVAL1><CRVAL2>0</CRVAL2>
      <CDELT1>0.6</CDELT1><CDELT2>0.6</CDELT2>
      <DATE-OBS>2026-12-19T00:00:00.000</DATE-OBS>
      <DSUN_OBS>147100000000</DSUN_OBS><HGLT_OBS>5.2</HGLT_OBS>
      <CRLN_OBS>120.3</CRLN_OBS><CROTA2>0.1</CROTA2>
    """))
    assert parsed.has_complete_wcs
    assert parsed.has_observer_geometry
    assert parsed.has_orientation
    assert parsed.ready_for_heliographic_projection
    assert parsed.fits_header["CTYPE1"] == "HPLN-TAN"


def test_incomplete_header_reports_missing_fields_without_guessing():
    parsed = parse_helioviewer_jp2_header(
        _xml("<CRPIX1>10</CRPIX1><CRPIX2>10</CRPIX2>")
    )
    assert not parsed.has_complete_wcs
    assert parsed.missing_wcs_fields == (
        "CTYPE1", "CTYPE2", "CRVAL1", "CRVAL2", "CDELT1", "CDELT2"
    )
    assert not parsed.has_observer_geometry
    assert not parsed.ready_for_heliographic_projection


def test_crlt_obs_is_accepted_as_aia_observer_latitude_alias():
    parsed = parse_helioviewer_jp2_header(_xml("""
      <CTYPE1>HPLN-TAN</CTYPE1><CTYPE2>HPLT-TAN</CTYPE2>
      <CRPIX1>2048.5</CRPIX1><CRPIX2>2048.5</CRPIX2>
      <CRVAL1>0</CRVAL1><CRVAL2>0</CRVAL2>
      <CDELT1>0.6</CDELT1><CDELT2>0.6</CDELT2>
      <DATE-OBS>2026-12-19T00:00:00.000</DATE-OBS>
      <DSUN_OBS>147100000000</DSUN_OBS><CRLT_OBS>-1.25</CRLT_OBS>
      <CRLN_OBS>345.9</CRLN_OBS><CROTA2>0</CROTA2>
    """))
    assert parsed.has_complete_wcs
    assert parsed.has_observer_geometry
    assert parsed.ready_for_heliographic_projection
    assert parsed.fits_header["CRLT_OBS"] == "-1.25"


def test_pc_matrix_is_accepted_as_orientation_metadata():
    parsed = parse_helioviewer_jp2_header(_xml("""
      <CTYPE1>HPLN-TAN</CTYPE1><CTYPE2>HPLT-TAN</CTYPE2>
      <CRPIX1>1</CRPIX1><CRPIX2>1</CRPIX2><CRVAL1>0</CRVAL1><CRVAL2>0</CRVAL2>
      <CDELT1>0.6</CDELT1><CDELT2>0.6</CDELT2>
      <PC1_1>1</PC1_1><PC1_2>0</PC1_2><PC2_1>0</PC2_1><PC2_2>1</PC2_2>
    """))
    assert parsed.has_orientation


def test_rejects_malformed_xml_and_non_finite_numeric_fields():
    import pytest

    with pytest.raises(ValueError, match="некорректный XML"):
        parse_helioviewer_jp2_header("<meta>")
    with pytest.raises(ValueError, match="Неконечное"):
        parse_helioviewer_jp2_header(_xml("<CRPIX1>nan</CRPIX1>"))


def test_rejects_xml_without_fits_section():
    import pytest

    with pytest.raises(ValueError, match="не содержит секцию"):
        parse_helioviewer_jp2_header("<meta><helioviewer /></meta>")
