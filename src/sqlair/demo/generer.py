"""Génère la base de démonstration.

Plutôt que de tirer chaque table au hasard séparément, on rejoue la vie de
l'entreprise jour après jour : commandes, livraisons, réapprovisionnements,
paiements. Les tables sont ainsi cohérentes entre elles (on ne livre jamais un
produit absent du stock, on ne paie jamais plus que le total, etc.).
"""

from __future__ import annotations

import os
import random
import sqlite3
from collections import defaultdict
from datetime import date, timedelta
from pathlib import Path

from .catalogue import ENTREPRISES, NOMS, PRENOMS, PRODUIT_INVENDU, PRODUITS, VILLES

SCHEMA = Path(__file__).with_name("schema.sql")
DUREE = 730  # jours d'activité
NB_PARTICULIERS = 30
NB_SANS_COMMANDE = 3  # clients inscrits qui n'ont jamais commandé

# Activité selon le mois : fêtes de décembre, rentrée de septembre-octobre.
SAISON = {9: 1.3, 10: 1.2, 11: 1.1, 12: 1.7, 1: 0.8, 2: 0.85}


def creer_base(chemin: str | Path, date_fin: date | None = None, graine: int = 2027) -> Path:
    """Crée la base à `chemin` (remplacée si elle existe).

    Même `date_fin` et même `graine` : mêmes données. Par défaut, les données
    s'arrêtent aujourd'hui.
    """
    chemin = Path(chemin)
    chemin.parent.mkdir(parents=True, exist_ok=True)
    # On écrit à côté puis on remplace d'un coup : si la génération échoue,
    # l'ancienne base reste intacte.
    provisoire = chemin.with_name(chemin.name + ".tmp")
    provisoire.unlink(missing_ok=True)
    try:
        cx = sqlite3.connect(provisoire)
        try:
            # SQLite ne vérifie les clés étrangères que si on le demande.
            cx.execute("PRAGMA foreign_keys = ON")
            cx.executescript(SCHEMA.read_text(encoding="utf-8"))
            with cx:  # une seule transaction : tout est enregistré, ou rien
                _remplir(cx, date_fin or date.today(), random.Random(graine))
        finally:
            cx.close()
        os.replace(provisoire, chemin)
    finally:
        provisoire.unlink(missing_ok=True)
    return chemin


def _remplir(cx: sqlite3.Connection, fin: date, rnd: random.Random) -> None:
    debut = fin - timedelta(days=DUREE - 1)
    hausse = fin - timedelta(days=365)  # les prix ont augmenté il y a un an
    produits = _inserer_produits(cx)
    clients = _inserer_clients(cx, debut, fin, rnd)

    vendables = [p for p in produits if p["vendable"]]
    acheteurs = clients[:-NB_SANS_COMMANDE]
    stock: dict[int, int] = {}
    a_livrer = defaultdict(list)  # date de livraison -> commandes
    paiements = []

    def mouvement(produit_id, sens, quantite, jour, commande_id=None):
        stock[produit_id] = stock.get(produit_id, 0) + (quantite if sens == "entree" else -quantite)
        cx.execute(
            "INSERT INTO mouvements_stock (produit_id, type, quantite, date_mouvement, commande_id)"
            " VALUES (?, ?, ?, ?, ?)",
            (produit_id, sens, quantite, jour.isoformat(), commande_id),
        )

    for p in produits:
        mouvement(p["id"], "entree", max(2, p["seuil"] * 3), debut)

    for n in range(DUREE):
        jour = debut + timedelta(days=n)

        # Réapprovisionnement : le fournisseur met environ deux semaines, d'où des alertes de stock.
        for p in vendables:
            if stock[p["id"]] < p["seuil"] and rnd.random() < 0.07:
                mouvement(p["id"], "entree", p["seuil"] * rnd.randint(1, 3), jour)

        # Nouvelles commandes : fermé le dimanche, activité en légère croissance.
        if jour.weekday() != 6:
            activite = 1.5 * SAISON.get(jour.month, 1.0) * (1 + 0.35 * n / DUREE)
            nombre = sum(rnd.random() < activite / 5 for _ in range(5))
            for _ in range(nombre):
                inscrits = [c for c in acheteurs if c["inscription"] <= jour]
                client = rnd.choices(inscrits, [c["poids"] for c in inscrits])[0]
                _commander(cx, client, vendables, jour, jour < hausse, fin, a_livrer, paiements, rnd)

        # Livraisons du jour, avec réapprovisionnement urgent si le stock manque.
        for commande_id, lignes in a_livrer.pop(jour, []):
            for p, quantite in lignes:
                if stock[p["id"]] < quantite:
                    mouvement(p["id"], "entree", p["seuil"] + quantite, jour)
                mouvement(p["id"], "sortie", quantite, jour, commande_id)

    cx.executemany(
        "INSERT INTO paiements (commande_id, montant, mode, date_paiement) VALUES (?, ?, ?, ?)",
        sorted(paiements, key=lambda p: p[3]),
    )


def _inserer_produits(cx) -> list[dict]:
    produits = []
    for categorie, articles in PRODUITS.items():
        categorie_id = cx.execute("INSERT INTO categories (nom) VALUES (?)", (categorie,)).lastrowid
        articles = [(a, True) for a in articles]
        if categorie == PRODUIT_INVENDU[0]:
            articles.append((PRODUIT_INVENDU[1], False))
        for (nom, achat, vente, seuil, habituelle), vendable in articles:
            produit_id = cx.execute(
                "INSERT INTO produits (nom, categorie_id, prix_achat, prix_vente, seuil_alerte)"
                " VALUES (?, ?, ?, ?, ?)",
                (nom, categorie_id, achat, vente, seuil),
            ).lastrowid
            produits.append({"id": produit_id, "prix": vente, "seuil": seuil,
                             "habituelle": habituelle, "vendable": vendable})
    return produits


def _inserer_clients(cx, debut: date, fin: date, rnd: random.Random) -> list[dict]:
    noms = rnd.sample([f"{p} {n}" for p in PRENOMS for n in NOMS], NB_PARTICULIERS)
    fiches = [(n, "particulier") for n in noms] + [(n, "entreprise") for n in ENTREPRISES]
    rnd.shuffle(fiches)

    # Un tiers des clients est déjà là au départ, les autres arrivent ensuite.
    anciens = len(fiches) // 3
    dates = [debut - timedelta(days=rnd.randint(1, 300)) for _ in range(anciens)]
    dates += [debut + timedelta(days=rnd.randint(0, DUREE - 30)) for _ in fiches[anciens:]]

    clients = []
    for i, ((nom, type_), inscription) in enumerate(zip(fiches, sorted(dates)), start=1):
        ville = rnd.choices(list(VILLES), list(VILLES.values()))[0]
        cx.execute(
            "INSERT INTO clients (id, nom, type, telephone, ville, date_inscription)"
            " VALUES (?, ?, ?, ?, ?, ?)",
            (i, nom, type_, f"01 00 00 00 {i:02d}", ville, inscription.isoformat()),
        )
        # Quelques clients fidèles font l'essentiel des commandes ; les entreprises achètent plus.
        poids = rnd.paretovariate(1.6) * (2 if type_ == "entreprise" else 1)
        clients.append({"id": i, "type": type_, "inscription": inscription, "poids": min(poids, 12)})
    return clients


def _commander(cx, client, vendables, jour, ancien_prix, fin, a_livrer, paiements, rnd) -> None:
    entreprise = client["type"] == "entreprise"
    annulee = rnd.random() < 0.05
    livraison = jour + timedelta(days=rnd.choice([0, 1, 1, 2, 3, 5, 8]))
    # Pas encore livrée à la fin de la période : la commande reste en attente.
    statut = "annulee" if annulee else "livree" if livraison <= fin else "en_attente"
    commande_id = cx.execute(
        "INSERT INTO commandes (client_id, date_commande, statut) VALUES (?, ?, ?)",
        (client["id"], jour.isoformat(), statut),
    ).lastrowid

    lignes, total = [], 0
    articles = rnd.sample(vendables, rnd.randint(2, 6) if entreprise else rnd.randint(1, 3))
    for p in articles:
        base = p["habituelle"] if entreprise else max(1, p["habituelle"] // 3)
        quantite = rnd.randint(1, base + 1)
        # Avant la hausse : 6 % moins cher, arrondi à 50 FCFA.
        prix = round(p["prix"] * 0.94 / 50) * 50 if ancien_prix else p["prix"]
        cx.execute("INSERT INTO lignes_commande VALUES (?, ?, ?, ?)",
                   (commande_id, p["id"], quantite, prix))
        lignes.append((p, quantite))
        total += quantite * prix

    if annulee:
        return
    if statut == "livree":
        a_livrer[livraison].append((commande_id, lignes))

    # Paiement : comptant le plus souvent, en deux fois ou plus tard pour les entreprises.
    modes = {"especes": 2, "mobile_money": 3, "virement": 5} if entreprise \
        else {"especes": 4, "mobile_money": 6}
    mode = rnd.choices(list(modes), list(modes.values()))[0]
    cas = rnd.random()
    if cas < (0.45 if entreprise else 0.85):
        versements = [(total, 0)]
    elif cas < 0.95:
        acompte = round(total * rnd.choice([0.3, 0.5]) / 100) * 100
        versements = [(acompte, 0), (total - acompte, rnd.randint(10, 60))]
    else:
        versements = []  # impayé
    for montant, delai in versements:
        quand = jour + timedelta(days=delai)
        if montant > 0 and quand <= fin:  # un versement à venir n'existe pas encore
            paiements.append((commande_id, montant, mode, quand.isoformat()))
