// Transforme les valeurs brutes de la base en texte lisible par un gérant.

const UNITES = { fcfa: "FCFA", xof: "FCFA", eur: "€", usd: "$", pct: "%", pourcent: "%" };

// Les alias SQL s'écrivent sans accent ni apostrophe : on les rétablit.
const MOTS = {
  annee: "année", categorie: "catégorie", quantite: "quantité", telephone: "téléphone",
  numero: "numéro", paye: "payé", payee: "payée", livree: "livrée", annulee: "annulée",
  derniere: "dernière", premiere: "première", unite: "unité", unites: "unités",
  categories: "catégories", quantites: "quantités", prenom: "prénom", debut: "début", duree: "durée",
  reference: "référence", societe: "société", employe: "employé", employes: "employés", libelle: "libellé",
};

/** Pour chaque colonne : { cle, libelle, unite, type }. */
export function decrireColonnes(colonnes, lignes) {
  return colonnes.map((cle, i) => {
    const valeurs = lignes.map((l) => l[i]).filter((v) => v !== null);
    const suffixe = cle.toLowerCase().match(/_([a-z]+)$/)?.[1];
    const unite = UNITES[suffixe] ?? "";
    return { cle, unite, type: typer(cle, valeurs), libelle: libelle(unite ? cle.slice(0, -suffixe.length - 1) : cle) };
  });
}

function typer(cle, valeurs) {
  const nom = cle.toLowerCase();
  const tous = (test) => valeurs.length > 0 && valeurs.every(test);
  if (/^(annee|année|an|year|exercice)(_|$)/.test(nom) && tous((v) => /^(19|20)\d\d$/.test(v))) return "annee";
  if (tous((v) => typeof v === "number")) return /(^|_)id$/.test(nom) ? "id" : "nombre";
  if (tous((v) => /^\d{4}-(0[1-9]|1[0-2])$/.test(v))) return "mois";
  if (tous((v) => /^\d{4}-(0[1-9]|1[0-2])-\d\d$/.test(v))) return "jour";
  return "texte";
}

/** « date_inscription » -> « Date d'inscription ». */
export function libelle(cle) {
  if (!/^[a-z0-9_]+$/.test(cle)) return cle; // déjà écrit pour être lu, ou expression SQL
  const t = cle.split("_").map((m) => MOTS[m] ?? m).join(" ").trim()
    .replace(/\bchiffre affaires\b/, "chiffre d'affaires")
    .replace(/\breste a payer\b/, "reste à payer")
    .replace(/\bseuil alerte\b/, "seuil d'alerte")
    .replace(/\bprix achat\b/, "prix d'achat").replace(/\bprix vente\b/, "prix de vente")
    .replace(/^date (?!de |d')(?=[aeiouyhé])/, "date d'")
    .replace(/^(date|lignes|mouvements|soldes) (?!des? |d')/, "$1 de ")
    .replace(/^(nb|nombre) (?!de |d')(?=[aeiouyhé])/, "nombre d'")
    .replace(/^(nb|nombre) (?!de |d')/, "nombre de ");
  return t.charAt(0).toUpperCase() + t.slice(1);
}

const nombre = formateur({ maximumFractionDigits: 2 });
const compact = formateur({ notation: "compact", maximumFractionDigits: 1 });

// Le français sépare les milliers par une espace fine, presque invisible à l'écran
// (« 890 100 » se lisait « 890100 ») : on met une espace insécable normale.
function formateur(options) {
  const f = new Intl.NumberFormat("fr-FR", options);
  return (v) => f.format(v).replaceAll("\u202f", "\u00a0");
}

export const estNumerique = (colonne) => colonne.type === "nombre";

export function formater(v, colonne) {
  if (v === null || v === undefined) return "–";
  switch (colonne.type) {
    case "nombre": return nombre(v);
    case "mois": return date(v, { month: "long", year: "numeric" });
    case "jour": return date(v, { day: "numeric", month: "short", year: "numeric" });
    default: return String(v);
  }
}

export const avecUnite = (v, c) => formater(v, c) + (c.unite && v !== null ? `\u00a0${c.unite}` : "");
export const formaterAxe = (v) => (Math.abs(v) >= 10000 ? compact(v) : nombre(v));

/** `etendue` : durée totale affichée, en ms. Au-delà de 10 mois, le jour seul serait ambigu. */
export function formaterDateCourte(v, type, etendue = 0) {
  if (type === "annee") return String(v);
  return date(v, type === "mois" || etendue > 300 * 864e5 ? { month: "short", year: "numeric" } : { day: "numeric", month: "short" });
}

/** « mois » ou « année » si la période est encore en cours : son total est partiel. */
export function periodeEnCours(v, type, maintenant = new Date()) {
  const annee = String(maintenant.getFullYear());
  if (type === "annee" && String(v) === annee) return "année";
  if (type === "mois" && v === `${annee}-${String(maintenant.getMonth() + 1).padStart(2, "0")}`) return "mois";
  return null;
}

/** Espace insécable avant ? ! : ; pour que le signe ne passe jamais seul à la ligne. */
export const typo = (texte) => texte.replace(/ (?=[?!:;»])/g, "\u00a0");

/** « 2026 », « 2026-03 » ou « 2026-03-01 » -> Date, en UTC pour éviter tout décalage d'un jour. */
export function enDate(v) {
  const [a, m = 1, j = 1] = String(v).split("-").map(Number);
  return new Date(Date.UTC(a, m - 1, j));
}

function date(v, options) {
  return new Intl.DateTimeFormat("fr-FR", { ...options, timeZone: "UTC" }).format(enDate(v));
}
