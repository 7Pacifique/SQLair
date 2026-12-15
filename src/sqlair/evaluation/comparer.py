"""Compare deux résultats, pas deux textes SQL : il y a mille façons justes d'écrire une requête."""

from __future__ import annotations

from collections import Counter
from itertools import islice, permutations


def meme_reponse(attendu: list[tuple], obtenu: list[tuple], ordre: bool = False) -> bool:
    """Vrai si les colonnes attendues figurent dans `obtenu`, ligne par ligne.

    Les colonnes peuvent être dans un autre ordre, et des colonnes en plus sont
    acceptées : donner le montant à côté du nom reste une bonne réponse.
    """
    if len(attendu) != len(obtenu):
        return False
    if not attendu:
        return True
    attendu = [tuple(map(_normaliser, ligne)) for ligne in attendu]
    obtenu = [tuple(map(_normaliser, ligne)) for ligne in obtenu]
    resume = list if ordre else Counter

    # On ne garde que les colonnes dont le contenu existe dans l'attendu.
    utiles = [Counter(c) for c in zip(*attendu)]
    candidates = [i for i, c in enumerate(zip(*obtenu)) if Counter(c) in utiles]
    cible = resume(attendu)
    choix = permutations(candidates, len(attendu[0]))
    return any(resume([tuple(ligne[i] for i in c) for ligne in obtenu]) == cible
               for c in islice(choix, 10_000))


def _normaliser(v):
    # 3 et 3.0 sont égaux ; un arrondi à l'unité sur une moyenne en FCFA est accepté.
    return round(v) if isinstance(v, float) else v
