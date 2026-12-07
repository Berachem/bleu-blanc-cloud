// Pages des territoires (/departement/<code>/, /region/<nom>/), calculées au build depuis
// les exports. Seuls les territoires où au moins une organisation est analysée ont une page.
import topologie from "../donnees-carte/situation.topo.json";
import { departements, observatoire } from "./donnees";
import { nomsRegions } from "./simulateur";
import { slugTerritoire } from "./statistiques";
import type { DepartementExport, EntreeIndex } from "./types";

export interface Region {
  code: string;
  nom: string;
  slug: string;
}

export interface Departement {
  code: string;
  nom: string;
  region: Region | null;
  export: DepartementExport;
}

// Rattachement département → région du fond de carte (repli si l'export ne le donne pas)
const REGION_DU_DEPARTEMENT: Record<string, string> = Object.fromEntries(
  (topologie as unknown as {
    objects: { departements: { geometries: { properties: { code: string; region: string } }[] } };
  }).objects.departements.geometries.map(({ properties }) => [properties.code, properties.region]),
);

export const urlDepartement = (code: string): string => `/departement/${encodeURIComponent(code)}/`;
export const urlRegion = (region: Region): string => `/region/${region.slug}/`;

let cacheRegions: Region[] | null = null;
let cacheDepartements: Departement[] | null = null;

/** Régions ayant au moins une organisation analysée, par ordre alphabétique (en cache). */
export function listeRegions(): Region[] {
  cacheRegions ??= calculerRegions();
  return cacheRegions;
}

function calculerRegions(): Region[] {
  const noms = nomsRegions();
  const codes = new Set<string>();
  for (const entree of observatoire()) {
    const code = codeRegion(entree);
    if (code) codes.add(code);
  }
  const vus = new Set<string>();
  return [...codes]
    .map((code) => {
      const nom = noms[code] ?? code;
      let slug = slugTerritoire(nom) || code;
      if (vus.has(slug)) slug = `${slug}-${code}`;
      vus.add(slug);
      return { code, nom, slug };
    })
    .sort((a, b) => a.nom.localeCompare(b.nom, "fr"));
}

/** Région d'une organisation : celle de l'export, sinon celle de son département. */
export function codeRegion(entree: Pick<EntreeIndex, "region" | "departement">): string | null {
  return entree.region || (entree.departement ? REGION_DU_DEPARTEMENT[entree.departement] ?? null : null);
}

/** Départements ayant au moins une organisation analysée, par code (calcul mis en cache :
 * appelé par chaque fiche). */
export function listeDepartements(): Departement[] {
  cacheDepartements ??= calculerDepartements();
  return cacheDepartements;
}

function calculerDepartements(): Departement[] {
  const regions = new Map(listeRegions().map((r) => [r.code, r]));
  return departements()
    .filter((d) => d.nombre_organisations > 0)
    .map((d) => {
      const code = d.region || REGION_DU_DEPARTEMENT[d.code];
      return { code: d.code, nom: d.nom, region: (code && regions.get(code)) || null, export: d };
    })
    .sort((a, b) => a.code.localeCompare(b.code, "fr", { numeric: true }));
}

export const organisationsDuDepartement = (code: string): EntreeIndex[] =>
  observatoire().filter((e) => e.departement === code);

export const organisationsDeLaRegion = (code: string): EntreeIndex[] =>
  observatoire().filter((e) => codeRegion(e) === code);

/** Tous les départements de la région (avec ou sans organisation), pour la carte zoomée. */
export const codesDepartementsDeLaRegion = (code: string): string[] =>
  Object.entries(REGION_DU_DEPARTEMENT)
    .filter(([, region]) => region === code)
    .map(([departement]) => departement);

/** Tri alphabétique des organisations (jamais par score : une page de territoire n'est pas un
 * classement). */
export const parNom = (entrees: readonly EntreeIndex[]): EntreeIndex[] =>
  [...entrees].sort((a, b) => a.nom.localeCompare(b.nom, "fr"));
