"""shields.io badge."""

from blitz.badge import badge_from_run, color_for
from tests.test_github import DATA


def test_badge():
    assert badge_from_run(DATA) == {"schemaVersion": 1, "label": "blitz mutation score", "message": "0%",
                                    "color": "red", "namedLogoColor": "white"}
    assert badge_from_run(DATA, use="after")["message"] == "50%"
    assert color_for(92) == "brightgreen" and color_for(55) == "yellow"
