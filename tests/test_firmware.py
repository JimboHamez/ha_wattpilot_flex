"""Tests for the firmware version parser.

The charger names a release candidate in git-describe form: a Wattpilot Flex on
44.0-rc1 reported ``fwv`` (installed) as ``44.0-rc1-4-g065980e095`` and ``onv``
(offered) as ``44.0-rc1-4``. ``packaging`` rejects the first outright, which
disabled every firmware-gated entity and left the update entity offering the
firmware the charger already ran. These are the strings it reported.
"""

from __future__ import annotations

import pytest

pytest.importorskip("wattpilot_api", reason="integration import unavailable")
from packaging.version import Version

from custom_components.wattpilot_flex.firmware import parse_firmware_version

INSTALLED_RC = "44.0-rc1-4-g065980e095"
OFFERED_RC = "44.0-rc1-4"


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("43.5", "43.5"),
        (" 43.5 ", "43.5"),
        (41, "41"),
        (OFFERED_RC, "44.0rc1.post4"),
        (INSTALLED_RC, "44.0rc1.post4"),
        ("44.0-RC1-4-G065980E095", "44.0rc1.post4"),
        ("V1.2.3-beta4", "1.2.3b4"),
        # Names PEP 440 rejects go through the older free-form cleanup.
        ("1.x", "1.0"),
        ("V1.2.3-beta4 final", "1.2.3b4"),
    ],
)
def test_parses_the_names_a_charger_reports(raw, expected):
    """Each form parses to the PEP 440 version it stands for."""
    assert parse_firmware_version(raw) == Version(expected)


@pytest.mark.parametrize("raw", [None, "", "garbage"])
def test_rejects_what_is_not_a_version(raw):
    """A missing or unreadable name parses to None instead of raising."""
    assert parse_firmware_version(raw) is None


def test_a_release_candidate_names_one_version_both_ways():
    """The installed and the offered name of one build are the same version."""
    assert parse_firmware_version(INSTALLED_RC) == parse_firmware_version(OFFERED_RC)


def test_release_candidates_sort_the_way_git_describe_implies():
    """A build after an rc tag sorts after it, and before the release itself."""
    names = ["44.0", "44.0-rc1-5-gabcdef0", "43.5", "44.0-rc1", INSTALLED_RC]

    assert sorted(names, key=parse_firmware_version) == [
        "43.5",
        "44.0-rc1",
        INSTALLED_RC,
        "44.0-rc1-5-gabcdef0",
        "44.0",
    ]
