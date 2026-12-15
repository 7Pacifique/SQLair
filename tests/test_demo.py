"""La base de démo doit être cohérente : chaque test est une règle de gestion."""

import sqlite3
from datetime import date

import pytest

from sqlair.demo import creer_base
from sqlair.demo.__main__ import main

FIN = date(2026, 12, 15)


@pytest.fixture(scope="module")
def cx(tmp_path_factory):
    connexion = sqlite3.connect(creer_base(tmp_path_factory.mktemp("demo") / "demo.db", FIN))
    connexion.execute("PRAGMA foreign_keys = ON")
    yield connexion
    connexion.close()


def valeur(cx, sql):
    return cx.execute(sql).fetchone()[0]


# Chaque requête cherche des lignes qui violent la règle : elle doit en trouver zéro.
VIOLATIONS = {
    "commande sans ligne":
        "SELECT * FROM commandes WHERE id NOT IN (SELECT commande_id FROM lignes_commande)",
    "commande avant l'inscription du client":
        "SELECT * FROM commandes c JOIN clients k ON k.id = c.client_id WHERE c.date_commande < k.date_inscription",
    "commande payée au-delà de son total":
        "SELECT * FROM soldes_commandes WHERE reste_a_payer < 0",
    "paiement sur une commande annulée":
        "SELECT * FROM paiements p JOIN commandes c ON c.id = p.commande_id WHERE c.statut = 'annulee'",
    "paiement avant la commande":
        "SELECT * FROM paiements p JOIN commandes c ON c.id = p.commande_id WHERE p.date_paiement < c.date_commande",
    "sortie de stock avant la commande":
        "SELECT * FROM mouvements_stock m JOIN commandes c ON c.id = m.commande_id WHERE m.date_mouvement < c.date_commande",
    "stock négatif à un moment donné": """
        SELECT * FROM (SELECT SUM(CASE type WHEN 'entree' THEN quantite ELSE -quantite END)
                              OVER (PARTITION BY produit_id ORDER BY id) AS solde
                       FROM mouvements_stock) WHERE solde < 0""",
    "ligne livrée sans la sortie de stock correspondante": """
        SELECT l.commande_id, l.produit_id, l.quantite FROM lignes_commande l
        JOIN commandes c ON c.id = l.commande_id WHERE c.statut = 'livree'
        EXCEPT SELECT commande_id, produit_id, quantite FROM mouvements_stock""",
    "sortie de stock sans ligne livrée correspondante": """
        SELECT commande_id, produit_id, quantite FROM mouvements_stock WHERE type = 'sortie'
        EXCEPT SELECT l.commande_id, l.produit_id, l.quantite FROM lignes_commande l
        JOIN commandes c ON c.id = l.commande_id WHERE c.statut = 'livree'""",
    "date dans le futur": f"""
        SELECT date_commande FROM commandes WHERE date_commande > '{FIN}'
        UNION ALL SELECT date_paiement FROM paiements WHERE date_paiement > '{FIN}'
        UNION ALL SELECT date_mouvement FROM mouvements_stock WHERE date_mouvement > '{FIN}'
        UNION ALL SELECT date_inscription FROM clients WHERE date_inscription > '{FIN}'""",
    "clé étrangère cassée": "PRAGMA foreign_key_check",
}


@pytest.mark.parametrize("regle", VIOLATIONS)
def test_aucune_violation(cx, regle):
    assert cx.execute(VIOLATIONS[regle]).fetchall() == []


# À l'inverse, ces cas doivent exister pour que les questions de démo aient une réponse.
@pytest.mark.parametrize("sql", [
    "SELECT COUNT(*) FROM clients WHERE id NOT IN (SELECT client_id FROM commandes)",
    "SELECT COUNT(*) FROM produits WHERE id NOT IN (SELECT produit_id FROM lignes_commande)",
    "SELECT COUNT(*) FROM stock_actuel WHERE quantite < seuil_alerte",
    "SELECT COUNT(*) FROM soldes_commandes WHERE reste_a_payer > 0",
    "SELECT COUNT(*) FROM commandes WHERE statut = 'annulee'",
    "SELECT COUNT(*) FROM commandes WHERE statut = 'en_attente'",
])
def test_cas_interessant_present(cx, sql):
    assert valeur(cx, sql) > 0


def test_la_vue_des_soldes_ne_compte_rien_deux_fois(cx):
    total = valeur(cx, """SELECT SUM(quantite * prix_unitaire) FROM lignes_commande l
                          JOIN commandes c ON c.id = l.commande_id WHERE c.statut <> 'annulee'""")
    assert valeur(cx, "SELECT SUM(total) FROM soldes_commandes") == total
    assert valeur(cx, "SELECT SUM(paye) FROM soldes_commandes") == valeur(cx, "SELECT SUM(montant) FROM paiements")


@pytest.mark.parametrize("sql", [
    "INSERT INTO commandes (client_id, date_commande, statut) VALUES (9999, '2026-01-01', 'livree')",
    "INSERT INTO commandes (client_id, date_commande, statut) VALUES (1, '01/02/2026', 'livree')",
    "INSERT INTO commandes (client_id, date_commande, statut) VALUES (1, '2026-01-01', 'perdue')",
    "INSERT INTO lignes_commande VALUES (1, 23, -2, 500)",
    "INSERT INTO paiements (commande_id, montant, mode, date_paiement) VALUES (1, 'mille', 'especes', '2026-01-01')",
])
def test_le_schema_refuse_les_donnees_invalides(cx, sql):
    with pytest.raises(sqlite3.IntegrityError):
        cx.execute(sql)
    cx.rollback()


def _contenu(chemin):
    cx = sqlite3.connect(chemin)
    try:
        return list(cx.iterdump())
    finally:
        cx.close()


def test_meme_date_memes_donnees(tmp_path):
    a = creer_base(tmp_path / "a.db", FIN)
    b = creer_base(tmp_path / "b.db", FIN)
    assert _contenu(a) == _contenu(b)


def test_la_commande_n_ecrase_pas_un_fichier_existant(tmp_path, capsys):
    fichier = tmp_path / "ma_base.db"
    fichier.write_text("important")
    assert main(["--sortie", str(fichier)]) == 1
    assert fichier.read_text() == "important"
    assert "--force" in capsys.readouterr().err
    assert main(["--sortie", str(fichier), "--force"]) == 0
    assert "commandes" in capsys.readouterr().out
