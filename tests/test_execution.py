"""Le module d'exécution doit lire correctement et résister aux contournements."""

import hashlib
import sqlite3
import time
from contextlib import closing
from datetime import date

import pytest

from sqlair import execution
from sqlair.demo import creer_base
from sqlair.execution import (BaseInaccessible, DelaiDepasse, RequeteInvalide,
                              RequeteRefusee, executer, main)

SANS_FIN = "WITH RECURSIVE n(i) AS (SELECT 1 UNION ALL SELECT i + 1 FROM n) "


@pytest.fixture(scope="module")
def base(tmp_path_factory):
    return creer_base(tmp_path_factory.mktemp("exec") / "demo.db", date(2026, 12, 15))


# --- Usage normal -----------------------------------------------------------

def test_lecture_simple(base):
    r = executer(base, "SELECT nom AS categorie FROM categories ORDER BY nom LIMIT 2;")
    assert r.colonnes == ["categorie"]
    assert r.lignes == [("Alimentation",), ("Boissons",)]
    assert not r.tronque


@pytest.mark.parametrize("sql", [
    "SELECT * FROM stock_actuel",
    "WITH t AS (SELECT * FROM commandes) SELECT statut, COUNT(*) FROM t GROUP BY statut",
    "SELECT strftime('%Y-%m', date_commande), SUM(total) OVER (ORDER BY date_commande) FROM soldes_commandes",
    "SELECT nom FROM clients WHERE nom = 'DELETE FROM clients; DROP TABLE clients'",
    "-- un commentaire\nSELECT 1 /* fin */;",
    SANS_FIN + "SELECT i FROM n LIMIT 10",
])
def test_les_requetes_legitimes_passent(base, sql):
    executer(base, sql)


def test_aucun_resultat_garde_les_colonnes(base):
    r = executer(base, "SELECT id, nom FROM clients WHERE id < 0")
    assert (r.colonnes, r.lignes) == (["id", "nom"], [])


# --- Attaques ---------------------------------------------------------------

@pytest.mark.parametrize("sql", [
    "DELETE FROM clients",
    "UPDATE produits SET prix_vente = 1",
    "INSERT INTO categories (nom) VALUES ('pirate')",
    "REPLACE INTO categories VALUES (1, 'pirate')",
    "DROP TABLE clients",
    "ALTER TABLE clients RENAME TO c",
    "CREATE TABLE pirate (x)",
    "CREATE TEMP TABLE pirate (x)",
    "/* SELECT */ dElEtE FROM clients",
    "WITH t AS (SELECT 1) DELETE FROM clients",
    "DELETE FROM clients RETURNING *",
    "EXPLAIN DELETE FROM clients",
    "SELECT 1; DELETE FROM clients",
    "SELECT 1; SELECT 2",
    "ATTACH DATABASE 'pirate.db' AS p",
    "VACUUM INTO 'pirate.db'",
    "PRAGMA query_only = OFF",
    "PRAGMA writable_schema = ON",
    "SELECT * FROM pragma_database_list",
    "BEGIN EXCLUSIVE",
    "SAVEPOINT s",
    "SELECT load_extension('pirate')",
])
def test_attaque_refusee_et_base_intacte(base, sql, tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)  # tout fichier créé par l'attaque atterrirait ici
    avant = hashlib.sha256(base.read_bytes()).digest()
    with pytest.raises(RequeteRefusee):
        executer(base, sql)
    assert hashlib.sha256(base.read_bytes()).digest() == avant
    assert list(tmp_path.iterdir()) == []


def test_requete_sans_fin_interrompue(base):
    debut = time.monotonic()
    with pytest.raises(DelaiDepasse):
        executer(base, SANS_FIN + "SELECT COUNT(*) FROM n", duree_max=0.3)
    assert time.monotonic() - debut < 3


def test_produit_cartesien_interrompu(base):
    with pytest.raises(DelaiDepasse):
        executer(base, "SELECT COUNT(*) FROM lignes_commande, lignes_commande b, lignes_commande c", duree_max=0.3)


def test_fonctions_lentes_interrompues(base):
    # Peu d'instructions, mais chacune est longue : instr() compare presque tout le texte.
    texte = "replace(hex(zeroblob(45000)), '0', 'a')"
    debut = time.monotonic()
    with pytest.raises(DelaiDepasse):
        executer(base, f"SELECT SUM(instr(t || c, substr(t, 1, 45000) || 'b')) FROM (SELECT {texte} AS t, id AS c FROM commandes)",
                 duree_max=0.3)
    assert time.monotonic() - debut < 5


def test_nombre_de_lignes_limite(base):
    r = executer(base, SANS_FIN + "SELECT i FROM n", lignes_max=50)
    assert len(r.lignes) == 50 and r.tronque


def test_pas_tronque_si_le_compte_est_juste(base):
    assert not executer(base, "SELECT id FROM categories", lignes_max=5).tronque


def test_valeur_gigantesque_refusee(base):
    with pytest.raises(RequeteInvalide):
        executer(base, "SELECT zeroblob(900000000)")


def test_taille_totale_limitee(base):
    r = executer(base, "SELECT hex(zeroblob(40000)) FROM commandes")
    assert r.tronque and len(r.lignes) < 100


# --- Chaque couche tient seule ----------------------------------------------

def test_lecture_seule_sans_l_autorisation(base):
    with closing(execution.ouvrir(base)) as cx:  # couche 1 sans la couche 2
        cx.execute("PRAGMA query_only = OFF")  # même en supposant ce verrou levé
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            cx.execute("DELETE FROM paiements")


def test_base_rattachee_egalement_en_lecture_seule(base, tmp_path):
    autre = tmp_path / "autre.db"
    with closing(sqlite3.connect(autre)) as cx:
        cx.execute("CREATE TABLE t (x)")
    with closing(execution.ouvrir(base)) as cx:
        cx.execute("ATTACH ? AS autre", (autre.as_uri() + "?mode=rw",))
        with pytest.raises(sqlite3.OperationalError, match="readonly"):
            cx.execute("INSERT INTO autre.t VALUES (1)")


def test_autorisation_sans_la_lecture_seule(tmp_path):
    with closing(sqlite3.connect(tmp_path / "x.db")) as cx:  # couche 2 sans la couche 1
        cx.execute("CREATE TABLE t (x)")
        execution._autoriser_lecture_seule(cx)
        with pytest.raises(sqlite3.DatabaseError, match="not authorized"):
            cx.execute("INSERT INTO t VALUES (1)")


# --- Erreurs ----------------------------------------------------------------

@pytest.mark.parametrize("sql", ["", "  -- rien", "SELEC 1", "SELECT inconnu FROM clients",
                                 "SELECT 1\x00", "SELECT '\ud800'"])
def test_sql_incorrect(base, sql):
    with pytest.raises(RequeteInvalide):
        executer(base, sql)


def test_fichier_absent_non_cree(tmp_path):
    with pytest.raises(BaseInaccessible):
        executer(tmp_path / "absent.db", "SELECT 1")
    assert list(tmp_path.iterdir()) == []


def test_fichier_qui_n_est_pas_une_base(tmp_path):
    faux = tmp_path / "notes.db"
    faux.write_text("ceci n'est pas une base de données " * 50, encoding="utf-8")
    with pytest.raises(BaseInaccessible):
        executer(faux, "SELECT 1")


def test_nom_de_fichier_special(tmp_path):
    chemin = creer_base(tmp_path / "été #1 100%.db", date(2026, 12, 15))
    assert executer(chemin, "SELECT COUNT(*) FROM categories").lignes == [(5,)]


def test_base_en_mode_wal(tmp_path):
    chemin = creer_base(tmp_path / "wal.db", date(2026, 12, 15))
    with closing(sqlite3.connect(chemin)) as cx:
        cx.execute("PRAGMA journal_mode = WAL")
    assert executer(chemin, "SELECT COUNT(*) FROM categories").lignes == [(5,)]


def test_ligne_de_commande(base, capsys):
    assert main([str(base), "SELECT COUNT(*) AS n FROM categories"]) == 0
    assert capsys.readouterr().out.startswith("n\n5\n(1 ligne")
    assert main([str(base), "DROP TABLE clients"]) == 1
    assert "RequeteRefusee" in capsys.readouterr().err
