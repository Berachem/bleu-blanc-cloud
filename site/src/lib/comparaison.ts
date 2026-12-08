// Comparateur de deux organisations : format de l'index (/comparer.json) et calcul des écarts.
// Fonctions pures, partagées par la page /comparer/ (navigateur) et testées.

/** Catégorie notée : [identifiant, libellé, poids de la méthodologie]. */
export type CategorieComparee = [id: string, libelle: string, poids: number];
/** Organisation : [slug, nom, type, département, score, note, provisoire, scores par catégorie
 * (dans l'ordre des catégories, null si non évaluée)]. */
export type LigneComparaison = [
  slug: string,
  nom: string,
  type: string,
  departement: string,
  score: number,
  note: string,
  provisoire: 0 | 1,
  scores: (number | null)[],
];
export interface IndexComparaison {
  categories: CategorieComparee[];
  organisations: LigneComparaison[];
}

export interface EcartCategorie {
  id: string;
  libelle: string;
  a: number | null;
  b: number | null;
  /** b − a, null si l'une des deux n'est pas évaluée. */
  ecart: number | null;
}

export function comparer(index: IndexComparaison, a: LigneComparaison, b: LigneComparaison) {
  const categories: EcartCategorie[] = index.categories.map(([id, libelle], rang) => {
    const sa = a[7][rang] ?? null;
    const sb = b[7][rang] ?? null;
    return { id, libelle, a: sa, b: sb, ecart: sa != null && sb != null ? Math.round(sb - sa) : null };
  });
  return { ecartGlobal: b[4] - a[4], categories };
}

/** Phrase de synthèse, factuelle et neutre (jamais « meilleur » ni « mauvais »). */
export function phraseSynthese(a: LigneComparaison, b: LigneComparaison): string {
  const ecart = b[4] - a[4];
  if (ecart === 0) return `${a[1]} et ${b[1]} ont le même score : ${a[4]}/100.`;
  const [devant, derriere] = ecart > 0 ? [b, a] : [a, b];
  const points = Math.abs(ecart);
  return `${devant[1]} obtient ${points} point${points > 1 ? "s" : ""} de plus que ${derriere[1]} (${devant[4]}/100 contre ${derriere[4]}/100).`;
}

/** Catégories où les deux organisations diffèrent le plus (écart non nul), par écart absolu. */
export const differencesPrincipales = (ecarts: EcartCategorie[], limite = 2): EcartCategorie[] =>
  ecarts
    .filter((e) => e.ecart != null && e.ecart !== 0)
    .sort((x, y) => Math.abs(y.ecart!) - Math.abs(x.ecart!))
    .slice(0, limite);
