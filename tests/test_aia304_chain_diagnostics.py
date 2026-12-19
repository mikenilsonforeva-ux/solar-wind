import pytest

from tools.aia304_chain_diagnostics import summarize


def candidate(x, y, w=0.01, h=0.01):
    return {
        "center_dx_rsun": x, "center_dy_rsun": y,
        "bbox_width_rsun": w, "bbox_height_rsun": h,
    }


def test_summarize_flags_long_single_linkage_chain():
    items = [candidate(0.0, 0.0), candidate(0.024, 0.0), candidate(0.048, 0.0)]
    result = summarize(items, 0.015)
    assert result["group_count"] == 1
    assert result["largest_group_components"] == 3
    assert result["extended_chain_groups"] == 1
    assert result["max_member_center_diameter_rsun"] == pytest.approx(0.048)


def test_summarize_does_not_flag_compact_group():
    items = [candidate(0.0, 0.0), candidate(0.012, 0.0), candidate(0.024, 0.0)]
    result = summarize(items, 0.015)
    assert result["group_count"] == 1
    assert result["extended_chain_groups"] == 0


def test_summarize_handles_empty_and_rejects_negative_threshold():
    assert summarize([], 0.01)["group_count"] == 0
    with pytest.raises(ValueError):
        summarize([], -0.01)
