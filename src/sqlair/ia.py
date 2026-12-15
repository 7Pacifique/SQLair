"""Interroge Groq et, s'il échoue, Gemini.

Les deux services acceptent le format d'OpenAI : une seule bibliothèque suffit,
seule l'adresse change.
"""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass

import openai

journal = logging.getLogger(__name__)

# (nom, adresse, modèle par défaut), dans l'ordre d'essai
FOURNISSEURS = [
    ("groq", "https://api.groq.com/openai/v1", "openai/gpt-oss-120b"),
    ("gemini", "https://generativelanguage.googleapis.com/v1beta/openai/", "gemini-3.5-flash-lite"),
]

# Forme imposée à la réponse : on reçoit des champs, pas un texte à découper.
FORMAT = {
    "type": "json_schema",
    "json_schema": {
        "name": "traduction_sql",
        "strict": True,
        "schema": {
            "type": "object",
            "properties": {
                "possible": {"type": "boolean"},
                "sql": {"type": "string"},
                "explication": {"type": "string"},
            },
            "required": ["possible", "sql", "explication"],
            "additionalProperties": False,
        },
    },
}


class IAIndisponible(Exception):
    """Aucun fournisseur n'a répondu. Le message peut être montré à l'utilisateur."""


@dataclass(frozen=True)
class Traduction:
    possible: bool
    sql: str
    explication: str
    fournisseur: str


class IA:
    def __init__(self, seulement: str | None = None):
        """`seulement` : n'utiliser qu'un fournisseur, par exemple pour l'évaluer."""
        self.clients = []
        for nom, adresse, modele in FOURNISSEURS:
            cle = os.getenv(f"{nom.upper()}_API_KEY", "").strip()
            if cle and seulement in (None, nom):
                # max_retries=0 : plutôt que d'insister, on passe au suivant.
                client = openai.OpenAI(api_key=cle, base_url=adresse, timeout=30, max_retries=0)
                self.clients.append((nom, client, os.getenv(f"{nom.upper()}_MODEL") or modele))
        if not self.clients:
            raise IAIndisponible("Aucune clé API trouvée. Renseigner GROQ_API_KEY dans le fichier .env.")

    def traduire(self, messages: list[dict]) -> Traduction:
        echecs = []
        for nom, client, modele in self.clients:
            try:
                reponse = client.chat.completions.create(
                    model=modele, messages=messages, response_format=FORMAT, temperature=0)
                return _valider(reponse.choices[0].message.content, nom)
            except (openai.APIError, ValueError, IndexError) as e:
                echecs.append(f"{nom} : {_raison(e)}")
                journal.warning("%s n'a pas répondu (%s)", nom, _raison(e))
        raise IAIndisponible("L'IA est indisponible. " + " ; ".join(echecs))


def _valider(contenu: str | None, fournisseur: str) -> Traduction:
    """Le format est demandé au fournisseur, mais on vérifie : il peut ne pas le respecter."""
    donnees = json.loads(contenu or "")
    if not isinstance(donnees, dict):
        raise ValueError("objet JSON attendu")
    possible, sql, explication = (donnees.get(c) for c in ("possible", "sql", "explication"))
    if not (isinstance(possible, bool) and isinstance(sql, str) and isinstance(explication, str)):
        raise ValueError("champ absent ou de mauvais type")
    if possible and not sql.strip():
        raise ValueError("requête vide")
    return Traduction(possible, sql.strip(), explication.strip(), fournisseur)


def _raison(e: Exception) -> str:
    # On n'affiche pas le message d'origine : il peut contenir un morceau de la clé.
    if isinstance(e, openai.RateLimitError):
        return "limite d'utilisation atteinte"
    if isinstance(e, (openai.AuthenticationError, openai.PermissionDeniedError)):
        return "clé API refusée"
    if isinstance(e, openai.NotFoundError):
        return "modèle introuvable"
    if isinstance(e, openai.APITimeoutError):
        return "pas de réponse à temps"
    if isinstance(e, openai.APIConnectionError):
        return "connexion impossible"
    if isinstance(e, openai.APIStatusError):
        return f"erreur HTTP {e.status_code}"
    return "réponse inexploitable"
