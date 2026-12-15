"""Exécute une requête SQL en lecture seule, sans lui faire confiance.

Le SQL viendra d'une IA : il peut être faux, trop lourd, ou détourné par une
question malveillante. Demander à l'IA de n'écrire que des SELECT n'est pas une
protection. Celles-ci sont appliquées par SQLite lui-même, en couches : si l'une
cède, les autres tiennent.

  1. Fichier ouvert en lecture seule (mode=ro), et PRAGMA query_only.
  2. Autorisation : SQLite demande notre accord pour chaque action de la
     requête ; seules la lecture et le calcul sont acceptés.
  3. Limites : durée, nombre de lignes, taille des valeurs.

La couche 2 travaille sur la requête telle que SQLite l'a comprise, pas sur son
texte. Chercher le mot « DELETE » dans le texte serait à la fois contournable et
trop strict : WHERE nom = 'DELETE' est inoffensif.
"""

from __future__ import annotations

import sqlite3
import sys
import time
from contextlib import closing
from dataclasses import dataclass
from pathlib import Path

from . import recherche

DUREE_MAX = 5.0  # secondes
LIGNES_MAX = 1_000
VALEUR_MAX = 100_000  # octets, pour un seul texte ou blob
PAS_CONTROLE = 100  # instructions internes de SQLite entre deux contrôles de la durée
RESULTAT_MAX = 5_000_000  # octets environ, pour l'ensemble du résultat


class ErreurExecution(Exception):
    """Erreur dont le message peut être montré à l'utilisateur."""


class BaseInaccessible(ErreurExecution):
    """Fichier absent, illisible, ou qui n'est pas une base SQLite."""


class RequeteRefusee(ErreurExecution):
    """La requête tente autre chose que lire : on ne l'exécute pas."""


class RequeteInvalide(ErreurExecution):
    """SQL incorrect. L'IA pourra essayer de le corriger.

    `detail_sans_donnees` vaut True si l'erreur vient de l'analyse de la requête,
    avant toute lecture : son message ne peut alors citer que le SQL et le schéma.
    Une erreur survenue pendant la lecture peut citer une valeur de la base (ex.
    « bad JSON path: 'Afi Dossou' ») et ne doit donc pas être envoyée à l'IA.
    """

    def __init__(self, message: str, detail_sans_donnees: bool = False):
        super().__init__(message)
        self.detail_sans_donnees = detail_sans_donnees


class DelaiDepasse(ErreurExecution):
    """La requête a été interrompue car trop longue."""


@dataclass(frozen=True)
class Resultat:
    colonnes: list[str]
    lignes: list[tuple]
    tronque: bool  # True : il y avait davantage de lignes
    duree: float  # secondes


def executer(chemin: str | Path, sql: str, *, duree_max: float = DUREE_MAX,
             lignes_max: int = LIGNES_MAX) -> Resultat:
    """Exécute un unique SELECT sur la base `chemin`, ou lève une ErreurExecution."""
    with closing(ouvrir(chemin)) as cx:
        _limiter_tailles(cx)
        recherche.installer(cx)
        refus = _autoriser_lecture_seule(cx)

        debut = time.monotonic()
        # SQLite appelle cette fonction à intervalles réguliers ; si elle renvoie
        # True, il interrompt la requête. Il ne la consulte qu'entre deux tours de
        # boucle (en pratique, deux lignes) : d'où un pas court ET des valeurs
        # petites (VALEUR_MAX), pour qu'un tour ne dure pas trop longtemps.
        # Limite connue : une requête conçue exprès, avec des centaines d'appels à
        # instr() sur une seule ligne, peut encore dépasser la durée. Pour une mise
        # en ligne, il faudra exécuter dans un processus séparé que l'on peut tuer.
        cx.set_progress_handler(lambda: time.monotonic() - debut > duree_max, PAS_CONTROLE)

        try:
            # execute() refuse de lui-même un texte contenant plusieurs instructions.
            curseur = cx.execute(sql)
            if curseur.description is None:
                raise RequeteInvalide("La requête est vide.")
            colonnes = [c[0] for c in curseur.description]
            lignes, tronque = _lire(curseur, lignes_max)
        except (sqlite3.Error, sqlite3.Warning, ValueError) as e:
            raise _traduire(e, refus, duree_max, cx, sql) from e
        return Resultat(colonnes, lignes, tronque, time.monotonic() - debut)


def ouvrir(chemin: str | Path) -> sqlite3.Connection:
    """Couche 1 : une connexion incapable d'écrire dans le fichier."""
    chemin = Path(chemin).resolve()
    if not chemin.is_file():
        raise BaseInaccessible(f"Base introuvable : {chemin.name}")
    cx = None
    try:
        # as_uri() échappe les caractères spéciaux : un fichier nommé
        # « x?mode=rw » ne peut pas changer le mode d'ouverture.
        cx = sqlite3.connect(chemin.as_uri() + "?mode=ro", uri=True)
        # mode=ro ne protège que ce fichier-ci ; query_only couvre aussi toute
        # autre base qui serait rattachée à la connexion.
        cx.execute("PRAGMA query_only = ON")
        # La base de l'utilisateur peut contenir des vues écrites par un tiers.
        cx.execute("PRAGMA trusted_schema = OFF")
        cx.execute("SELECT COUNT(*) FROM sqlite_master").fetchone()  # est-ce bien du SQLite ?
    except sqlite3.Error as e:
        if cx is not None:
            cx.close()
        raise BaseInaccessible(f"Impossible de lire « {chemin.name} » : {e}") from e
    return cx


def _autoriser_lecture_seule(cx: sqlite3.Connection) -> list[str]:
    """Couche 2 : liste blanche d'actions. Renvoie la liste, vide au départ, des refus."""
    refus: list[str] = []
    permises = {sqlite3.SQLITE_SELECT, sqlite3.SQLITE_READ, sqlite3.SQLITE_RECURSIVE}

    def verifier(action, arg1, arg2, base, source):
        # Tout ce qui n'est pas explicitement permis est refusé : écriture, ATTACH,
        # PRAGMA, transactions, et les actions que SQLite ajouterait un jour.
        if action in permises:
            return sqlite3.SQLITE_OK
        if action == sqlite3.SQLITE_FUNCTION and arg2.lower() != "load_extension":
            return sqlite3.SQLITE_OK
        refus.append(arg2 if action == sqlite3.SQLITE_FUNCTION else NOMS.get(action, "action interdite"))
        return sqlite3.SQLITE_DENY

    cx.set_authorizer(verifier)
    return refus


NOMS = {
    sqlite3.SQLITE_INSERT: "INSERT", sqlite3.SQLITE_UPDATE: "UPDATE",
    sqlite3.SQLITE_DELETE: "DELETE", sqlite3.SQLITE_ATTACH: "ATTACH",
    sqlite3.SQLITE_DETACH: "DETACH", sqlite3.SQLITE_PRAGMA: "PRAGMA",
    sqlite3.SQLITE_TRANSACTION: "transaction", sqlite3.SQLITE_SAVEPOINT: "SAVEPOINT",
}


def _limiter_tailles(cx: sqlite3.Connection) -> None:
    """Couche 3 : empêche une requête courte de produire des valeurs gigantesques."""
    cx.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, VALEUR_MAX)
    cx.setlimit(sqlite3.SQLITE_LIMIT_SQL_LENGTH, 10_000)
    cx.setlimit(sqlite3.SQLITE_LIMIT_COLUMN, 200)
    # GLOB '*a*a*a…' peut être très lent, sans que le chronomètre soit consulté.
    cx.setlimit(sqlite3.SQLITE_LIMIT_LIKE_PATTERN_LENGTH, 200)


def _lire(curseur: sqlite3.Cursor, lignes_max: int) -> tuple[list[tuple], bool]:
    lignes, taille = [], 0
    for ligne in curseur:
        if len(lignes) == lignes_max or taille > RESULTAT_MAX:
            return lignes, True
        lignes.append(ligne)
        taille += sum(len(v) if isinstance(v, (str, bytes)) else 8 for v in ligne)
    return lignes, False


def _traduire(e: Exception, refus: list[str], duree_max: float,
              cx: sqlite3.Connection, sql: str) -> ErreurExecution:
    if refus:
        return RequeteRefusee(f"Seule la lecture est autorisée (refusé : {refus[0]}).")
    if getattr(e, "sqlite_errorcode", None) == sqlite3.SQLITE_INTERRUPT:
        return DelaiDepasse(f"Requête interrompue : plus de {duree_max:g} s.")
    if getattr(e, "sqlite_errorcode", None) == sqlite3.SQLITE_TOOBIG:
        return RequeteInvalide(f"Une valeur dépasse la taille maximale ({VALEUR_MAX // 1000} Ko).")
    if "one statement at a time" in str(e):
        return RequeteRefusee("Une seule requête à la fois est autorisée.")
    return RequeteInvalide(f"Requête SQL incorrecte : {e}", not _se_compile(cx, sql))


def _se_compile(cx: sqlite3.Connection, sql: str) -> bool:
    try:
        cx.execute("EXPLAIN " + sql).close()  # analyse la requête sans lire les données
    except (sqlite3.Error, sqlite3.Warning, ValueError):
        return False
    return True


def main(argv: list[str] | None = None) -> int:
    """Pour essayer : python -m sqlair.execution BASE "SELECT …" """
    argv = sys.argv[1:] if argv is None else argv
    if len(argv) != 2:
        print('Usage : python -m sqlair.execution BASE "SELECT …"', file=sys.stderr)
        return 2
    try:
        r = executer(*argv)
    except ErreurExecution as e:
        print(f"{type(e).__name__} : {e}", file=sys.stderr)
        return 1
    afficher(r)
    return 0


def afficher(r: Resultat) -> None:
    print(" | ".join(r.colonnes))
    for ligne in r.lignes:
        print(" | ".join("" if v is None else str(v) for v in ligne))
    print(f"({len(r.lignes)} ligne(s){', résultat tronqué' if r.tronque else ''}, {r.duree * 1000:.0f} ms)")


if __name__ == "__main__":
    sys.exit(main())
