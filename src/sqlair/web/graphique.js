// Choisit un graphique d'après la forme du résultat, puis le dessine.

import { avecUnite, enDate, estNumerique, formater, formaterAxe, formaterDateCourte, periodeEnCours } from "./format.js";
import { el, svg } from "./dom.js";

const BARRES_MAX = 15; // au-delà, un tableau se lit mieux
const TEMPS = ["annee", "mois", "jour"];

/** Renvoie { type, axe, mesures }, ou null si un tableau est plus honnête. */
export function choisirGraphique(colonnes, lignes, tronque) {
  if (tronque || lignes.length < 2) return null; // un résultat partiel donnerait une fausse image
  const mesures = colonnes.flatMap((c, i) => (estNumerique(c) ? [i] : []));
  if (!mesures.length) return null;

  // Un axe doit nommer chaque ligne une seule fois.
  const peutServir = (i) => {
    const v = lignes.map((l) => l[i]);
    return !v.includes(null) && new Set(v).size === v.length;
  };
  // Plusieurs colonnes descriptives : c'est une liste (des clients et leur date
  // d'inscription, par exemple), pas une évolution ni un classement.
  const descriptives = colonnes.filter((c) => c.type === "texte" || TEMPS.includes(c.type)).length;
  if (descriptives > 2) return null;
  const temps = descriptives > 1 ? -1 : colonnes.findIndex((c, i) => TEMPS.includes(c.type) && peutServir(i));
  if (temps >= 0 && lignes.length >= 3) {
    const completes = mesures.filter((m) => lignes.every((l) => l[m] !== null));
    return completes.length ? { type: "courbe", axe: temps, mesures: completes } : null;
  }
  const nom = temps >= 0 ? temps : colonnes.findIndex((c, i) => c.type === "texte" && peutServir(i));
  if (nom >= 0 && lignes.length <= BARRES_MAX) return { type: "barres", axe: nom, mesures };
  return null;
}

/** Graduations rondes (0, 500 000, 1 000 000…) qui couvrent [min, max]. */
export function graduations(min, max, nombre = 4) {
  if (min === max) max = min + 1;
  const brut = (max - min) / nombre;
  const puissance = 10 ** Math.floor(Math.log10(brut));
  const pas = [1, 2, 2.5, 5, 10].map((f) => f * puissance).find((p) => p >= brut);
  const debut = Math.floor(min / pas);
  const fin = Math.ceil(max / pas);
  return Array.from({ length: fin - debut + 1 }, (_, i) => Number(((debut + i) * pas).toPrecision(12)));
}

export function dessinerGraphique(choix, colonnes, lignes) {
  const zone = el("div");
  const trace = el("div");
  let mesure = choix.mesures[0];
  const dessiner = () => (choix.type === "courbe" ? courbe : barres)(trace, colonnes[choix.axe], colonnes[mesure],
    lignes.map((l) => ({ nom: l[choix.axe], valeur: l[mesure] })));

  if (choix.mesures.length > 1) {
    // Une seule grandeur à la fois : deux échelles sur un même graphique trompent.
    zone.append(el("label", { class: "mesure" }, "Afficher ",
      el("select", { onchange: (e) => { mesure = Number(e.target.value); dessiner(); } },
        ...choix.mesures.map((m) => el("option", { value: m }, colonnes[m].libelle)))));
  }
  zone.append(trace);
  if (choix.type === "courbe") {
    let largeur = 0; // la courbe se dessine dès que sa largeur est connue, puis à chaque changement
    new ResizeObserver(([e]) => {
      if (Math.abs(e.contentRect.width - largeur) > 1) { largeur = e.contentRect.width; dessiner(); }
    }).observe(trace);
  } else dessiner();
  return zone;
}

function legende(axe, mesure, points) {
  const phrases = mesure.unite ? [`${mesure.libelle}, en ${mesure.unite}.`] : [];
  for (const p of points) {
    // Sans cette précision, le dernier point se lirait comme une chute.
    const periode = periodeEnCours(p.nom, axe.type);
    if (periode) phrases.push(`${formater(p.nom, axe)} : ${periode} en cours, chiffre encore partiel.`);
  }
  return phrases.length ? [el("p", { class: "legende-unite" }, phrases.map((t) => t[0].toUpperCase() + t.slice(1)).join(" "))] : [];
}

function barres(zone, axe, mesure, points) {
  const valeurs = points.map((p) => p.valeur ?? 0);
  const min = Math.min(0, ...valeurs);
  const etendue = Math.max(0, ...valeurs) - min || 1;
  const pct = (v) => `${(v / etendue) * 100}%`;
  zone.replaceChildren(el("ul", { class: "barres", "aria-label": `${mesure.libelle} par ${axe.libelle.toLowerCase()}` },
    ...points.map((p) => {
      const v = p.valeur ?? 0;
      const barre = el("span", { class: v < 0 ? "barre negative" : "barre", hidden: v === 0 });
      barre.style.left = pct(Math.min(0, v) - min);
      barre.style.width = pct(Math.abs(v));
      const nom = formater(p.nom, axe);
      return el("li", {}, el("span", { class: "nom", title: nom }, nom),
        el("span", { class: "piste", "aria-hidden": "true" }, barre),
        el("span", { class: "valeur" }, formater(p.valeur, mesure)));
    })), ...legende(axe, mesure, points));
}

function courbe(zone, axe, mesure, points) {
  points = points.map((p) => ({ ...p, t: +enDate(p.nom) })).sort((a, b) => a.t - b.t);
  const valeurs = points.map((p) => p.valeur);
  const L = Math.max(zone.clientWidth, 240), H = 260;
  const ticks = graduations(Math.min(0, ...valeurs), Math.max(0, ...valeurs));
  const marge = { haut: 12, droite: 16, bas: 30, gauche: 12 + 8 * Math.max(...ticks.map((t) => formaterAxe(t).length)) };
  const bas = ticks[0], haut = ticks.at(-1);
  const t0 = points[0].t, t1 = points.at(-1).t;
  // Position selon la date, pas selon le rang : un mois absent laisse un vrai écart.
  const x = (t) => marge.gauche + ((t - t0) / (t1 - t0)) * (L - marge.gauche - marge.droite);
  const y = (v) => marge.haut + (1 - (v - bas) / (haut - bas)) * (H - marge.haut - marge.bas);
  const ligne = points.map((p, i) => `${i ? "L" : "M"}${x(p.t).toFixed(1)} ${y(p.valeur).toFixed(1)}`).join("");

  // Dates écrites de droite à gauche : la plus récente apparaît toujours.
  const dates = [];
  let dernier = Infinity;
  for (const p of points.toReversed()) {
    if (dernier - x(p.t) < 92) continue;
    dernier = x(p.t);
    const ancre = L - dernier < 44 ? "end" : "middle";
    dates.push(svg("text", { x: dernier, y: H - 8, "text-anchor": ancre }, formaterDateCourte(p.nom, axe.type, t1 - t0)));
  }

  const repere = svg("line", { class: "repere", y1: marge.haut, y2: y(bas) });
  const point = svg("circle", { class: "point", r: 5 });
  const dessin = svg("svg", {
    viewBox: `0 0 ${L} ${H}`, width: L, height: H, tabindex: 0, role: "img",
    "aria-label": `Courbe : ${mesure.libelle}, de ${formater(points[0].nom, axe)} à ${formater(points.at(-1).nom, axe)}. Flèches gauche et droite pour lire chaque valeur.`,
  },
  ...ticks.flatMap((t) => [
    svg("line", { class: t === 0 ? "base" : "grille", x1: marge.gauche, x2: L - marge.droite, y1: y(t), y2: y(t) }),
    svg("text", { x: marge.gauche - 8, y: y(t) + 4, "text-anchor": "end" }, formaterAxe(t)),
  ]),
  ...dates,
  svg("path", { class: "aire", d: `${ligne}L${x(t1)} ${y(0)}L${x(t0)} ${y(0)}Z` }),
  svg("path", { class: "ligne", d: ligne }), repere, point);

  const bulle = el("div", { class: "bulle", role: "status" });
  const cadre = el("div", { class: "cadre-courbe" }, dessin, bulle);
  let actif = null;
  const montrer = (i) => {
    if (i === actif) return;
    actif = i;
    cadre.classList.toggle("active", i !== null);
    if (i === null) return;
    const p = points[i], px = x(p.t), py = y(p.valeur);
    repere.setAttribute("x1", px);
    repere.setAttribute("x2", px);
    point.setAttribute("cx", px);
    point.setAttribute("cy", py);
    bulle.replaceChildren(el("strong", {}, avecUnite(p.valeur, mesure)), el("span", {}, formater(p.nom, axe)));
    // À côté du repère plutôt qu'au-dessus du point, pour ne jamais cacher la courbe au même endroit.
    const large = bulle.offsetWidth;
    bulle.style.left = `${px + 14 + large > L ? px - 14 - large : px + 14}px`;
    bulle.style.top = `${Math.max(py - bulle.offsetHeight - 10, 0)}px`;
  };
  const suivre = (e) => {
    const px = e.clientX - dessin.getBoundingClientRect().left;
    montrer(points.reduce((m, p, i) => (Math.abs(x(p.t) - px) < Math.abs(x(points[m].t) - px) ? i : m), 0));
  };
  dessin.addEventListener("pointermove", suivre);
  dessin.addEventListener("pointerdown", suivre);
  // Au doigt, la valeur reste affichée jusqu'à ce qu'on touche ailleurs (blur) : sinon le doigt la cache.
  dessin.addEventListener("pointerleave", (e) => { if (e.pointerType === "mouse") montrer(null); });
  dessin.addEventListener("blur", () => montrer(null));
  dessin.addEventListener("focus", () => { if (dessin.matches(":focus-visible")) montrer(points.length - 1); });
  dessin.addEventListener("keydown", (e) => {
    const pas = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
    if (!pas) return;
    e.preventDefault();
    montrer(Math.min(Math.max((actif ?? points.length) + pas, 0), points.length - 1));
  });
  zone.replaceChildren(cadre, ...legende(axe, mesure, points));
}
