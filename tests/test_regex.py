import pytest

from xdiff.utils.regex import common_pattern_exists, common_pattern_key, validate_common_pattern


def test_common_pattern_exists_returns_false_when_pattern_is_none():
    assert common_pattern_exists("a.nc", "b.nc", None) is False


def test_common_pattern_exists_matches_the_same_substring_in_both_names():
    assert common_pattern_exists(
        "my-simu_19820101_grid_T.nc",
        "another-exp_19820101_grid_T.nc",
        r"\d{8}_grid_T\.nc",
    )


def test_common_pattern_exists_rejects_different_matched_substrings():
    assert not common_pattern_exists(
        "my-simu_19820101_grid_T.nc",
        "another-exp_19820102_grid_T.nc",
        r"\d{8}_grid_T\.nc",
    )


def test_common_pattern_exists_rejects_names_where_the_pattern_is_absent():
    assert not common_pattern_exists("file_a.nc", "file_b.nc", r"\d{8}_grid_T\.nc")


@pytest.mark.parametrize("pattern", [None, r"\d{8}", r"_(\d+)_", r"\b\d{8}\b", r"(\d{8})_grid_(T|U)"])
def test_validate_common_pattern_accepts_patterns_that_find_something(pattern):
    validate_common_pattern(pattern)


@pytest.mark.parametrize(
    "pattern",
    [
        "(",  # re.error (re.PatternError on 3.13+)
        "a{4294967295}",  # OverflowError: repeat count too large
        "(" * 1000 + ")" * 1000,  # RecursionError: too many nested groups
    ],
)
def test_validate_common_pattern_rejects_a_pattern_that_does_not_compile(pattern):
    with pytest.raises(ValueError, match="invalid regular expression"):
        validate_common_pattern(pattern)


@pytest.mark.parametrize("pattern", ["", r"\d*", r"(\d{8})?", "a|"])
def test_validate_common_pattern_rejects_a_pattern_that_matches_an_empty_string(pattern):
    # "" used to pair any two names of the same length, and \d* missed a_20200101.nc
    # against bb_20200101.nc: the empty matches made the key depend on the name's length.
    with pytest.raises(ValueError, match="can match an empty string"):
        validate_common_pattern(pattern)


@pytest.mark.parametrize("pattern", [r"\b", r"(?=\d)"])
def test_common_pattern_key_rejects_an_empty_match_inside_a_name(pattern):
    # These match nothing in an empty string, so only the name shows the empty matches.
    validate_common_pattern(pattern)
    with pytest.raises(ValueError, match="can match an empty string"):
        common_pattern_key("exp_20200101.nc", pattern)
