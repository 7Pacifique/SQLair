// Affiche une réponse : le résultat d'abord, puis l'explication et le SQL.

import { avecUnite, decrireColonnes, estNumerique, formater } from "./format.js";
import { choisirGraphique, dessinerGraphique } from "./graphique.js";
import { el, icone } from "./dom.js";

export function afficherReponse(r) {
  if (!r.sql) return [el("p", { class: "impossible" }, r.explication)];
  return [
    r.erreur ? el("p", { class: "erreur", role: "alert" }, r.erreur) : afficherResultat(r),
    el("div", { class: "explication" }, el("h3", {}, "Ce qui est calculé"), el("p", {}, r.explication)),
    afficherSql(r.sql),
  ];
}

function afficherResultat({ id, resultat }) {
  const { lignes, tronque } = resultat;
  const colonnes = decrireColonnes(resultat.colonnes, lignes);
  if (!lignes.length || (lignes.length === 1 && lignes[0].every((v) => v === null))) {
    return el("p", { class: "vide" }, "Aucun résultat : rien dans la base ne correspond à cette question. Vérifiez l'orthographe d'un nom, ou élargissez la période.");
  }
  if (lignes.length === 1) {
    return colonnes.length === 1 ? chiffreCle(lignes[0][0], colonnes[0])
      : el("dl", { class: "fiche" }, ...colonnes.flatMap((c, i) => [el("dt", {}, c.libelle), el("dd", {}, avecUnite(lignes[0][i], c))]));
  }

  const choix = choisirGraphique(colonnes, lignes, tronque);
  const contenu = el("div");
  const vues = [["Graphique", () => dessinerGraphique(choix, colonnes, lignes)], ["Tableau", () => tableau(colonnes, lignes)]];
  const boutons = vues.map(([nom, creer]) => el("button", {
    type: "button",
    onclick: (e) => {
      contenu.replaceChildren(creer());
      for (const b of boutons) b.setAttribute("aria-pressed", b === e.currentTarget);
    },
  }, nom));
  boutons[choix ? 0 : 1].click();

  const compte = `${lignes.length.toLocaleString("fr-FR").replace("\u202f", "\u00a0")} lignes`;
  return el("div", {},
    el("div", { class: "outils" },
      choix ? el("div", { class: "bascule", role: "group", "aria-label": "Affichage" }, ...boutons) : null,
      el("span", { class: "compte" }, tronque ? `Les ${compte.replace(" lignes", " premières lignes")}. Il y en a davantage.` : compte),
      el("a", { class: "lien", href: `api/historique/${id}/csv`, download: "" }, icone("exporter"), "Exporter pour Excel")),
    contenu);
}

function chiffreCle(v, colonne) {
  const nombre = estNumerique(colonne);
  const texte = formater(v, colonne);
  const valeur = el("strong", {}, texte, colonne.unite ? el("span", { class: "unite" }, ` ${colonne.unite}`) : null);
  // Un montant ne se coupe jamais en deux : il rétrécit selon sa longueur.
  if (nombre) valeur.style.setProperty("--longueur", texte.length);
  return el("div", { class: nombre ? "chiffre" : "chiffre texte" }, valeur, el("span", {}, colonne.libelle));
}

function tableau(colonnes, lignes) {
  const classe = (c) => (estNumerique(c) ? "nombre" : null);
  return el("div", { class: "defilement", tabindex: "0", role: "region", "aria-label": "Tableau des résultats" },
    el("table", {},
      el("thead", {}, el("tr", {}, ...colonnes.map((c) =>
        el("th", { scope: "col", class: classe(c) }, c.libelle + (c.unite ? ` (${c.unite})` : ""))))),
      el("tbody", {}, ...lignes.map((l) => el("tr", {}, ...l.map((v, i) =>
        el("td", { class: classe(colonnes[i]) }, formater(v, colonnes[i]))))))));
}

const MOTS_SQL = /('(?:[^']|'')*')|\b(WITH|RECURSIVE|SELECT|DISTINCT|FROM|LEFT|INNER|CROSS|JOIN|ON|WHERE|AND|OR|NOT|IN|EXISTS|IS|NULL|LIKE|BETWEEN|GROUP|BY|HAVING|ORDER|ASC|DESC|LIMIT|OFFSET|AS|CASE|WHEN|THEN|ELSE|END|UNION|ALL|EXCEPT|INTERSECT|OVER|PARTITION|SUM|COUNT|AVG|MIN|MAX|ROUND|COALESCE)\b/gi;

function afficherSql(sql) {
  const code = el("code");
  let fin = 0;
  for (const m of sql.matchAll(MOTS_SQL)) {
    code.append(sql.slice(fin, m.index), el("span", { class: m[1] ? "chaine" : "mot" }, m[0]));
    fin = m.index + m[0].length;
  }
  code.append(sql.slice(fin));

  const libelle = el("span", { role: "status" }, "Copier");
  const copier = async () => {
    try {
      await navigator.clipboard.writeText(sql);
      libelle.textContent = "Copié";
    } catch {
      getSelection().selectAllChildren(code);
      libelle.textContent = "Sélectionné, faites Ctrl+C";
    }
    setTimeout(() => { libelle.textContent = "Copier"; }, 2500);
  };
  return el("div", { class: "sql" },
    el("div", { class: "entete-sql" }, el("h3", {}, "Requête SQL"),
      el("button", { type: "button", class: "lien", onclick: copier }, icone("copier"), libelle)),
    el("pre", {}, code));
}
