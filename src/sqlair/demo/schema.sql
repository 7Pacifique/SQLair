-- Base de démonstration de SQLair : une entreprise commerciale au Bénin.
--
-- Conventions
--   * Montants en FCFA, toujours entiers : le franc CFA n'a pas de centimes.
--   * Dates au format ISO 'AAAA-MM-JJ' : le tri alphabétique est alors le tri
--     chronologique. CHECK (date(x) IS x) refuse tout autre format.
--   * STRICT : SQLite refuse un texte dans une colonne INTEGER, ce qu'il
--     accepterait sans cela.
--
-- Les commentaires placés DANS les CREATE sont conservés par SQLite (table
-- sqlite_master). L'assistant pourra donc les lire pour comprendre les colonnes.

CREATE TABLE clients (
    id               INTEGER PRIMARY KEY,
    nom              TEXT NOT NULL,
    type             TEXT NOT NULL CHECK (type IN ('particulier', 'entreprise')),
    telephone        TEXT NOT NULL UNIQUE,
    ville            TEXT NOT NULL,
    date_inscription TEXT NOT NULL CHECK (date(date_inscription) IS date_inscription)
) STRICT;

CREATE TABLE categories (
    id  INTEGER PRIMARY KEY,
    nom TEXT NOT NULL UNIQUE
) STRICT;

CREATE TABLE produits (
    id           INTEGER PRIMARY KEY,
    nom          TEXT NOT NULL UNIQUE,
    categorie_id INTEGER NOT NULL REFERENCES categories (id),
    prix_achat   INTEGER NOT NULL CHECK (prix_achat > 0),  -- coût actuel d'une unité, en FCFA
    prix_vente   INTEGER NOT NULL CHECK (prix_vente > 0),  -- prix actuel ; le prix réellement facturé est dans lignes_commande
    seuil_alerte INTEGER NOT NULL CHECK (seuil_alerte >= 0)  -- en dessous de cette quantité, il faut réapprovisionner
) STRICT;

CREATE TABLE commandes (
    id            INTEGER PRIMARY KEY,
    client_id     INTEGER NOT NULL REFERENCES clients (id),
    date_commande TEXT NOT NULL CHECK (date(date_commande) IS date_commande),
    statut        TEXT NOT NULL CHECK (statut IN ('en_attente', 'livree', 'annulee'))  -- une commande annulée ne compte pas dans le chiffre d'affaires
) STRICT;

CREATE TABLE lignes_commande (
    commande_id   INTEGER NOT NULL REFERENCES commandes (id),
    produit_id    INTEGER NOT NULL REFERENCES produits (id),
    quantite      INTEGER NOT NULL CHECK (quantite > 0),
    prix_unitaire INTEGER NOT NULL CHECK (prix_unitaire > 0),  -- prix facturé le jour de la commande, en FCFA
    PRIMARY KEY (commande_id, produit_id)
) STRICT;

CREATE TABLE paiements (
    id            INTEGER PRIMARY KEY,
    commande_id   INTEGER NOT NULL REFERENCES commandes (id),
    montant       INTEGER NOT NULL CHECK (montant > 0),  -- en FCFA ; une commande peut être payée en plusieurs fois
    mode          TEXT NOT NULL CHECK (mode IN ('especes', 'mobile_money', 'virement')),
    date_paiement TEXT NOT NULL CHECK (date(date_paiement) IS date_paiement)
) STRICT;

CREATE TABLE mouvements_stock (
    id             INTEGER PRIMARY KEY,
    produit_id     INTEGER NOT NULL REFERENCES produits (id),
    type           TEXT NOT NULL CHECK (type IN ('entree', 'sortie')),
    quantite       INTEGER NOT NULL CHECK (quantite > 0),  -- toujours positive : le sens est donné par type
    date_mouvement TEXT NOT NULL CHECK (date(date_mouvement) IS date_mouvement),
    commande_id    INTEGER REFERENCES commandes (id),  -- commande livrée, pour une sortie ; NULL pour une entrée
    CHECK ((type = 'sortie') = (commande_id IS NOT NULL))
) STRICT;

-- Index sur les clés étrangères et les dates, utilisées par presque toutes les questions.
CREATE INDEX idx_produits_categorie  ON produits (categorie_id);
CREATE INDEX idx_commandes_client    ON commandes (client_id);
CREATE INDEX idx_commandes_date      ON commandes (date_commande);
CREATE INDEX idx_lignes_produit      ON lignes_commande (produit_id);
CREATE INDEX idx_paiements_commande  ON paiements (commande_id);
CREATE INDEX idx_mouvements_produit  ON mouvements_stock (produit_id);

-- Vues : des calculs délicats, écrits une seule fois et toujours à jour.

CREATE VIEW stock_actuel AS
-- Quantité en stock de chaque produit : entrées moins sorties.
SELECT p.id AS produit_id,
       p.nom AS produit,
       p.seuil_alerte,
       COALESCE(SUM(CASE m.type WHEN 'entree' THEN m.quantite ELSE -m.quantite END), 0) AS quantite
FROM produits p
LEFT JOIN mouvements_stock m ON m.produit_id = p.id
GROUP BY p.id;

CREATE VIEW soldes_commandes AS
-- Total, montant payé et reste à payer de chaque commande non annulée, en FCFA.
-- Lignes et paiements sont additionnés séparément : les joindre directement
-- multiplierait les lignes entre elles et fausserait les totaux.
SELECT c.id AS commande_id,
       c.client_id,
       c.date_commande,
       c.statut,
       l.total,
       COALESCE(p.paye, 0) AS paye,
       l.total - COALESCE(p.paye, 0) AS reste_a_payer
FROM commandes c
JOIN (SELECT commande_id, SUM(quantite * prix_unitaire) AS total
      FROM lignes_commande GROUP BY commande_id) l ON l.commande_id = c.id
LEFT JOIN (SELECT commande_id, SUM(montant) AS paye
           FROM paiements GROUP BY commande_id) p ON p.commande_id = c.id
WHERE c.statut <> 'annulee';
