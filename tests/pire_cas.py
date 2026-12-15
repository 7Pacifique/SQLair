"""Outil de développement : l'interface face à des données pénibles mais plausibles.

    python tests/pire_cas.py      puis http://127.0.0.1:8011

Aucune IA n'est appelée : ce que l'on tape dans la page est exécuté comme du SQL.
Les données entrent par le chemin normal (une vraie base et l'API), la page n'est
pas modifiée. Choisir « Pire cas », « Vide » ou « Une ligne » dans la liste des bases.
"""

import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path

import uvicorn

from sqlair.api import creer_app
from sqlair.depot import Depot
from sqlair.ia import Traduction

CLIENTS = [
    # nom, courriel, ville, solde, inscription
    ("Groupement des Femmes Transformatrices de Karité et d'Anacarde de l'Atacora-Donga et du Borgou",
     "secretariat.general@groupement-femmes-transformatrices-atacora.example.org", "Natitingou", 987654321012, "2026-01-31"),
    ("Jo", None, None, 0, "2026-02-28"),
    ("<img src=x onerror=alert(1)> & Fils", "a@b.bj", "Cotonou", -125000.5, "2026-03-31"),
    ("🧵 Couture Sènami 🪡", "couture@example.bj", "Abomey-Calavi", 1, "2026-05-31"),
    ("مؤسسة النور للتجارة", "nour@example.com", "Malanville", 42000, "2026-06-30"),
    ("Établissements O'Brien-d'Almeida", "contact@example.bj", "Porto-Novo", 0.333333333, "2026-12-01"),
]


class SqlDirect:
    def traduire(self, messages):
        question = messages[-1]["content"]
        if question.startswith("impossible"):
            return Traduction(False, "", "Le schéma ne contient aucune information sur les salaires. " * 4, "test")
        return Traduction(True, question, "Explication de test, sur une ou deux phrases comme celles de l'IA. "
                          "On additionne les montants non annulés de la période demandée.", "test")


def creer(chemin: Path, clients) -> Path:
    with closing(sqlite3.connect(chemin)) as cx, cx:
        cx.execute("CREATE TABLE clients (nom TEXT, courriel TEXT, ville TEXT, solde_fcfa, date_inscription TEXT)")
        cx.executemany("INSERT INTO clients VALUES (?, ?, ?, ?, ?)", clients)
        cx.execute("CREATE TABLE " + "une_table_au_nom_particulierement_long_exportee_d_un_ancien_logiciel "
                   "(" + ", ".join(f"colonne_numero_{i}" for i in range(30)) + ")")
        cx.execute("CREATE TABLE grande (n INTEGER, libelle TEXT)")
        cx.executemany("INSERT INTO grande VALUES (?, ?)", ((i, f"Article {i}") for i in range(1500)))
    return chemin


if __name__ == "__main__":
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as dossier:
        depot = Depot(dossier)
        for nom, clients in [("Pire cas : base au nom interminable, copie de sauvegarde du 14 décembre (2)", CLIENTS),
                             ("Vide", []), ("Une ligne", CLIENTS[:1])]:
            depot.ajouter_base(creer(Path(dossier) / "provisoire.db", clients), nom)
        uvicorn.run(creer_app(dossier, SqlDirect), host="127.0.0.1", port=8011)
