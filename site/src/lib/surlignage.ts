// Surlignage des lettres tapées dans les résultats de la recherche (« Paris » pour « par »).
// Comparaison sans accents ni majuscules, comme la recherche elle-même ; les positions
// renvoyées portent sur le texte d'origine (accents compris).

const normaliserCaractere = (caractere: string): string =>
  caractere.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Passage du texte correspondant à la saisie, [début, fin[ dans le texte d'origine :
 * de préférence au début d'un mot, sinon la première occurrence ; null si absent. */
export function passageTrouve(texte: string, requete: string): [number, number] | null {
  const cherche = [...requete].map(normaliserCaractere).join("").trim();
  if (!cherche) return null;
  // Texte normalisé, avec la position d'origine de chaque caractère normalisé
  let normalise = "";
  const origine: number[] = [];
  let position = 0;
  for (const caractere of texte) {
    for (const c of normaliserCaractere(caractere)) {
      normalise += c;
      origine.push(position);
    }
    position += caractere.length;
  }
  origine.push(position);
  let debut = -1;
  for (let i = normalise.indexOf(cherche); i !== -1; i = normalise.indexOf(cherche, i + 1)) {
    if (debut === -1) debut = i;
    if (i === 0 || /[\s'’\-()]/.test(normalise[i - 1])) {
      debut = i;
      break;
    }
  }
  if (debut === -1) return null;
  return [origine[debut], origine[debut + cherche.length]];
}
