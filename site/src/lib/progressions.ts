// « Ça bouge » : les dernières progressions de note (ex. « passe de C à A »), tirées de
// l'historique des fiches. Uniquement les hausses : jamais de liste des baisses (ton du
// projet : des pistes, pas des reproches). Fonctions pures, testées.
import type { PointEvolution } from "./evolution.ts";

const RANG: Record<string, number> = { A: 0, B: 1, C: 2, D: 3, E: 4 };

export interface OrganisationHistorique {
  slug: string;
  nom: string;
  type: string;
  departement_nom?: string | null;
  historique?: readonly PointEvolution[] | null;
}

export interface Progression {
  slug: string;
  nom: string;
  type: string;
  departement: string | null;
  date: string;
  avant: PointEvolution;
  apres: PointEvolution;
}

/** Progressions de note d'une organisation : chaque passage d'une analyse à la suivante vers
 * une meilleure note confirmée (ni l'une ni l'autre provisoire), encore valable aujourd'hui
 * (la dernière analyse n'est pas retombée sous la note atteinte). */
export function progressionsOrganisation(org: OrganisationHistorique): Progression[] {
  const points = [...(org.historique ?? [])].sort((a, b) => Date.parse(a.date) - Date.parse(b.date));
  if (points.length < 2) return [];
  const actuel = points[points.length - 1];
  const resultat: Progression[] = [];
  for (let i = 1; i < points.length; i++) {
    const avant = points[i - 1];
    const apres = points[i];
    if (avant.provisoire || apres.provisoire) continue;
    if (RANG[apres.note] < RANG[avant.note] && RANG[actuel.note] <= RANG[apres.note]) {
      resultat.push({
        slug: org.slug,
        nom: org.nom,
        type: org.type,
        departement: org.departement_nom ?? null,
        date: apres.date,
        avant,
        apres,
      });
    }
  }
  return resultat;
}

/** Progressions de toutes les organisations depuis « depuis » (date ISO incluse), les plus
 * récentes d'abord (puis le plus grand gain de points). */
export function dernieresProgressions(organisations: readonly OrganisationHistorique[], depuis: string): Progression[] {
  const seuil = Date.parse(depuis);
  return organisations
    .flatMap(progressionsOrganisation)
    .filter((p) => Date.parse(p.date) >= seuil)
    .sort(
      (a, b) =>
        Date.parse(b.date) - Date.parse(a.date) ||
        b.apres.score - b.avant.score - (a.apres.score - a.avant.score) ||
        a.nom.localeCompare(b.nom, "fr"),
    );
}

/** Date ISO « jours » avant la date donnée. */
export const joursAvant = (iso: string, jours: number): string =>
  new Date(Date.parse(iso) - jours * 86_400_000).toISOString();

/** « Exempleville passe de C à A » */
export const titreProgression = (p: Progression): string => `${p.nom} passe de ${p.avant.note} à ${p.apres.note}`;

/** Échappement XML (flux RSS). */
export const echapperXml = (texte: string): string =>
  texte.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;").replace(/'/g, "&apos;");
