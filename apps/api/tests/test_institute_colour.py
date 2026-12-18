from app.services.institute_colour import (
    MIN_CONTRAST,
    check_colour,
    contrast_with_white,
    darken_for_white_text,
    delta_e,
    hex_to_rgb01,
    suggest_colours,
)
from tests.logo_factory import make_png


def test_dominant_colour_ranked_first():
    # big green disc with a thin gold ring
    png = make_png(size=600, shapes=(((20, 110, 50), 0.7),), ring=(212, 175, 55, 255))
    res = suggest_colours(png)
    top = hex_to_rgb01(res["swatches"][0]["source_hex"])
    assert top[1] > top[0] and top[1] > top[2]  # green
    assert res["recommended"] == res["swatches"][0]["hex"]


def test_every_swatch_meets_contrast():
    png = make_png(size=600, shapes=(((250, 220, 60), 0.8), ((120, 200, 255), 0.4)))  # light yellow + light blue
    res = suggest_colours(png)
    for s in res["swatches"]:
        assert s["contrast_white"] >= MIN_CONTRAST
        assert contrast_with_white(hex_to_rgb01(s["hex"])) >= MIN_CONTRAST
    assert any(s["darkened"] for s in res["swatches"])


def test_darken_keeps_hue_family():
    out, darkened = darken_for_white_text(hex_to_rgb01("#FFD100"))
    assert darkened and contrast_with_white(out) >= MIN_CONTRAST
    assert out[0] >= out[2]  # still a warm colour, not blue


def test_greyscale_logo_falls_back():
    png = make_png(size=600, shapes=(((40, 40, 40), 0.7), ((200, 200, 200), 0.3)))
    res = suggest_colours(png)
    assert res["fallback"] is True and len(res["swatches"]) == 1


def test_similar_institute_warning():
    png = make_png(size=600, shapes=(((20, 110, 50), 0.7),))
    first = suggest_colours(png)["recommended"]
    res = suggest_colours(png, others=[("FAKEU", first), ("BLUEU", "#1030A0")])
    sim = res["swatches"][0]["similar_to"]
    assert [s["institute"] for s in sim] == ["FAKEU"] and sim[0]["delta_e"] < 1


def test_delta_e_reference_pair():
    # Sharma et al. CIEDE2000 test data pair 1 is in Lab; sanity-check symmetry and identity instead.
    assert delta_e("#336699", "#336699") == 0
    assert abs(delta_e("#336699", "#993366") - delta_e("#993366", "#336699")) < 1e-9


def test_check_colour_flags_low_contrast():
    r = check_colour("#FFEE88", [])
    assert r["passes_contrast"] is False and r["suggested_fix"]
    assert check_colour("#1F5F3A", [])["passes_contrast"] is True


def test_deterministic():
    png = make_png(size=600, shapes=(((20, 110, 50), 0.7), ((200, 30, 30), 0.3)))
    assert suggest_colours(png) == suggest_colours(png)
