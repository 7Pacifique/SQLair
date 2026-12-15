"""Export CSV prêt à ouvrir dans un Excel français."""

from __future__ import annotations

import csv
import io

from .execution import Resultat

LIGNES_EXPORT = 50_000


def en_csv(r: Resultat) -> bytes:
    """Point-virgule entre les colonnes, virgule décimale, et BOM pour les accents.

    Sans ces trois détails, Excel en français met tout dans une colonne, lit
    « 12.5 » comme du texte et affiche « Ã©cole ».
    """
    sortie = io.StringIO()
    ecrire = csv.writer(sortie, delimiter=";", lineterminator="\r\n")
    ecrire.writerow([_cellule(c) for c in r.colonnes])
    ecrire.writerows([_cellule(v) for v in ligne] for ligne in r.lignes)
    if r.tronque:
        ecrire.writerow([f"Export limité aux {len(r.lignes)} premières lignes"])
    return sortie.getvalue().encode("utf-8-sig", "replace")


def _cellule(v):
    if isinstance(v, bytes):
        return f"[données binaires, {len(v)} octets]"
    if isinstance(v, float):
        return repr(v).replace(".", ",")
    # Excel exécute un texte qui commence par ces signes comme une formule. Un nom
    # de client « =HYPERLINK(…) » serait un piège : l'apostrophe en fait du texte.
    if isinstance(v, str) and v.startswith(("=", "+", "-", "@", "\t", "\r")):
        return "'" + v
    return v
