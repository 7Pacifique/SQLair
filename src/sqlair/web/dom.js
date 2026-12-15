// Création d'éléments. Le texte passe toujours par des nœuds texte, jamais par
// innerHTML : un client nommé « <img onerror=…> » reste un simple nom.

function creer(element, attributs, enfants) {
  for (const [cle, v] of Object.entries(attributs)) {
    if (cle.startsWith("on")) element.addEventListener(cle.slice(2), v);
    else if (v === true) element.setAttribute(cle, "");
    else if (v !== false && v != null) element.setAttribute(cle, v);
  }
  element.append(...enfants.filter((e) => e != null));
  return element;
}

export const el = (nom, attributs = {}, ...enfants) => creer(document.createElement(nom), attributs, enfants);
export const svg = (nom, attributs = {}, ...enfants) =>
  creer(document.createElementNS("http://www.w3.org/2000/svg", nom), attributs, enfants);
export const icone = (nom) => svg("svg", { class: "icone", "aria-hidden": "true" }, svg("use", { href: `#i-${nom}` }));
