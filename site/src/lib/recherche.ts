// Recherche instantanée : classement des organisations et des territoires (départements,
// régions) pour une saisie. Fonctions pures, partagées par le navigateur (Recherche.astro) et
// testées dans recherche.test.ts. L'index est produit au build par pages/recherche.json.ts.

/** Organisation : [slug, nom, département, note, score, domaine, provisoire, type]. */
export type LigneOrganisation = [
  slug: string,
  nom: string,
  departement: string,
  note: string,
  score: number,
  domaine: string,
  provisoire: 0 | 1,
  type: string,
];
/** Territoire : [adresse de la page, nom, niveau, code, organisations, score moyen, note moyenne]. */
export type LigneTerritoire = [
  url: string,
  nom: string,
  niveau: "departement" | "region",
  code: string,
  nombre: number,
  moyenne: number,
  note: string,
];
export interface IndexRecherche {
  organisations: LigneOrganisation[];
  territoires: LigneTerritoire[];
}
export type Resultat =
  | { genre: "organisation"; ligne: LigneOrganisation; approchant: boolean }
  | { genre: "territoire"; ligne: LigneTerritoire; approchant: boolean };

export const RANG_APPROCHANT = 6;
const ABSENT = 99;
const SEPARATEURS = /[\s'’\-()]+/;

export const normaliser = (texte: string): string =>
  texte.normalize("NFD").replace(/[̀-ͯ]/g, "").toLowerCase();

/** Distance d'édition (insertion, suppression, substitution, inversion de deux lettres
 * voisines), arrêtée dès qu'elle dépasse « maximum ». */
export function distanceEdition(a: string, b: string, maximum: number): number {
  if (Math.abs(a.length - b.length) > maximum) return maximum + 1;
  let avantDerniere: number[] = [];
  let derniere = Array.from({ length: b.length + 1 }, (_, j) => j);
  for (let i = 1; i <= a.length; i++) {
    const courante = [i];
    let minimumLigne = i;
    for (let j = 1; j <= b.length; j++) {
      const cout = a[i - 1] === b[j - 1] ? 0 : 1;
      let valeur = Math.min(derniere[j] + 1, courante[j - 1] + 1, derniere[j - 1] + cout);
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) {
        valeur = Math.min(valeur, avantDerniere[j - 2] + 1);
      }
      courante.push(valeur);
      minimumLigne = Math.min(minimumLigne, valeur);
    }
    if (minimumLigne > maximum) return maximum + 1;
    avantDerniere = derniere;
    derniere = courante;
  }
  return derniere[b.length];
}

/** Fautes de frappe tolérées selon la longueur de la saisie : aucune sous 4 lettres (trop de
 * faux positifs), une jusqu'à 7, deux au-delà. */
export const tolerance = (longueur: number): number => (longueur < 4 ? 0 : longueur < 8 ? 1 : 2);

/** La saisie ressemble-t-elle au début du nom ou de l'un de ses mots, à quelques fautes près ?
 * Renvoie un écart entre 0 et 1 (moins de fautes et début du nom d'abord), null sinon. */
function approchant(nom: string, requete: string): number | null {
  const maximum = tolerance(requete.length);
  if (maximum === 0) return null;
  const debuts = [0];
  for (const separateur of nom.matchAll(new RegExp(SEPARATEURS.source, "g"))) {
    debuts.push((separateur.index ?? 0) + separateur[0].length);
  }
  let meilleur: number | null = null;
  for (const debut of debuts) {
    const suite = nom.slice(debut);
    // Préfixe de même longueur, ou d'une lettre de plus ou de moins (lettre oubliée ou en trop)
    const fautes = Math.min(
      ...[0, 1, -1].map((ecart) => distanceEdition(requete, suite.slice(0, requete.length + ecart), maximum)),
    );
    if (fautes <= maximum) {
      const ecart = (fautes - 1) * 0.2 + (debut > 0 ? 0.5 : 0);
      meilleur = meilleur == null ? ecart : Math.min(meilleur, ecart);
    }
  }
  return meilleur;
}

/** Rang de pertinence (0 = meilleur) : nom exact, nom qui commence par la saisie, mot entier,
 * début d'un mot, présence dans le nom, présence dans le texte secondaire (département,
 * domaine), puis nom approchant (fautes de frappe : 6 à 7). ABSENT si rien ne correspond. */
export function pertinence(nomBrut: string, requete: string, secondaire = ""): number {
  const nom = normaliser(nomBrut);
  if (nom === requete) return 0;
  if (nom.startsWith(requete)) return 1;
  const mots = nom.split(SEPARATEURS);
  if (mots.includes(requete)) return 2;
  if (mots.some((mot) => mot.startsWith(requete))) return 3;
  if (nom.includes(requete)) return 4;
  if (secondaire && normaliser(secondaire).includes(requete)) return 5;
  const ecart = approchant(nom, requete);
  return ecart == null ? ABSENT : RANG_APPROCHANT + ecart;
}

/** Résultats pour une saisie : 8 au plus, dont 3 territoires au plus. Les noms approchants
 * (fautes de frappe) ne sont proposés qu'en l'absence de correspondance exacte. À pertinence égale,
 * l'organisation passe avant le territoire (« Paris » : la ville, puis le département), puis
 * le nom le plus court. */
export function rechercher(index: IndexRecherche, saisie: string, limite = 8, limiteTerritoires = 3): Resultat[] {
  const requete = normaliser(saisie.trim());
  if (requete.length < 2) return [];
  const candidats: { resultat: Resultat; rang: number; ordreGenre: number }[] = [];
  for (const ligne of index.organisations) {
    const rang = pertinence(ligne[1], requete, `${ligne[2]} ${ligne[5]}`);
    if (rang < ABSENT) {
      candidats.push({ resultat: { genre: "organisation", ligne, approchant: rang >= RANG_APPROCHANT }, rang, ordreGenre: 0 });
    }
  }
  const territoires: typeof candidats = [];
  for (const ligne of index.territoires) {
    // Un numéro de département tapé tel quel (« 93 », « 2a ») trouve le département
    const rang = ligne[2] === "departement" && normaliser(ligne[3]) === requete ? 0 : pertinence(ligne[1], requete);
    if (rang < ABSENT) {
      territoires.push({ resultat: { genre: "territoire", ligne, approchant: rang >= RANG_APPROCHANT }, rang, ordreGenre: 1 });
    }
  }
  const trier = (a: (typeof candidats)[number], b: (typeof candidats)[number]) =>
    a.rang - b.rang || a.ordreGenre - b.ordreGenre || a.resultat.ligne[1].length - b.resultat.ligne[1].length;
  candidats.push(...territoires.sort(trier).slice(0, limiteTerritoires));
  // Noms approchants seulement quand rien ne correspond exactement (sinon, du bruit)
  const exacts = candidats.some((c) => c.rang < RANG_APPROCHANT);
  return candidats
    .filter((c) => !exacts || c.rang < RANG_APPROCHANT)
    .sort(trier)
    .slice(0, limite)
    .map((c) => c.resultat);
}
