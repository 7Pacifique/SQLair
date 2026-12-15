"""Commande : python -m sqlair ["question"] [--base FICHIER]. Sans question : conversation."""

from __future__ import annotations

import argparse
import sys

from dotenv import find_dotenv, load_dotenv

from .assistant import Reponse, repondre
from .execution import ErreurExecution, afficher
from .ia import IA, IAIndisponible


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sqlair", description="De la demande claire à une requête SQL.")
    parser.add_argument("question", nargs="?", help="sans question : mode conversation")
    parser.add_argument("--base", default="data/demo.db", help="fichier SQLite (défaut : %(default)s)")
    args = parser.parse_args(argv)
    load_dotenv(find_dotenv(usecwd=True))

    try:
        ia = IA()
        if args.question:
            r = repondre(args.base, args.question, ia=ia)
            montrer(r)
            return 1 if r.erreur else 0
    except (ErreurExecution, IAIndisponible, ValueError) as e:
        print(e, file=sys.stderr)
        return 1

    echanges: list[Reponse] = []
    print("Posez votre question (Entrée vide pour quitter).")
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            return 0
        if not question:
            return 0
        try:
            r = repondre(args.base, question, echanges, ia=ia)
        except (ErreurExecution, IAIndisponible) as e:
            print(e, file=sys.stderr)
            continue
        echanges.append(r)
        montrer(r)


def montrer(r: Reponse) -> None:
    if r.resultat:
        afficher(r.resultat)
    if r.erreur:
        print(f"Erreur : {r.erreur}")
    print(f"\n{r.explication}")
    if r.sql:
        print(f"\n{r.sql}")
    corrige = f", {r.corrections} correction(s)" if r.corrections else ""
    print(f"\n[{r.fournisseur}{corrige}]")


if __name__ == "__main__":
    sys.exit(main())
