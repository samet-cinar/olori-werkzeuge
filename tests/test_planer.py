"""Offline-Tests fuer den Planer: es wird kein Netzwerk angefasst."""
import json
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "planer"))
import planen  # noqa: E402

BASIS = os.path.join(os.path.dirname(__file__), "..", "planer")


def setup_function(_):
    planen.CFG.clear()
    planen.CFG.update(planen.konfig_laden(os.path.join(BASIS, "config.example.json")))


def test_beitrag_reel_mit_textdatei_und_zusatz():
    plan = json.load(open(os.path.join(BASIS, "plan.example.json"), encoding="utf-8"))
    wann, b = planen.beitrag_bauen(plan[0], BASIS)
    assert wann == "2027-01-11T16:00:00"
    assert b["providers"] == [{"network": "tiktok"}]
    assert b["text"].startswith("Platzhalter-Caption fuer Reel 1.")
    assert "Save this" in b["text"]
    assert b["tiktokData"]["privacyOption"] == "PUBLIC_TO_EVERYONE"
    assert b["firstCommentText"] == "Platzhalter fuer den ersten Kommentar."


def test_beitrag_bilder_sind_post_kein_reel():
    plan = json.load(open(os.path.join(BASIS, "plan.example.json"), encoding="utf-8"))
    _, b = planen.beitrag_bauen(plan[1], BASIS)
    assert b["instagramData"]["type"] == "POST" and b["facebookData"]["type"] == "POST"


def test_umgebungsvariablen_gewinnen(monkeypatch):
    monkeypatch.setenv("METRICOOL_BLOG_ID", "123")
    c = planen.konfig_laden(os.path.join(BASIS, "config.example.json"))
    assert c["metricool"]["blog_id"] == "123"


def test_fehlende_zugangsdaten_brechen_vor_dem_netz_ab():
    try:
        planen.pflicht("shopify", "admin_token")
    except SystemExit as e:
        assert "shopify.admin_token" in str(e)
    else:
        raise AssertionError("haette abbrechen muessen")
