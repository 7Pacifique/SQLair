"""L'évaluation n'a de valeur que si son juge est fiable."""

import pytest

from sqlair.demo import creer_base
from sqlair.evaluation.__main__ import JOUR, juger, lire_questions
from sqlair.evaluation.comparer import meme_reponse
from sqlair.assistant import Reponse
from sqlair.execution import executer

QUESTIONS = lire_questions()


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return creer_base(tmp_path_factory.mktemp("eval") / "demo.db", JOUR)


@pytest.mark.parametrize("q", [q for q in QUESTIONS if "sql" in q], ids=lambda q: q["texte"])
def test_chaque_reference_a_une_reponse(base, q):
    lignes = executer(base, q["sql"]).lignes
    assert lignes and all(v is not None for ligne in lignes for v in ligne)


def test_questions_bien_formees():
    textes = [q["texte"] for q in QUESTIONS]
    assert len(set(textes)) == len(textes)
    for q in QUESTIONS:
        assert ("sql" in q) != q.get("impossible", False)
        assert q.get("suite_de", textes[0]) in textes


@pytest.mark.parametrize("attendu, obtenu, ordre, egal", [
    ([(1,)], [(1,)], False, True),
    ([(1,)], [(2,)], False, False),
    ([("a", 1), ("b", 2)], [("b", 2), ("a", 1)], False, True),
    ([("a", 1), ("b", 2)], [("b", 2), ("a", 1)], True, False),
    ([("a", 1), ("b", 2)], [(1, "a"), (2, "b")], True, True),  # colonnes inversées
    ([("a",), ("b",)], [("a", 9), ("b", 8)], False, True),  # colonne en plus
    ([("a", 1), ("b", 2)], [("a", 2), ("b", 1)], False, False),  # valeurs mal associées
    ([("a", 1)], [("a",)], False, False),  # colonne manquante
    ([("a",)], [("a",), ("a",)], False, False),  # ligne en trop
    ([(43780.24,)], [(43780,)], False, True),
    ([], [], False, True),
])
def test_comparaison(attendu, obtenu, ordre, egal):
    assert meme_reponse(attendu, obtenu, ordre) is egal


def test_le_juge(base):
    compter = QUESTIONS[0]
    assert juger(compter, Reponse("", "", "x", executer(base, "SELECT COUNT(id) FROM clients")), base)
    assert not juger(compter, Reponse("", "", "x", executer(base, "SELECT COUNT(*) FROM produits")), base)
    assert not juger(compter, Reponse("", "je ne sais pas"), base)
    assert juger({"impossible": True}, Reponse("", "hors sujet"), base)
    assert not juger({"impossible": True}, Reponse("", "", "SELECT 1"), base)
