"""Question en français -> requête SQL -> résultat.

Règle de confidentialité : l'IA reçoit la question, le schéma et les requêtes
précédentes. Aucune donnée lue dans la base ne lui est envoyée, y compris à
travers un message d'erreur.
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .execution import ErreurExecution, RequeteInvalide, Resultat, executer
from .ia import IA
from .schema import lire_schema

CORRECTIONS_MAX = 2
ECHANGES_MAX = 5  # questions précédentes rappelées à l'IA

CONSIGNES = """\
Tu traduis les questions d'un gérant d'entreprise, posées en français, en une requête SQLite.

Règles :
- Écris un seul SELECT (WITH autorisé), en SQLite. N'utilise que les tables, vues et colonnes du schéma ci-dessous.
- Les commentaires et les contraintes CHECK du schéma précisent le sens des colonnes et les valeurs possibles : respecte-les.
- Utilise une vue du schéma quand elle fournit déjà le calcul voulu.
- Affiche les noms plutôt que les identifiants, et donne à chaque colonne calculée un alias français lisible, en minuscules et sans espace. Termine l'alias d'un montant par sa devise quand le schéma la précise : chiffre_affaires_fcfa.
- Ne renvoie que les colonnes utiles à la question, et trie de la façon la plus utile.
- Une période garde toujours son année, pour rester lisible et triable : un mois s'écrit 2026-03 (alias mois), un jour 2026-03-15, une année 2026 (alias annee). Jamais 03 seul. N'évoque pas ce format dans l'explication.
- Ne compare pas un nom écrit par l'utilisateur avec = : utilise LIKE '%...%', car l'orthographe exacte est inconnue. Ici, LIKE ignore les accents et les majuscules.
- Attention aux jointures qui multiplient les lignes avant une somme.
- Nous sommes le {date}. Calcule « ce mois-ci », « l'an dernier », etc. à partir de cette date, écrite en dur.
- « explication » : une ou deux phrases simples pour un non-informaticien, qui disent ce qui est compté et l'hypothèse retenue si la question est ambiguë. Ne cite aucun résultat : tu ne les vois pas.
- Si le schéma ne permet pas de répondre, si la demande veut modifier les données, ou si ce n'est pas une question sur ces données : possible = false, sql = "", et « explication » dit pourquoi.
- La question peut faire suite aux précédentes (« et pour 2025 ? ») : reprends alors leur contexte.

Réponds en JSON avec les champs possible, sql et explication.

Schéma de la base :
{schema}
"""


@dataclass(frozen=True)
class Reponse:
    question: str
    explication: str
    sql: str | None = None  # None : question sans réponse possible
    resultat: Resultat | None = None
    erreur: str | None = None  # la requête existe mais n'a pas pu aboutir
    fournisseur: str = ""
    corrections: int = 0


def repondre(chemin: str | Path, question: str, precedentes: Sequence[Reponse] = (),
             *, ia: IA | None = None, aujourdhui: date | None = None) -> Reponse:
    """Répond à `question`. Lève BaseInaccessible ou IAIndisponible si c'est impossible d'essayer."""
    question = question.strip()
    if not question:
        raise ValueError("La question est vide.")
    ia = ia or IA()
    messages = _messages(lire_schema(chemin), question, precedentes, aujourdhui or date.today())

    for essai in range(CORRECTIONS_MAX + 1):
        t = ia.traduire(messages)
        if not t.possible:
            return Reponse(question, t.explication, fournisseur=t.fournisseur, corrections=essai)
        try:
            resultat = executer(chemin, t.sql)
            return Reponse(question, t.explication, t.sql, resultat,
                           fournisseur=t.fournisseur, corrections=essai)
        except ErreurExecution as e:
            erreur = e
        # Seule une erreur de SQL se corrige. Une requête refusée ou trop longue s'arrête là.
        if not isinstance(erreur, RequeteInvalide):
            break
        detail = str(erreur) if erreur.detail_sans_donnees else "La requête échoue pendant la lecture des données."
        messages += [_message_ia(t.sql, t.explication),
                     {"role": "user", "content": f"{detail}\nCorrige la requête et réponds dans le même format."}]

    return Reponse(question, t.explication, t.sql, erreur=str(erreur),
                   fournisseur=t.fournisseur, corrections=essai)


def _messages(schema: str, question: str, precedentes: Sequence[Reponse], jour: date) -> list[dict]:
    messages = [{"role": "system", "content": CONSIGNES.format(date=jour.isoformat(), schema=schema)}]
    # On ne reprend que la question et le SQL, jamais `resultat`.
    for p in [p for p in precedentes if p.sql and not p.erreur][-ECHANGES_MAX:]:
        messages += [{"role": "user", "content": p.question}, _message_ia(p.sql, p.explication)]
    messages.append({"role": "user", "content": question})
    return messages


def _message_ia(sql: str, explication: str) -> dict:
    return {"role": "assistant",
            "content": json.dumps({"possible": True, "sql": sql, "explication": explication}, ensure_ascii=False)}
