// Lancement : node --test tests/web/page.test.mjs
import assert from "node:assert/strict";
import test from "node:test";
import { avecUnite, decrireColonnes, formater, periodeEnCours } from "../../src/sqlair/web/format.js";
import { choisirGraphique, graduations } from "../../src/sqlair/web/graphique.js";

const net = (t) => t.replace(/[\u00a0\u202f]/g, " ");
const decrire = (cle, ...valeurs) => decrireColonnes([cle], valeurs.map((v) => [v]))[0];
const choisir = (cles, lignes, tronque = false) => choisirGraphique(decrireColonnes(cles, lignes), lignes, tronque);

test("libellés lisibles", () => {
  const l = (cle) => { const c = decrire(cle, 1); return c.libelle + (c.unite && ` (${c.unite})`); };
  assert.equal(l("chiffre_affaires_fcfa"), "Chiffre d'affaires (FCFA)");
  assert.equal(l("nb_commandes"), "Nombre de commandes");
  assert.equal(l("nb_achats"), "Nombre d'achats");
  assert.equal(l("nombre_de_clients"), "Nombre de clients");
  assert.equal(l("quantite"), "Quantité");
  assert.equal(l("COUNT(*)"), "COUNT(*)");
  assert.equal(l("date_inscription"), "Date d'inscription");
  assert.equal(l("date_commande"), "Date de commande");
  assert.equal(l("date_de_naissance"), "Date de naissance");
  assert.equal(l("date"), "Date");
  assert.equal(l("prix_achat"), "Prix d'achat");
  assert.equal(l("prix_unitaire"), "Prix unitaire");
});

test("nombres, dates et identifiants", () => {
  assert.equal(net(avecUnite(53064650, decrire("total_fcfa", 53064650))), "53 064 650 FCFA");
  assert.equal(formater(1234, decrire("client_id", 1234)), "1234");
  assert.equal(formater(2026, decrire("annee", 2026)), "2026");
  assert.equal(formater("2026-03", decrire("mois", "2026-03")), "mars 2026");
  assert.equal(formater("2026-03-15", decrire("date_commande", "2026-03-15")), "15 mars 2026");
  assert.equal(formater(null, decrire("x", null)), "–");
  assert.equal(decrire("telephone", "01 00 00 00 12").type, "texte");
});

test("une évolution donne une courbe", () => {
  assert.deepEqual(choisir(["mois", "total"], [["2026-01", 1], ["2026-02", 3], ["2026-03", 2]]),
    { type: "courbe", axe: 0, mesures: [1] });
});

test("un classement donne des barres, avec toutes ses mesures", () => {
  assert.deepEqual(choisir(["id", "nom", "nb", "total"], [[1, "A", 4, 10], [2, "B", 2, 5]]),
    { type: "barres", axe: 1, mesures: [2, 3] });
});

test("pas de graphique quand il tromperait", () => {
  assert.equal(choisir(["nom", "total"], [["A", 1]]), null, "une seule ligne");
  assert.equal(choisir(["nom", "ville"], [["A", "x"], ["B", "y"]]), null, "aucun nombre");
  assert.equal(choisir(["nom", "total"], [["A", 1], ["A", 2]]), null, "noms en double");
  assert.equal(choisir(["nom", "total"], [["A", 1], [null, 2]]), null, "nom absent");
  assert.equal(choisir(["nom", "total"], [["A", 1], ["B", 2]], true), null, "résultat partiel");
  assert.equal(choisir(["nom", "total"], Array.from({ length: 16 }, (_, i) => [`c${i}`, i])), null, "trop de barres");
  assert.equal(choisir(["mois", "type", "total"], [["2026-01", "a", 1], ["2026-01", "b", 2], ["2026-02", "a", 1]]), null, "deux dimensions");
  assert.equal(choisir(["nom", "ville", "date_inscription", "solde"],
    [["A", "x", "2026-01-01", 1], ["B", "y", "2026-02-01", 2], ["C", "z", "2026-03-01", 3]]), null, "liste de clients");
  assert.equal(choisir(["nom", "date_inscription", "solde"],
    [["A", "2026-01-01", 1], ["B", "2026-02-01", 2], ["C", "2026-03-01", 3]]).type, "barres", "pas une évolution");
});

test("la période en cours est signalée", () => {
  const le15decembre = new Date(2026, 11, 15);
  assert.equal(periodeEnCours("2026-12", "mois", le15decembre), "mois");
  assert.equal(periodeEnCours("2026-11", "mois", le15decembre), null);
  assert.equal(periodeEnCours(2026, "annee", le15decembre), "année");
});

test("graduations rondes", () => {
  assert.deepEqual(graduations(0, 3537800), [0, 1000000, 2000000, 3000000, 4000000]);
  assert.deepEqual(graduations(-3, 7), [-5, -2.5, 0, 2.5, 5, 7.5]);
  assert.ok(graduations(0, 0).length > 1);
});
