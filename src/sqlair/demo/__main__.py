"""Commande : python -m sqlair.demo [--sortie FICHIER] [--date-fin AAAA-MM-JJ]"""

from __future__ import annotations

import argparse
import sqlite3
import sys
from datetime import date
from pathlib import Path

from .generer import creer_base

SORTIE = Path("data/demo.db")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m sqlair.demo", description=__doc__)
    parser.add_argument("--sortie", type=Path, default=SORTIE, help=f"fichier à créer (défaut : {SORTIE})")
    parser.add_argument("--date-fin", type=date.fromisoformat, help="dernier jour des données (défaut : aujourd'hui)")
    parser.add_argument("--force", action="store_true", help="remplacer le fichier s'il existe")
    args = parser.parse_args(argv)

    # Ce chemin pourrait désigner une vraie base : on n'écrase rien sans accord.
    if args.sortie.exists() and not args.force:
        print(f"{args.sortie} existe déjà. Ajouter --force pour le remplacer.", file=sys.stderr)
        return 1

    creer_base(args.sortie, args.date_fin)
    cx = sqlite3.connect(args.sortie)
    print(f"Base créée : {args.sortie}")
    for table in ("clients", "categories", "produits", "commandes",
                  "lignes_commande", "paiements", "mouvements_stock"):
        print(f"  {table:<17}{cx.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]:>6} lignes")
    cx.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
