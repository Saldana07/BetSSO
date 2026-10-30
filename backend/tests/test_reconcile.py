"""Emparejamiento de equipos de la API con el histórico: nunca entre países."""
from types import SimpleNamespace

from ml.ingestion.reconcile_teams import TEAM_ALIASES, normalize, same_country


def _league(name, country="fivethirtyeight_spi"):
    return SimpleNamespace(name=name, country=country)


def test_homonimos_de_otro_pais_no_se_cruzan():
    premier = _league("Barclays Premier League")
    assert same_country(premier, "England")
    assert same_country(premier, "World")                       # Champions, amistosos internacionales
    assert not same_country(premier, "Antigua-And-Barbuda")     # el "Aston Villa" de Antigua (pasó el 30/10)
    assert not same_country(_league("Spanish Primera Division"), "Greece")   # el "Levante" de la 3ª griega
    assert not same_country(_league("Portuguese Liga"), "Brazil")            # un "FC Porto" brasileño


def test_club_de_copas_europeas_solo_con_equipos_de_europa():
    conference = _league("UEFA Europa Conference League")
    assert same_country(conference, "Estonia")
    assert not same_country(conference, "Suriname")             # el "Flora" de Surinam


def test_alias_de_nombres_distintos():
    for api_name, historical in [("Tottenham", "Tottenham Hotspur"), ("Bayern München", "Bayern Munich"),
                                 ("Paris Saint Germain", "Paris Saint-Germain"), ("Rennes", "Stade Rennes")]:
        key = normalize(api_name)
        assert TEAM_ALIASES.get(key, key) == normalize(historical)
