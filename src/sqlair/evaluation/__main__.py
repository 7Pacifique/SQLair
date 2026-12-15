"""Commande : python -m sqlair.evaluation [--fournisseur groq|gemini] [--pause SECONDES]"""

from __future__ import annotations

import argparse
import sys
import tempfile
import time
import tomllib
from datetime import date
from pathlib import Path

from dotenv import find_dotenv, load_dotenv

from ..assistant import Reponse, repondre
from ..demo import creer_base
from ..execution import executer
from ..ia import IA, IAIndisponible
from .comparer import meme_reponse

JOUR = date(2026, 12, 15)
QUESTIONS = Path(__file__).with_name("questions.toml")


def lire_questions() -> list[dict]:
    return tomllib.loads(QUESTIONS.read_text(encoding="utf-8"))["question"]


def juger(q: dict, r: Reponse, base: Path) -> bool:
    if q.get("impossible"):
        return r.sql is None
    if r.resultat is None:
        return False
    return meme_reponse(executer(base, q["sql"]).lignes, r.resultat.lignes, q.get("ordre", False))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sqlair.evaluation", description=__doc__)
    parser.add_argument("--fournisseur", choices=["groq", "gemini"], default="groq",
                        help="un seul à la fois, pour savoir lequel on mesure (défaut : groq)")
    parser.add_argument("--pause", type=float, default=15,
                        help="secondes entre deux questions, pour respecter l'offre gratuite (défaut : 15)")
    args = parser.parse_args(argv)
    load_dotenv(find_dotenv(usecwd=True))
    try:
        ia = IA(seulement=args.fournisseur)
    except IAIndisponible:
        print(f"Clé {args.fournisseur.upper()}_API_KEY absente du fichier .env.", file=sys.stderr)
        return 1

    questions = lire_questions()
    sql_de = {q["texte"]: q.get("sql") for q in questions}
    justes = sans_reponse = corrigees = 0
    with tempfile.TemporaryDirectory() as dossier:
        base = creer_base(Path(dossier) / "demo.db", JOUR)
        for n, q in enumerate(questions, start=1):
            if n > 1:
                time.sleep(args.pause)
            avant = [Reponse(q["suite_de"], "", sql_de[q["suite_de"]])] if "suite_de" in q else []
            try:
                r = _patienter(lambda: repondre(base, q["texte"], avant, ia=ia, aujourdhui=JOUR))
            except IAIndisponible as e:
                sans_reponse += 1
                print(f"  ?   {n:>2}. {q['texte']}\n      {e}", flush=True)
                continue
            juste = juger(q, r, base)
            justes += juste
            corrigees += r.corrections > 0
            print(f"{'  ok' if juste else 'FAUX'}  {n:>2}. {q['texte']}", flush=True)
            if not juste:
                print(f"      {r.sql or r.explication}" + (f"\n      {r.erreur}" if r.erreur else ""), flush=True)

    evaluees = len(questions) - sans_reponse
    print(f"\n{args.fournisseur} : {justes} justes sur {evaluees} évaluées"
          f" ({corrigees} après correction automatique, {sans_reponse} sans réponse du service)")
    return 0 if justes == len(questions) else 1


def _patienter(appel, essais: int = 3, attente: float = 45):
    """Une limite de débit n'est pas une mauvaise réponse : on attend et on recommence."""
    for essai in range(essais):
        try:
            return appel()
        except IAIndisponible:
            if essai == essais - 1:
                raise
            time.sleep(attente)


if __name__ == "__main__":
    sys.exit(main())
