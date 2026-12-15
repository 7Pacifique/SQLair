"""Lit la structure d'une base : c'est tout ce que l'IA saura d'elle."""

from __future__ import annotations

import sqlite3
from contextlib import closing
from pathlib import Path

from .execution import BaseInaccessible, ouvrir

TAILLE_MAX = 30_000  # caractères ; au-delà, l'offre gratuite de Groq refuserait la demande


def lire_schema(chemin: str | Path) -> str:
    """Renvoie les CREATE TABLE et CREATE VIEW de la base, commentaires compris.

    Aucune ligne de données n'est lue : seulement sqlite_master, où SQLite
    conserve le texte des définitions.
    """
    with closing(ouvrir(chemin)) as cx:
        try:
            definitions = [sql for (sql,) in cx.execute(
                "SELECT sql FROM sqlite_master"
                " WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
                " ORDER BY type, rowid")]
        except sqlite3.Error as e:
            raise BaseInaccessible(f"Structure illisible : {e}") from e
    if not definitions:
        raise BaseInaccessible("Cette base ne contient aucune table.")
    schema = ";\n\n".join(definitions) + ";"
    if len(schema) > TAILLE_MAX:
        raise BaseInaccessible(
            f"Structure trop grande pour l'IA ({len(schema)} caractères, maximum {TAILLE_MAX}).")
    return schema


def lister_tables(chemin: str | Path) -> list[dict]:
    """Tables et vues avec leurs colonnes, pour les montrer à l'utilisateur."""
    with closing(ouvrir(chemin)) as cx:
        noms = cx.execute(
            "SELECT name, type FROM sqlite_master"
            " WHERE type IN ('table', 'view') AND name NOT LIKE 'sqlite\\_%' ESCAPE '\\'"
            " ORDER BY type, name").fetchall()
        tables = []
        for nom, type_ in noms:
            try:
                colonnes = cx.execute("SELECT name, type FROM pragma_table_info(?)", (nom,)).fetchall()
            except sqlite3.Error:
                colonnes = []  # vue cassée, qui cite par exemple une table supprimée
            tables.append({"nom": nom, "vue": type_ == "view",
                           "colonnes": [{"nom": n, "type": t} for n, t in colonnes]})
        return tables
