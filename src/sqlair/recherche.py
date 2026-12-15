"""LIKE sans tenir compte des accents ni des majuscules.

D'origine, SQLite ne connaît les majuscules que de A à Z : 'École' LIKE 'école'
est faux, et 'Espérance' LIKE '%esperance%' aussi. La question « Combien de
commandes pour l'école… ? » répondrait alors 0, sans erreur. SQLite permet de
remplacer LIKE en définissant une fonction nommée « like ».

Conséquence : la même requête lancée dans un autre outil peut trouver moins de lignes.
"""

from __future__ import annotations

import re
import sqlite3
import unicodedata
from functools import lru_cache

MOTIF_MAX = 200  # caractères


def installer(cx: sqlite3.Connection) -> None:
    # « x LIKE motif » appelle like(motif, x) ; avec ESCAPE, like(motif, x, echappement).
    cx.create_function("like", 2, comparer, deterministic=True)
    cx.create_function("like", 3, comparer, deterministic=True)


def comparer(motif, texte, echappement="\0"):
    if motif is None or texte is None or echappement is None:
        return None  # comme tout calcul SQL sur une valeur inconnue
    return _correspond(_decouper(str(motif), echappement), _simplifier(_en_texte(texte)))


def _en_texte(v) -> str:
    return v.decode("utf-8", "replace") if isinstance(v, bytes) else str(v)


def _simplifier(texte: str) -> str:
    """« École » -> « ecole » : on sépare les lettres de leurs accents, puis on retire ces derniers."""
    if texte.isascii():
        return texte.lower()
    return "".join(c for c in unicodedata.normalize("NFD", texte) if not unicodedata.combining(c)).lower()


@lru_cache(maxsize=256)
def _decouper(motif: str, echappement: str) -> tuple[re.Pattern, ...]:
    """Découpe le motif à chaque %. « _ » devient « . », n'importe quel caractère.

    Chaque morceau a une longueur fixe : contrairement à une expression unique
    avec des « .* », la recherche ne peut pas devenir explosive.
    """
    if len(motif) > MOTIF_MAX:
        raise ValueError("motif LIKE trop long")
    morceaux, i = [""], 0
    while i < len(motif):
        c = motif[i]
        if c == echappement and i + 1 < len(motif):
            i += 1
            morceaux[-1] += re.escape(_simplifier(motif[i]))
        elif c == "%":
            morceaux.append("")
        else:
            morceaux[-1] += "." if c == "_" else re.escape(_simplifier(c))
        i += 1
    if len(morceaux) == 1:
        return (re.compile(morceaux[0] + r"\Z", re.DOTALL),)
    return (*(re.compile(m, re.DOTALL) for m in morceaux[:-1]),
            re.compile(morceaux[-1] + r"\Z", re.DOTALL))


def _correspond(morceaux: tuple[re.Pattern, ...], texte: str) -> bool:
    trouve = morceaux[0].match(texte)  # avant le premier % : au début du texte
    for morceau in morceaux[1:]:
        if trouve is None:
            return False
        trouve = morceau.search(texte, trouve.end())
    return trouve is not None
