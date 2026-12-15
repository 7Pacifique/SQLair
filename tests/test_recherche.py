import sqlite3
import time
from contextlib import closing
from datetime import date
from itertools import product

import pytest

from sqlair import recherche
from sqlair.demo import creer_base
from sqlair.execution import executer


@pytest.mark.parametrize("motif, texte, attendu", [
    ("%école%", "École Les Cocotiers", True),
    ("%ECOLE%", "École Les Cocotiers", True),
    ("%esperance", "Clinique Espérance", True),
    ("%espérance%", "Clinique Esperance", True),
    ("%école%", "École", True),  # accent écrit comme un caractère à part
    ("école", "École Les Cocotiers", False),
    ("_cole", "École", True),
    ("2025-%", "2025-03-01", True),
    ("2025-%", "12025-03", False),
    ("a.c", "abc", False),  # le point n'est pas un joker
    ("a%", "a\nb", True),
    ("5%", 50, True),
    (None, "a", None),
    ("a", None, None),
])
def test_recherche(motif, texte, attendu):
    assert recherche.comparer(motif, texte) is attendu


def test_echappement():
    assert recherche.comparer("100!%", "100%", "!") is True
    assert recherche.comparer("100!%", "1000", "!") is False


def test_meme_resultat_que_sqlite_sans_accent():
    textes = ["".join(t) for n in range(5) for t in product("ab", repeat=n)]
    motifs = ["".join(m) for n in range(5) for m in product("a%_", repeat=n)]
    with closing(sqlite3.connect(":memory:")) as cx:
        for m in motifs:
            for t in textes:
                assert recherche.comparer(m, t) == cx.execute("SELECT ? LIKE ?", (t, m)).fetchone()[0], (m, t)


def test_dans_une_requete(tmp_path):
    base = creer_base(tmp_path / "demo.db", date(2026, 12, 15))
    sql = "SELECT nom FROM clients WHERE nom LIKE '%ecole%'"
    assert executer(base, sql).lignes == [("École Les Cocotiers",)]


def test_motif_hostile_rapide():
    debut = time.monotonic()
    recherche.comparer("%a" * 99 + "%b", "a" * 100_000)
    assert time.monotonic() - debut < 1
