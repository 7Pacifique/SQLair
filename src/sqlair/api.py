"""Serveur web de SQLair : l'interface et son API. Lancement : python -m sqlair.api

Interface : http://127.0.0.1:8000 ; documentation de l'API : http://127.0.0.1:8000/docs

Les routes sont des fonctions `def` et non `async def` : elles attendent l'IA ou
SQLite, et FastAPI exécute alors chacune dans son propre fil. Une question lente
ne bloque pas les autres. En `async def`, elle figerait tout le serveur.
"""

from __future__ import annotations

import argparse
import math
import mimetypes
import tempfile
import uuid
from collections.abc import Callable
from pathlib import Path
from typing import Annotated
from urllib.parse import urlsplit

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, StringConstraints
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .assistant import repondre
from .depot import DEMO, Depot
from .export import LIGNES_EXPORT, en_csv
from .execution import BaseInaccessible, ErreurExecution, Resultat, executer
from .ia import IA, IAIndisponible
from .schema import lire_schema, lister_tables

TAILLE_BASE_MAX = 200 * 1024 * 1024  # octets
HOTES = ["127.0.0.1", "localhost"]
PAGE = Path(__file__).with_name("web")

# Windows peut associer .js à « text/plain » dans son registre ; le navigateur
# refuserait alors d'exécuter le script.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("font/woff2", ".woff2")


class Base(BaseModel):
    id: str
    nom: str
    ajoutee_le: str


class Colonne(BaseModel):
    nom: str
    type: str


class Table(BaseModel):
    nom: str
    vue: bool
    colonnes: list[Colonne]


class Tableau(BaseModel):
    colonnes: list[str]
    lignes: list[list[int | float | str | None]]
    tronque: bool
    duree_ms: float


class Echange(BaseModel):
    id: int
    base_id: str
    conversation_id: str
    question: str
    explication: str
    sql: str | None
    erreur: str | None
    fournisseur: str
    corrections: int
    pose_le: str


class EchangeAvecResultat(Echange):
    resultat: Tableau | None


class Question(BaseModel):
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    base_id: str = DEMO
    conversation_id: uuid.UUID | None = None  # absent : nouvelle conversation


def creer_app(dossier: str | Path = "data", fabrique_ia: Callable[[], IA] = IA) -> FastAPI:
    """`fabrique_ia` permet aux tests de fournir une fausse IA."""
    app = FastAPI(title="SQLair", description="De la demande claire à une requête SQL.")
    depot = Depot(dossier)
    _proteger(app)
    _expliquer_erreurs(app)

    def base_connue(base_id: str) -> Path:
        if not depot.base_existe(base_id):
            raise HTTPException(404, "Base inconnue.")
        return depot.chemin(base_id)

    def echange_connu(echange_id: int) -> dict:
        echange = depot.lire_echange(echange_id)
        if echange is None:
            raise HTTPException(404, "Question introuvable dans l'historique.")
        return echange

    # --- Questions ---

    @app.post("/api/questions")
    def poser_une_question(q: Question) -> EchangeAvecResultat:
        chemin = base_connue(q.base_id)
        conversation_id = str(q.conversation_id or uuid.uuid4())
        precedentes = depot.conversation(q.base_id, conversation_id)
        r = repondre(chemin, q.question, precedentes, ia=fabrique_ia())
        return _avec_resultat(depot.ajouter_echange(q.base_id, conversation_id, r), r.resultat)

    # --- Historique ---

    @app.get("/api/bases/{base_id}/historique")
    def lire_l_historique(base_id: str) -> list[Echange]:
        base_connue(base_id)
        return depot.historique(base_id)

    @app.delete("/api/bases/{base_id}/historique", status_code=204)
    def vider_l_historique(base_id: str) -> None:
        base_connue(base_id)
        depot.vider_historique(base_id)

    @app.post("/api/historique/{echange_id}/relancer")
    def relancer(echange_id: int) -> EchangeAvecResultat:
        """Exécute à nouveau le SQL enregistré, sans appeler l'IA."""
        echange = echange_connu(echange_id)
        if echange["sql"] is None:
            return _avec_resultat(echange, None)
        try:
            return _avec_resultat({**echange, "erreur": None},
                                  executer(depot.chemin(echange["base_id"]), echange["sql"]))
        except BaseInaccessible:
            raise
        except ErreurExecution as e:
            return _avec_resultat({**echange, "erreur": str(e)}, None)

    @app.get("/api/historique/{echange_id}/csv")
    def exporter(echange_id: int) -> Response:
        echange = echange_connu(echange_id)
        if echange["sql"] is None:
            raise HTTPException(409, "Cette question n'a pas de résultat à exporter.")
        try:
            r = executer(depot.chemin(echange["base_id"]), echange["sql"], lignes_max=LIGNES_EXPORT)
        except ErreurExecution as e:
            raise HTTPException(422, str(e)) from e
        return Response(en_csv(r), media_type="text/csv; charset=utf-8",
                        headers={"Content-Disposition": f'attachment; filename="sqlair-{echange_id}.csv"'})

    @app.delete("/api/historique/{echange_id}", status_code=204)
    def supprimer_une_question(echange_id: int) -> None:
        if not depot.supprimer_echange(echange_id):
            raise HTTPException(404, "Question introuvable dans l'historique.")

    # --- Bases ---

    @app.get("/api/bases")
    def lister_les_bases() -> list[Base]:
        return depot.lister_bases()

    @app.get("/api/bases/{base_id}/tables")
    def lire_les_tables(base_id: str) -> list[Table]:
        return lister_tables(base_connue(base_id))

    @app.post("/api/bases", status_code=201)
    async def ajouter_une_base(requete: Request, nom: Annotated[str, Query(min_length=1, max_length=100)]) -> Base:
        """Le corps de la requête est le fichier SQLite lui-même."""
        # Reçu par morceaux et écrit au fur et à mesure : 200 Mo ne passent pas en mémoire.
        with tempfile.NamedTemporaryFile(dir=depot.bases, suffix=".tmp", delete=False) as f:
            recu = Path(f.name)
            try:
                taille = 0
                async for morceau in requete.stream():
                    taille += len(morceau)
                    if taille > TAILLE_BASE_MAX:
                        raise HTTPException(413, f"Fichier trop gros (maximum {TAILLE_BASE_MAX // 1024**2} Mo).")
                    f.write(morceau)
            except BaseException:  # y compris un envoi interrompu
                f.close()
                recu.unlink()
                raise
        try:
            await run_in_threadpool(_verifier_base, recu)
            return Base(**await run_in_threadpool(depot.ajouter_base, recu, nom))
        finally:
            recu.unlink(missing_ok=True)

    @app.delete("/api/bases/{base_id}", status_code=204)
    def supprimer_une_base(base_id: str) -> None:
        base_connue(base_id)
        if base_id == DEMO:
            raise HTTPException(409, "La base de démonstration ne peut pas être supprimée.")
        try:
            depot.supprimer_base(base_id)
        except PermissionError:
            raise HTTPException(409, "Cette base est en cours d'utilisation. Réessayez dans un instant.") from None

    # En dernier : tout ce qui n'est pas une route de l'API est un fichier de la page.
    app.mount("/", StaticFiles(directory=PAGE, html=True))
    return app


def _verifier_base(chemin: Path) -> None:
    try:
        lire_schema(chemin)
    except BaseInaccessible as e:
        # Le message cite le nom du fichier temporaire, qui ne dirait rien à l'utilisateur.
        message = str(e) if chemin.name not in str(e) else "Ce fichier n'est pas une base SQLite lisible."
        raise HTTPException(422, message) from e


def _avec_resultat(echange: dict, r: Resultat | None) -> EchangeAvecResultat:
    tableau = r and Tableau(colonnes=r.colonnes, lignes=[[_pour_json(v) for v in ligne] for ligne in r.lignes],
                            tronque=r.tronque, duree_ms=round(r.duree * 1000, 1))
    return EchangeAvecResultat(**echange, resultat=tableau)


def _pour_json(v):
    """Certaines valeurs de SQLite n'ont pas d'équivalent en JSON ou en JavaScript."""
    if isinstance(v, bytes):
        return f"[données binaires, {len(v)} octets]"
    if isinstance(v, float) and not math.isfinite(v):
        return str(v)
    if isinstance(v, int) and abs(v) > 2**53:
        return str(v)  # JavaScript arrondirait les derniers chiffres
    return v


def _proteger(app: FastAPI) -> None:
    """Le serveur n'écoute que sur ce PC, mais le navigateur, lui, visite aussi d'autres sites.

    Une page malveillante pourrait envoyer des requêtes à http://127.0.0.1:8000.
    """
    @app.middleware("http")
    async def refuser_les_autres_sites(requete: Request, suite):
        # Le navigateur indique dans Origin le site d'où part la requête.
        origine = requete.headers.get("origin")
        if origine is not None and urlsplit(origine).netloc != requete.headers.get("host"):
            return JSONResponse({"detail": "Requête refusée : elle vient d'un autre site."}, 403)
        return await suite(requete)

    # Et refuse un nom de domaine étranger qui pointerait vers 127.0.0.1.
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=HOTES)


def _expliquer_erreurs(app: FastAPI) -> None:
    """Toutes les erreurs ont la même forme : {"detail": "phrase en français"}."""
    @app.exception_handler(IAIndisponible)
    def ia_indisponible(_, e):
        return JSONResponse({"detail": str(e)}, 503)

    @app.exception_handler(BaseInaccessible)
    def base_inaccessible(_, e):
        return JSONResponse({"detail": str(e)}, 422)

    @app.exception_handler(RequestValidationError)
    def demande_invalide(_, e):
        champs = ", ".join(sorted({str(x["loc"][-1]) for x in e.errors()}))
        return JSONResponse({"detail": f"Demande invalide, vérifier : {champs}."}, 422)


def main() -> None:
    import uvicorn
    from dotenv import find_dotenv, load_dotenv

    parser = argparse.ArgumentParser(prog="python -m sqlair.api", description="Lance le serveur de SQLair sur ce PC.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--donnees", default="data", help="dossier des bases et de l'historique (défaut : %(default)s)")
    args = parser.parse_args()
    load_dotenv(find_dotenv(usecwd=True))
    # 127.0.0.1 : inaccessible depuis les autres appareils du réseau.
    uvicorn.run(creer_app(args.donnees), host="127.0.0.1", port=args.port)


if __name__ == "__main__":
    main()
