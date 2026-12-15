"""Relais entre fournisseurs, sans réseau : on remplace le transport HTTP."""

import json

import httpx2
import pytest

from sqlair.ia import IA, IAIndisponible

BON = {"possible": True, "sql": "SELECT 1", "explication": "Un."}


@pytest.fixture
def ia(monkeypatch):
    """ia({"groq": réponse, "gemini": réponse}) ; réponse = code HTTP, texte, ou exception."""
    monkeypatch.setenv("GROQ_API_KEY", "gsk_secret")
    monkeypatch.setenv("GEMINI_API_KEY", "AIza_secret")

    def creer(reponses, **options):
        appels = []

        def repondre(requete):
            nom = "groq" if "groq" in requete.url.host else "gemini"
            appels.append((nom, json.loads(requete.content)))
            r = reponses[nom]
            if isinstance(r, Exception):
                raise r
            if isinstance(r, int):
                return httpx2.Response(r, json={"error": {"message": "Incorrect API key: gsk_secret"}})
            return httpx2.Response(200, json={
                "id": "x", "object": "chat.completion", "created": 0, "model": "m",
                "choices": [{"index": 0, "finish_reason": "stop",
                             "message": {"role": "assistant", "content": r}}]})

        objet = IA(**options)
        http = httpx2.Client(transport=httpx2.MockTransport(repondre))
        objet.clients = [(n, c.with_options(http_client=http), m) for n, c, m in objet.clients]
        objet.appels = appels
        return objet

    return creer


def test_groq_en_premier(ia):
    x = ia({"groq": json.dumps(BON), "gemini": 500})
    t = x.traduire([{"role": "user", "content": "q"}])
    assert (t.sql, t.fournisseur) == ("SELECT 1", "groq")
    assert len(x.appels) == 1
    assert x.appels[0][1]["response_format"]["json_schema"]["strict"] is True


@pytest.mark.parametrize("panne", [
    429, 401, 500, httpx2.ConnectError("coupé"), httpx2.ReadTimeout("lent"),
    "pas du json", "[]", '{"possible": true}', json.dumps({**BON, "sql": " "}),
])
def test_relais_gemini(ia, panne):
    assert ia({"groq": panne, "gemini": json.dumps(BON)}).traduire([]).fournisseur == "gemini"


def test_tout_en_panne_sans_montrer_la_cle(ia):
    with pytest.raises(IAIndisponible) as e:
        ia({"groq": 401, "gemini": 429}).traduire([])
    assert "clé API refusée" in str(e.value) and "limite" in str(e.value)
    assert "secret" not in str(e.value)


def test_un_seul_fournisseur(ia):
    with pytest.raises(IAIndisponible):
        ia({"groq": 429, "gemini": json.dumps(BON)}, seulement="groq").traduire([])


def test_aucune_cle(monkeypatch):
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.setenv("GEMINI_API_KEY", " ")
    with pytest.raises(IAIndisponible, match="GROQ_API_KEY"):
        IA()
