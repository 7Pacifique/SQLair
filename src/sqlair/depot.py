"""Ce que SQLair enregistre pour lui-même : les bases ajoutées et l'historique.

Tout est dans un fichier SQLite à part (data/sqlair.db). Les bases interrogées,
elles, ne sont jamais modifiées.

L'historique garde la question et le SQL, pas les résultats : ils seraient vite
périmés, et dupliqueraient des données de l'entreprise. On relance la requête.
"""

from __future__ import annotations

import sqlite3
import uuid
from contextlib import closing
from datetime import datetime
from pathlib import Path

from .assistant import Reponse
from .demo import creer_base

DEMO = "demo"

TABLES = """
CREATE TABLE IF NOT EXISTS bases (
    id        TEXT PRIMARY KEY,
    nom       TEXT NOT NULL,
    ajoutee_le TEXT NOT NULL
) STRICT;

CREATE TABLE IF NOT EXISTS echanges (
    id              INTEGER PRIMARY KEY,
    base_id         TEXT NOT NULL REFERENCES bases (id) ON DELETE CASCADE,
    conversation_id TEXT NOT NULL,
    question        TEXT NOT NULL,
    explication     TEXT NOT NULL,
    sql             TEXT,  -- NULL : l'assistant a estimé ne pas pouvoir répondre
    erreur          TEXT,
    fournisseur     TEXT NOT NULL,
    corrections     INTEGER NOT NULL,
    pose_le         TEXT NOT NULL
) STRICT;

CREATE INDEX IF NOT EXISTS idx_echanges_conversation ON echanges (conversation_id);
"""


class Depot:
    def __init__(self, dossier: str | Path):
        self.dossier = Path(dossier)
        self.bases = self.dossier / "bases"
        self.bases.mkdir(parents=True, exist_ok=True)
        if not self.chemin(DEMO).exists():
            creer_base(self.chemin(DEMO))
        with closing(self._connexion()) as cx, cx:
            cx.executescript(TABLES)
            cx.execute("INSERT OR IGNORE INTO bases VALUES (?, 'Base de démonstration', ?)", (DEMO, _maintenant()))

    def _connexion(self) -> sqlite3.Connection:
        # Une connexion par opération : les requêtes web arrivent dans plusieurs fils
        # d'exécution, et une connexion SQLite ne se partage pas entre eux.
        cx = sqlite3.connect(self.dossier / "sqlair.db")
        cx.row_factory = sqlite3.Row
        cx.execute("PRAGMA foreign_keys = ON")
        return cx

    # --- Bases ---

    def chemin(self, base_id: str) -> Path:
        """Le nom du fichier vient de l'identifiant que NOUS avons créé, jamais du nom envoyé."""
        return self.dossier / "demo.db" if base_id == DEMO else self.bases / f"{base_id}.db"

    def lister_bases(self) -> list[dict]:
        with closing(self._connexion()) as cx:
            return [dict(b) for b in cx.execute("SELECT * FROM bases ORDER BY id <> ?, ajoutee_le", (DEMO,))]

    def base_existe(self, base_id: str) -> bool:
        with closing(self._connexion()) as cx:
            return cx.execute("SELECT 1 FROM bases WHERE id = ?", (base_id,)).fetchone() is not None

    def ajouter_base(self, fichier: Path, nom: str) -> dict:
        """Range `fichier`, déjà vérifié, parmi les bases."""
        base = {"id": uuid.uuid4().hex, "nom": nom, "ajoutee_le": _maintenant()}
        destination = self.chemin(base["id"])
        fichier.replace(destination)
        try:
            with closing(self._connexion()) as cx, cx:
                cx.execute("INSERT INTO bases VALUES (:id, :nom, :ajoutee_le)", base)
        except sqlite3.Error:
            destination.unlink()
            raise
        return base

    def supprimer_base(self, base_id: str) -> None:
        """Supprime la copie gérée par SQLair et son historique, pas le fichier d'origine."""
        # Le fichier d'abord : si une requête l'utilise encore, Windows refuse
        # (PermissionError) et rien n'est supprimé à moitié.
        self.chemin(base_id).unlink(missing_ok=True)
        with closing(self._connexion()) as cx, cx:
            cx.execute("DELETE FROM bases WHERE id = ?", (base_id,))

    # --- Historique ---

    def ajouter_echange(self, base_id: str, conversation_id: str, r: Reponse) -> dict:
        with closing(self._connexion()) as cx, cx:
            return dict(cx.execute(
                "INSERT INTO echanges (base_id, conversation_id, question, explication, sql, erreur,"
                " fournisseur, corrections, pose_le) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?) RETURNING *",
                (base_id, conversation_id, r.question, r.explication, r.sql, r.erreur,
                 r.fournisseur, r.corrections, _maintenant())).fetchone())

    def lire_echange(self, echange_id: int) -> dict | None:
        with closing(self._connexion()) as cx:
            ligne = cx.execute("SELECT * FROM echanges WHERE id = ?", (echange_id,)).fetchone()
            return dict(ligne) if ligne else None

    def historique(self, base_id: str, limite: int = 100) -> list[dict]:
        with closing(self._connexion()) as cx:
            return [dict(e) for e in cx.execute(
                "SELECT * FROM echanges WHERE base_id = ? ORDER BY id DESC LIMIT ?", (base_id, limite))]

    def conversation(self, base_id: str, conversation_id: str) -> list[Reponse]:
        """Échanges précédents, du plus ancien au plus récent, sans leurs résultats."""
        with closing(self._connexion()) as cx:
            return [Reponse(e["question"], e["explication"], e["sql"], erreur=e["erreur"]) for e in cx.execute(
                "SELECT * FROM echanges WHERE base_id = ? AND conversation_id = ? ORDER BY id",
                (base_id, conversation_id))]

    def supprimer_echange(self, echange_id: int) -> bool:
        with closing(self._connexion()) as cx, cx:
            return cx.execute("DELETE FROM echanges WHERE id = ?", (echange_id,)).rowcount > 0

    def vider_historique(self, base_id: str) -> None:
        with closing(self._connexion()) as cx, cx:
            cx.execute("DELETE FROM echanges WHERE base_id = ?", (base_id,))


def _maintenant() -> str:
    return datetime.now().astimezone().isoformat(timespec="seconds")
