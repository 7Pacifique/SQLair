import { afficherReponse } from "./resultat.js";
import { el, icone } from "./dom.js";
import { libelle, typo } from "./format.js";

const $ = (id) => document.getElementById(id);
const EXEMPLES_DEMO = [
  "Quel est notre chiffre d'affaires mois par mois cette année ?",
  "Quels sont nos 5 meilleurs clients ?",
  "Quels produits faut-il réapprovisionner ?",
  "Combien les clients nous doivent-ils au total ?",
];

let base = null;
let conversation = null; // identifiant de la conversation affichée
let vue = 0; // augmente à chaque changement d'écran : une réponse tardive ne s'affiche pas au mauvais endroit
let occupe = false;

// --- Échanges avec le serveur ---

async function appeler(chemin, options = {}) {
  let r;
  try {
    r = await fetch(`api/${chemin}`, options);
  } catch {
    throw new Error("SQLair ne répond plus. Vérifiez que le serveur est toujours lancé, puis réessayez.");
  }
  if (r.status === 204) return null;
  const corps = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(corps.detail ?? `Erreur inattendue du serveur (${r.status}).`);
  return corps;
}

const enJson = (donnees) => ({ method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(donnees) });
const signaler = (e) => { $("etat-base").textContent = e.message; };
const annoncer = (texte) => { $("annonce").textContent = texte; };

// --- Questions ---

async function demander(question) {
  if (occupe || !question) return;
  occuper(true);
  const maVue = vue;
  passerEnConversation();
  const bloc = creerBloc(question);
  $("fil").querySelector(".recent")?.classList.remove("recent");
  bloc.classList.add("recent"); // assez haut pour que la question puisse monter en haut de l'écran
  $("fil").append(bloc);
  bloc.scrollIntoView({ block: "start" });
  $("question").value = "";
  ajusterSaisie();
  annoncer("Recherche en cours");
  const lent = setTimeout(() => bloc.querySelector(".attente")?.append(el("p", {}, "La réponse met plus de temps que d'habitude…")), 8000);
  try {
    const r = await appeler("questions", enJson({ question, base_id: base, conversation_id: conversation }));
    if (maVue === vue) {
      conversation = r.conversation_id;
      history.replaceState(null, "", `#${conversation}`);
      remplir(bloc, r);
      annoncer("Réponse affichée");
    }
    chargerHistorique().catch(signaler);
  } catch (e) {
    if (maVue === vue) echouer(bloc, e, () => { bloc.remove(); demander(question); });
  } finally {
    clearTimeout(lent);
    occuper(false);
    if (maVue === vue && matchMedia("(hover: hover)").matches) $("question").focus({ preventScroll: true });
  }
}

function creerBloc(question) {
  return el("article", {}, el("h2", {}, typo(question)),
    el("div", { class: "reponse" }, el("div", { class: "attente" }, el("i"), el("i"), el("i"))));
}

function remplir(bloc, r) {
  bloc.querySelector(".reponse").replaceChildren(...afficherReponse(r));
}

function echouer(bloc, e, recommencer) {
  bloc.querySelector(".reponse").replaceChildren(el("div", { class: "erreur", role: "alert" },
    el("p", {}, e.message), el("button", { type: "button", class: "bouton", onclick: recommencer }, "Réessayer")));
}

function occuper(oui) {
  occupe = oui;
  $("demander").disabled = oui;
}

// --- Écrans ---

function montrerAccueil() {
  vue++;
  conversation = null;
  $("fil").replaceChildren();
  document.body.classList.add("accueil");
  if (location.hash) history.replaceState(null, "", location.pathname);
  marquerActive();
  fermerPanneau();
  adapterSaisie();
  if (matchMedia("(hover: hover)").matches) $("question").focus();
}

function passerEnConversation() {
  document.body.classList.remove("accueil");
  adapterSaisie();
}

async function ouvrirConversation(id) {
  const maVue = ++vue;
  const echanges = (await appeler(`bases/${base}/historique`)).filter((e) => e.conversation_id === id).reverse();
  if (maVue !== vue) return;
  if (!echanges.length) return montrerAccueil();
  conversation = id;
  history.replaceState(null, "", `#${id}`);
  marquerActive();
  fermerPanneau();
  passerEnConversation();
  const blocs = echanges.map((e) => creerBloc(e.question));
  $("fil").replaceChildren(...blocs);
  scrollTo(0, 0);
  // Les résultats ne sont pas enregistrés : on relance chaque requête, sans appeler l'IA.
  echanges.forEach((e, i) => {
    const relancer = () => appeler(`historique/${e.id}/relancer`, { method: "POST" })
      .then((r) => remplir(blocs[i], r), (erreur) => echouer(blocs[i], erreur, relancer));
    relancer();
  });
}

function adapterSaisie() {
  const suite = !document.body.classList.contains("accueil");
  $("question").placeholder = suite ? "Et l'an dernier ?" : "Combien de ventes ce mois-ci ?";
  $("libelle-question").textContent = suite ? "Question de suivi" : "Votre question sur vos données";
}

// --- Historique ---

async function chargerHistorique() {
  const maBase = base;
  const echanges = await appeler(`bases/${base}/historique`);
  if (maBase !== base) return;
  const groupes = new Map(); // conversation -> échanges, du plus récent au plus ancien
  for (const e of echanges) groupes.set(e.conversation_id, [...(groupes.get(e.conversation_id) ?? []), e]);
  $("historique").replaceChildren(...[...groupes].map(([id, liste]) => {
    const titre = liste.at(-1).question;
    const suites = liste.length - 1;
    const supprimer = el("button", { type: "button", class: "bouton-icone", "aria-label": `Supprimer « ${titre} »` }, icone("supprimer"));
    confirmer(supprimer, "Supprimer ?", () => supprimerConversation(id, liste));
    return el("li", { "data-id": id },
      el("a", { href: `#${id}`, title: titre }, el("span", {}, typo(titre)),
        suites ? el("small", {}, `${suites} question${suites > 1 ? "s" : ""} de suivi`) : null),
      supprimer);
  }));
  if (!groupes.size) $("historique").append(el("li", { class: "aucun" }, "Vos questions apparaîtront ici."));
  $("vider").hidden = !groupes.size;
  marquerActive();
}

async function supprimerConversation(id, echanges) {
  await Promise.all(echanges.map((e) => appeler(`historique/${e.id}`, { method: "DELETE" })));
  if (id === conversation) montrerAccueil();
  await chargerHistorique();
  if (document.activeElement === document.body) $("nouvelle").focus(); // le bouton cliqué n'existe plus
}

function marquerActive() {
  for (const li of $("historique").children) {
    li.querySelector("a")?.setAttribute("aria-current", li.dataset.id === conversation ? "page" : "false");
  }
}

// --- Bases ---

async function chargerBases(choisie) {
  const bases = await appeler("bases");
  $("base").replaceChildren(...bases.map((b) => el("option", { value: b.id }, b.nom)));
  await changerBase(bases.some((b) => b.id === choisie) ? choisie : bases[0].id);
}

async function changerBase(id) {
  base = id;
  $("base").value = id;
  try { localStorage.setItem("sqlair.base", id); } catch { /* stockage désactivé : sans conséquence */ }
  $("supprimer-base").hidden = id === "demo";
  $("etat-base").textContent = "";
  const [tables] = await Promise.all([appeler(`bases/${id}/tables`), chargerHistorique()]);
  if (id !== base) return;
  $("liste-tables").replaceChildren(...tables.map((t) =>
    el("div", {}, el("h3", { title: t.nom }, libelle(t.nom)), el("p", {}, decrireTable(t)))));
  const exemples = id === "demo" ? EXEMPLES_DEMO
    : tables.filter((t) => !t.vue).slice(0, 3).map((t) => `Combien de lignes contient la table ${t.nom} ?`);
  $("exemples").replaceChildren(...exemples.map((q) => el("button", { type: "button", onclick: () => demander(q) }, typo(q))));
}

/** « Nom, type, téléphone… » : les identifiants techniques n'apprennent rien à un gérant. */
function decrireTable({ colonnes }) {
  const noms = colonnes.map((c) => c.nom);
  const utiles = noms.filter((n) => !/(^|_)id$/i.test(n));
  return (utiles.length ? utiles : noms).map((n, i) => {
    const l = libelle(n);
    return i && l !== n ? l.charAt(0).toLowerCase() + l.slice(1) : l;
  }).join(", ");
}

async function ajouterBase(fichier) {
  $("etat-base").textContent = `Ajout de « ${fichier.name} »…`;
  $("ajouter-base").disabled = true;
  try {
    const nom = fichier.name.replace(/\.[^.]+$/, "").slice(0, 100) || "Ma base";
    const b = await appeler(`bases?nom=${encodeURIComponent(nom)}`,
      { method: "POST", body: fichier, headers: { "Content-Type": "application/octet-stream" } });
    montrerAccueil();
    await chargerBases(b.id);
    $("etat-base").textContent = `« ${b.nom} » est prête. SQLair travaille sur une copie.`;
  } catch (e) {
    signaler(e);
  } finally {
    $("ajouter-base").disabled = false;
  }
}

/** Demande confirmation dans le bouton lui-même, sans fenêtre surgissante. */
function confirmer(bouton, confirmation, action) {
  const contenu = [...bouton.childNodes];
  const nom = bouton.getAttribute("aria-label");
  let minuterie;
  const annuler = () => {
    clearTimeout(minuterie);
    delete bouton.dataset.arme;
    bouton.replaceChildren(...contenu);
    if (nom) bouton.setAttribute("aria-label", nom);
  };
  bouton.addEventListener("click", () => {
    if (bouton.dataset.arme) {
      annuler();
      action().catch(signaler);
    } else {
      bouton.dataset.arme = "oui";
      bouton.textContent = confirmation;
      bouton.removeAttribute("aria-label");
      annoncer("Appuyez une seconde fois pour confirmer.");
      minuterie = setTimeout(annuler, 5000);
    }
  });
  bouton.addEventListener("blur", annuler);
}

// --- Panneau latéral sur petit écran ---

const petitEcran = matchMedia("(max-width: 860px)");

function ouvrirPanneau() {
  document.body.classList.add("panneau-ouvert");
  $("panneau").inert = false;
  $("voile").hidden = false;
  $("ouvrir-panneau").setAttribute("aria-expanded", "true");
  $("fermer-panneau").focus();
}

function fermerPanneau() {
  const etaitOuvert = document.body.classList.contains("panneau-ouvert");
  document.body.classList.remove("panneau-ouvert");
  $("panneau").inert = petitEcran.matches;
  $("voile").hidden = true;
  $("ouvrir-panneau").setAttribute("aria-expanded", "false");
  if (etaitOuvert) $("ouvrir-panneau").focus();
}

// --- Démarrage ---

function ajusterSaisie() {
  const zone = $("question");
  zone.style.height = "auto";
  zone.style.height = `${zone.scrollHeight}px`;
}

$("composeur").addEventListener("submit", (e) => { e.preventDefault(); demander($("question").value.trim()); });
$("question").addEventListener("input", ajusterSaisie);
$("question").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); demander($("question").value.trim()); }
});
$("nouvelle").addEventListener("click", montrerAccueil);
$("ouvrir-panneau").addEventListener("click", ouvrirPanneau);
$("fermer-panneau").addEventListener("click", fermerPanneau);
$("voile").addEventListener("click", fermerPanneau);
petitEcran.addEventListener("change", fermerPanneau);
addEventListener("keydown", (e) => {
  if (e.key === "Escape" && document.body.classList.contains("panneau-ouvert")) fermerPanneau();
});
$("base").addEventListener("change", (e) => { montrerAccueil(); changerBase(e.target.value).catch(signaler); });
$("ajouter-base").addEventListener("click", () => $("fichier").click());
$("fichier").addEventListener("change", (e) => {
  const [fichier] = e.target.files;
  if (fichier) ajouterBase(fichier);
  e.target.value = ""; // permet de choisir à nouveau le même fichier
});
confirmer($("supprimer-base"), "Confirmer : retirer la base et son historique", async () => {
  await appeler(`bases/${base}`, { method: "DELETE" });
  montrerAccueil();
  await chargerBases("demo");
});
confirmer($("vider"), "Confirmer : tout effacer", async () => {
  await appeler(`bases/${base}/historique`, { method: "DELETE" });
  montrerAccueil();
  await chargerHistorique();
});
addEventListener("click", (e) => {
  const lien = e.target.closest?.('a[href^="#"]:not(.evitement)');
  if (!lien || e.ctrlKey || e.metaKey) return; // Ctrl+clic : nouvel onglet, comme un lien normal
  e.preventDefault();
  const id = lien.hash.slice(1);
  if (id) ouvrirConversation(id).catch(signaler);
  else montrerAccueil();
});

try {
  fermerPanneau();
  adapterSaisie();
  let memoire = null;
  try { memoire = localStorage.getItem("sqlair.base"); } catch { /* stockage désactivé */ }
  const demandee = location.hash.slice(1);
  await chargerBases(memoire);
  if (demandee) await ouvrirConversation(demandee);
  else if (matchMedia("(hover: hover)").matches) $("question").focus();
} catch (e) {
  $("exemples").replaceChildren(el("p", { class: "erreur", role: "alert" }, e.message));
}
