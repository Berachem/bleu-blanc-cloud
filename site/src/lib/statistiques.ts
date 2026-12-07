// Statistiques agrégées calculées au build (dossiers par type, pages des territoires).
// Fonctions pures, sans import de données : testées dans statistiques.test.ts.
// Règle éditoriale : seuls des totaux sont publiés, et les seules organisations citées
// nommément sont les meilleurs scores (note A confirmée). Jamais de liste des moins bien notées.

export const NOTES = ["A", "B", "C", "D", "E"] as const;
export type NoteLettre = (typeof NOTES)[number];

/** Champs utiles d'une entrée de l'index (EntreeIndex). */
export interface EntreeStatistique {
  slug: string;
  nom: string;
  type: string;
  score: number;
  note: string;
  note_provisoire?: boolean | null;
}

export interface Resume {
  nombre: number;
  /** Score moyen (null sans organisation). */
  moyenne: number | null;
  /** Note correspondant au score moyen (mêmes seuils que la méthodologie). */
  noteMoyenne: NoteLettre | null;
  repartition: Record<NoteLettre, number>;
  /** Parts en pourcentage (0 à 100, non arrondies). */
  partA: number;
  partDE: number;
}

/** A ≥ 85 · B ≥ 70 · C ≥ 50 · D ≥ 30 · E < 30 (méthodologie, section 9). */
export function noteDepuisScore(score: number): NoteLettre {
  if (score >= 85) return "A";
  if (score >= 70) return "B";
  if (score >= 50) return "C";
  if (score >= 30) return "D";
  return "E";
}

export const pourcentage = (valeur: number, total: number): number => (total ? (100 * valeur) / total : 0);

export function resumer(entrees: readonly EntreeStatistique[]): Resume {
  const repartition = { A: 0, B: 0, C: 0, D: 0, E: 0 } as Record<NoteLettre, number>;
  for (const entree of entrees) {
    if ((NOTES as readonly string[]).includes(entree.note)) repartition[entree.note as NoteLettre] += 1;
  }
  const nombre = entrees.length;
  const moyenne = nombre ? entrees.reduce((somme, e) => somme + e.score, 0) / nombre : null;
  return {
    nombre,
    moyenne,
    noteMoyenne: moyenne == null ? null : noteDepuisScore(moyenne),
    repartition,
    partA: pourcentage(repartition.A, nombre),
    partDE: pourcentage(repartition.D + repartition.E, nombre),
  };
}

/** Résumé par type, dans l'ordre donné (types absents ignorés). */
export function resumerParType(
  entrees: readonly EntreeStatistique[],
  ordre: readonly string[],
): ({ type: string } & Resume)[] {
  return ordre
    .map((type) => ({ type, ...resumer(entrees.filter((e) => e.type === type)) }))
    .filter((ligne) => ligne.nombre > 0);
}

/** Meilleurs scores : note A confirmée (non provisoire) uniquement, score décroissant. */
export function meilleursScores<T extends EntreeStatistique>(entrees: readonly T[], limite: number): T[] {
  return entrees
    .filter((e) => e.note === "A" && !e.note_provisoire)
    .sort((a, b) => b.score - a.score || a.nom.localeCompare(b.nom, "fr"))
    .slice(0, limite);
}

/** Rapport entre deux parts (ex. « 3 fois plus »), null si non significatif. */
export function rapport(part: number, reference: number): number | null {
  if (reference <= 0 || part <= 0) return null;
  return part / reference;
}

/** Adresse lisible d'un territoire : « Île-de-France » → « ile-de-france ». */
export function slugTerritoire(nom: string): string {
  return nom
    .normalize("NFD")
    .replace(/[̀-ͯ]/g, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "-")
    .replace(/^-+|-+$/g, "");
}

/** Pourcentage affiché : entier, sauf sous 10 % (une décimale) pour ne pas écraser les écarts. */
export function formaterPart(part: number): string {
  const chiffres = part > 0 && part < 10 ? 1 : 0;
  return `${part.toLocaleString("fr-FR", { minimumFractionDigits: 0, maximumFractionDigits: chiffres })} %`;
}
