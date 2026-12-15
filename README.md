<img src="src/sqlair/web/logo.svg" alt="" width="72">

# SQLair

[![tests](https://github.com/7Pacifique/SQLair/actions/workflows/tests.yml/badge.svg)](https://github.com/7Pacifique/SQLair/actions/workflows/tests.yml)

**De la demande claire à une requête SQL.**

Posez une question en français sur une base de données : SQLair affiche le résultat, explique ce qui est calculé et montre la requête SQL.

Pensé pour un gérant qui ne connaît pas SQL. La requête s'exécute en lecture seule sur votre ordinateur, et **l'IA ne voit jamais le contenu de la base ni les résultats**.

![On demande le chiffre d'affaires mois par mois, une courbe apparaît ; on demande ensuite les 5 meilleurs clients, SQLair répond par un classement et la requête SQL](docs/interface.gif)

## Installation

Il faut Python 3.11 ou plus, et une clé [Groq](https://console.groq.com/keys) (gratuite) ou [Gemini](https://aistudio.google.com/apikey).

### Windows (PowerShell)

```powershell
git clone https://github.com/7Pacifique/SQLair.git
cd SQLair
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -e ".[dev]"
Copy-Item .env.example .env    # puis y renseigner au moins une clé
python -m sqlair.api
```

### Linux et macOS

```bash
git clone https://github.com/7Pacifique/SQLair.git
cd SQLair
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"
cp .env.example .env           # puis y renseigner au moins une clé
python -m sqlair.api
```

Puis ouvrir http://127.0.0.1:8000. La base d'exemple est créée au premier lancement.

## Ce que fait SQLair

- **Le résultat d'abord** : un chiffre, une courbe, des barres ou un tableau selon ce que la requête renvoie.
- **De quoi vérifier** : ce qui est calculé, en français, puis la requête SQL.
- **Questions de suivi** : « et l'an dernier ? » s'appuie sur la question précédente.
- **Historique** : rouvrir une conversation relance les requêtes sur les données du jour, sans appeler l'IA.
- **Export pour Excel** : un CSV à séparateur `;` et virgule décimale, limité à 50 000 lignes.
- **Votre propre base** : ajoutez un fichier SQLite ; SQLair travaille sur une copie.

Le graphique est choisi par des règles simples, dans [graphique.js](src/sqlair/web/graphique.js), et non par l'IA, qui ne voit pas les résultats. SQLair revient au tableau quand un graphique tromperait : résultat incomplet, noms en double, plus de 15 barres.

### Dans le terminal

```powershell
python -m sqlair.demo
python -m sqlair "Quel est notre meilleur client cette année ?"
```

Sans question, `python -m sqlair` ouvre une conversation. `--base chemin.db` interroge une autre base SQLite.

## API

Avec le serveur lancé, http://127.0.0.1:8000/docs permet d'essayer chaque route depuis le navigateur.

| Route | Rôle |
|---|---|
| `POST /api/questions` | Poser une question ; renvoyer le `conversation_id` reçu pour enchaîner |
| `GET` ou `DELETE /api/bases/{id}/historique` | Lire ou vider l'historique |
| `POST /api/historique/{id}/relancer` | Exécuter à nouveau le SQL, sans appeler l'IA |
| `GET /api/historique/{id}/csv` | Télécharger le résultat pour Excel |
| `DELETE /api/historique/{id}` | Supprimer une question |
| `GET` ou `POST /api/bases` | Lister les bases, ou ajouter un fichier SQLite (200 Mo maximum) |
| `GET /api/bases/{id}/tables` | Voir les tables et leurs colonnes |
| `DELETE /api/bases/{id}` | Supprimer la copie d'une base et son historique |

Le serveur n'est accessible que depuis le PC et refuse les requêtes envoyées par d'autres sites. L'historique (`data/sqlair.db`) garde les questions et le SQL, pas les résultats.

## Ce que voit l'IA

La question, la structure des tables et, pour les questions de suivi, les questions et requêtes précédentes. **Jamais le contenu de la base ni les résultats.** Un message d'erreur pouvant citer une donnée, il n'est transmis que s'il vient de l'analyse de la requête, avant toute lecture. Des tests vérifient cette règle.

Si Groq échoue, la même demande part chez Gemini. Avec l'offre gratuite de Gemini, Google peut utiliser ce qui lui est envoyé pour améliorer ses produits.

## Base de démonstration

Une entreprise commerciale fictive du Bénin : clients, produits, commandes, paiements et stocks sur 24 mois, en FCFA. Tous les noms et numéros sont inventés.

La base est créée dans `data/demo.db`. Ses données s'arrêtent à la date du jour, pour que « ce mois-ci » ait un sens ; `--date-fin 2026-12-15` donne toujours exactement la même base.

Le schéma commenté est dans [src/sqlair/demo/schema.sql](src/sqlair/demo/schema.sql).

## Exécution en lecture seule

```powershell
python -m sqlair.execution data/demo.db "SELECT produit, quantite FROM stock_actuel WHERE quantite < seuil_alerte"
```

Le SQL écrit par une IA n'est jamais considéré comme sûr. SQLite applique lui-même trois protections :

| Protection | Effet |
|---|---|
| Fichier ouvert en lecture seule | Aucune écriture possible dans la base |
| Liste blanche d'actions | Tout ce qui n'est pas une lecture est refusé (`DELETE`, `ATTACH`, `PRAGMA`, plusieurs requêtes…) |
| Limites | 5 secondes, 1 000 lignes, 100 Ko par valeur |

Limite connue : une requête conçue exprès pour être lente sur une seule ligne peut dépasser les 5 secondes. C'est acceptable en local, pas pour un service en ligne.

Dans ces requêtes, `LIKE` ignore les accents et les majuscules (« ecole » trouve « École »), ce que SQLite ne fait pas d'origine.

## Évaluation

```powershell
python -m sqlair.evaluation --fournisseur groq
```

Pose [28 questions de référence](src/sqlair/evaluation/questions.toml) à la vraie IA et compare les résultats obtenus à ceux d'une requête écrite à la main.

| Modèle | Justes | Mesuré le |
|---|---|---|
| `openai/gpt-oss-120b` (Groq) | 27 sur 28 | 15 décembre 2026 |
| `gemini-3.5-flash-lite` (Gemini) | 28 sur 28, dont 1 après correction automatique | 15 décembre 2026 |

La question comptée fausse chez Groq donne les bons nombres, mais sur une seule ligne au lieu de deux ; la comparaison, stricte, la refuse. Ce score a été mesuré juste avant le dernier ajout à la consigne (garder l'année dans les périodes) ; le quota gratuit n'a pas permis de refaire un passage complet depuis. Gemini a été mesuré avec la consigne actuelle.

À lire avec prudence : un seul passage par modèle, sur des questions sans ambiguïté et une base au schéma bien commenté. Sur une autre base, avec des noms de colonnes obscurs, le score peut baisser. Il faut toujours pouvoir relire le SQL et l'explication.

## Tests

```powershell
pytest
node --test tests/web/page.test.mjs    # Node 20 ou plus, sans rien installer
```

`python tests/pire_cas.py` ouvre l'interface sur des données pénibles (noms interminables, HTML, emoji, valeurs absentes ou négatives) pour vérifier l'affichage à l'œil.

## Crédits

Police [Atkinson Hyperlegible Next et Mono](https://www.brailleinstitute.org/freefont/), du Braille Institute, conçue pour rester lisible par les personnes malvoyantes. Elle est fournie avec le projet, sous [licence OFL](src/sqlair/web/polices/OFL.txt).
