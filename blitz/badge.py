"""shields.io endpoint badge from a `blitz run --json` result.

    blitz run . --json blitz.json && blitz badge blitz.json --out blitz-badge.json

README:
    ![Blitz score](https://img.shields.io/endpoint?url=<raw URL of blitz-badge.json>)
"""


def color_for(score):
    if score >= 90:
        return "brightgreen"
    if score >= 80:
        return "green"
    if score >= 65:
        return "yellowgreen"
    if score >= 50:
        return "yellow"
    if score >= 35:
        return "orange"
    return "red"


def badge_from_run(out, use="before"):
    run, fix = out["run"], out.get("fix") or {}
    score = fix.get("score_after", run["score"]) if use == "after" else run["score"]
    return {
        "schemaVersion": 1,
        "label": "blitz mutation score",
        "message": f"{score}%",
        "color": color_for(score),
        "namedLogoColor": "white",
    }
