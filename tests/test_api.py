"""L'API testée de bout en bout, avec une fausse IA."""

import json
import sqlite3
import uuid
from contextlib import closing

import pytest
from fastapi.testclient import TestClient

from sqlair import api
from sqlair.ia import IAIndisponible, Traduction


class FausseIA:
    def __init__(self):
        self.sql = "SELECT COUNT(*) AS n FROM clients"
        self.recus = []

    def traduire(self, messages):
        self.recus.append(messages)
        return Traduction(self.sql is not None, self.sql or "", "Explication.", "fausse")


@pytest.fixture
def ia():
    return FausseIA()


@pytest.fixture
def client(tmp_path, ia):
    app = api.creer_app(tmp_path / "data", lambda: ia)
    with TestClient(app, base_url="http://127.0.0.1") as c:
        yield c


@pytest.fixture
def ma_base(tmp_path):
    chemin = tmp_path / "boutique.db"
    with closing(sqlite3.connect(chemin)) as cx, cx:
        cx.execute("CREATE TABLE articles (nom TEXT, photo BLOB, grand INTEGER, infini REAL)")
        cx.execute("INSERT INTO articles VALUES ('Chaise', x'0102', 9007199254740993, 9e999)")
    return chemin


def poser(client, question="Combien de clients ?", **plus):
    r = client.post("/api/questions", json={"question": question, **plus})
    assert r.status_code == 200, r.text
    return r.json()


def envoyer(client, chemin, nom="Ma boutique"):
    return client.post("/api/bases", params={"nom": nom}, content=chemin.read_bytes())


# --- Questions et suivi -------------------------------------------------------

def test_poser_une_question(client):
    r = poser(client)
    assert r["resultat"]["colonnes"] == ["n"] and r["resultat"]["lignes"] == [[44]]
    assert r["sql"].startswith("SELECT") and r["erreur"] is None


def test_le_suivi_passe_par_la_conversation(client, ia):
    premiere = poser(client, "Combien de clients ?")
    poser(client, "Et à Parakou ?", conversation_id=premiere["conversation_id"])
    assert [m["content"] for m in ia.recus[1] if m["role"] == "user"] == ["Combien de clients ?", "Et à Parakou ?"]
    poser(client, "Autre sujet")
    assert [m["content"] for m in ia.recus[2] if m["role"] == "user"] == ["Autre sujet"]


def test_une_conversation_ne_passe_pas_d_une_base_a_l_autre(client, ia, ma_base):
    premiere = poser(client, "Combien de clients ?")
    autre = envoyer(client, ma_base).json()["id"]
    ia.sql = "SELECT nom FROM articles"
    poser(client, "Les articles ?", base_id=autre, conversation_id=premiere["conversation_id"])
    assert "Combien de clients ?" not in json.dumps(ia.recus[1], ensure_ascii=False)


def test_question_impossible_et_requete_refusee(client, ia):
    ia.sql = None
    assert poser(client)["sql"] is None
    ia.sql = "DELETE FROM clients"
    r = poser(client)
    assert "lecture" in r["erreur"] and r["resultat"] is None
    ia.sql = "SELECT COUNT(*) FROM clients"
    assert poser(client)["resultat"]["lignes"] == [[44]]


@pytest.mark.parametrize("corps", [{}, {"question": "   "}, {"question": "x" * 501},
                                   {"question": "a", "conversation_id": "pas-un-uuid"}])
def test_demande_invalide(client, corps):
    r = client.post("/api/questions", json=corps)
    assert r.status_code == 422 and r.json()["detail"].startswith("Demande invalide")


def test_ia_indisponible(tmp_path):
    def panne():
        raise IAIndisponible("Aucune clé API trouvée.")

    with TestClient(api.creer_app(tmp_path, panne), base_url="http://127.0.0.1") as c:
        r = c.post("/api/questions", json={"question": "a"})
        assert r.status_code == 503 and r.json() == {"detail": "Aucune clé API trouvée."}
        assert c.get("/api/bases/demo/historique").json() == []


# --- Historique ---------------------------------------------------------------

def test_historique(client):
    a, b = poser(client, "Première"), poser(client, "Deuxième")
    h = client.get("/api/bases/demo/historique").json()
    assert [e["question"] for e in h] == ["Deuxième", "Première"]
    assert "resultat" not in h[0]
    assert client.delete(f"/api/historique/{a['id']}").status_code == 204
    assert client.delete(f"/api/historique/{a['id']}").status_code == 404
    assert len(client.get("/api/bases/demo/historique").json()) == 1
    assert client.delete("/api/bases/demo/historique").status_code == 204
    assert client.get("/api/bases/demo/historique").json() == []
    assert client.post(f"/api/historique/{b['id']}/relancer").status_code == 404


def test_relancer_n_appelle_pas_l_ia(client, ia):
    a = poser(client)
    r = client.post(f"/api/historique/{a['id']}/relancer").json()
    assert r["resultat"]["lignes"] == [[44]] and len(ia.recus) == 1
    assert len(client.get("/api/bases/demo/historique").json()) == 1


def test_les_resultats_ne_sont_pas_enregistres(client, ia, tmp_path):
    ia.sql = "SELECT nom FROM clients"
    nom = poser(client)["resultat"]["lignes"][0][0]
    assert nom.encode() not in (tmp_path / "data" / "sqlair.db").read_bytes()


def test_l_historique_survit_au_redemarrage(tmp_path, ia):
    for attendu in (0, 1):
        with TestClient(api.creer_app(tmp_path, lambda: ia), base_url="http://127.0.0.1") as c:
            assert len(c.get("/api/bases/demo/historique").json()) == attendu
            poser(c)


# --- Bases --------------------------------------------------------------------

def test_tables_de_la_demo(client):
    tables = {t["nom"]: t for t in client.get("/api/bases/demo/tables").json()}
    assert tables["stock_actuel"]["vue"] and not tables["clients"]["vue"]
    assert {"nom": "ville", "type": "TEXT"} in tables["clients"]["colonnes"]


def test_ajouter_interroger_et_supprimer_sa_base(client, ia, ma_base, tmp_path):
    r = envoyer(client, ma_base)
    assert r.status_code == 201
    base_id = r.json()["id"]
    assert [b["nom"] for b in client.get("/api/bases").json()] == ["Base de démonstration", "Ma boutique"]

    ia.sql = "SELECT * FROM articles"
    ligne = poser(client, base_id=base_id)["resultat"]["lignes"][0]
    assert ligne == ["Chaise", "[données binaires, 2 octets]", "9007199254740993", "inf"]

    assert client.delete(f"/api/bases/{base_id}").status_code == 204
    assert client.get(f"/api/bases/{base_id}/historique").status_code == 404
    assert list((tmp_path / "data" / "bases").iterdir()) == []
    assert ma_base.exists()


def test_la_demo_ne_se_supprime_pas(client):
    assert client.delete("/api/bases/demo").status_code == 409
    poser(client)


@pytest.mark.parametrize("contenu", [b"", b"pas une base" * 500, b"SQLite format 3\x00" + b"\xff" * 5000])
def test_fichier_invalide_refuse_sans_laisser_de_trace(client, contenu, tmp_path):
    r = client.post("/api/bases", params={"nom": "x"}, content=contenu)
    assert r.status_code == 422 and ".tmp" not in r.json()["detail"]
    assert list((tmp_path / "data" / "bases").iterdir()) == []


def test_fichier_trop_gros(client, ma_base, tmp_path, monkeypatch):
    monkeypatch.setattr(api, "TAILLE_BASE_MAX", 1000)
    assert envoyer(client, ma_base).status_code == 413
    assert list((tmp_path / "data" / "bases").iterdir()) == []


def test_un_nom_de_base_ne_choisit_pas_le_fichier(client, ma_base, tmp_path):
    assert envoyer(client, ma_base, "../../pirate").status_code == 201
    assert not list(tmp_path.rglob("*pirate*"))


@pytest.mark.parametrize("base_id", ["inconnue", "..%2Fsqlair", uuid.uuid4().hex])
def test_base_inconnue(client, base_id):
    assert client.get(f"/api/bases/{base_id}/tables").status_code == 404


# --- Requêtes venues d'un autre site ------------------------------------------

@pytest.mark.parametrize("origine", ["https://pirate.example", "http://127.0.0.1:9999", "null"])
def test_autre_site_refuse(client, ma_base, origine):
    entetes = {"origin": origine}
    assert client.post("/api/questions", json={"question": "a"}, headers=entetes).status_code == 403
    assert client.post("/api/bases?nom=x", content=ma_base.read_bytes(), headers=entetes).status_code == 403
    assert len(client.get("/api/bases").json()) == 1


def test_notre_page_est_acceptee(client):
    assert client.get("/api/bases", headers={"origin": "http://127.0.0.1"}).status_code == 200


def test_domaine_etranger_refuse(client):
    assert client.get("/api/bases", headers={"host": "pirate.example"}).status_code == 400


# --- Page et export -----------------------------------------------------------

def test_la_page_et_ses_fichiers(client):
    r = client.get("/")
    assert r.status_code == 200 and "De la demande" in r.text
    for fichier, type_ in [("app.js", "text/javascript"), ("style.css", "text/css"), ("polices/texte.woff2", "font/woff2")]:
        r = client.get(f"/{fichier}")
        assert r.status_code == 200 and r.headers["content-type"].startswith(type_), fichier


def test_exporter(client, ia):
    ia.sql = "SELECT nom FROM categories ORDER BY nom"
    r = client.get(f"/api/historique/{poser(client)['id']}/csv")
    assert r.status_code == 200 and "attachment" in r.headers["content-disposition"]
    assert r.content.decode("utf-8-sig").splitlines()[:2] == ["nom", "Alimentation"]
    ia.sql = None
    assert client.get(f"/api/historique/{poser(client)['id']}/csv").status_code == 409
    ia.sql = "DROP TABLE clients"
    assert client.get(f"/api/historique/{poser(client)['id']}/csv").status_code == 422
