// Page « Chiffres clés » (/chiffres/) : réserve de statistiques prêtes à citer, calculées au
// build depuis les exports. Fonctions pures, testées dans chiffres.test.ts.
// Règle éditoriale : uniquement des totaux. Les fournisseurs peuvent être nommés (ce sont des
// entreprises), les organisations jamais, sauf un territoire au meilleur score moyen.
import { pourcentage, resumer, resumerParType, type EntreeStatistique } from "./statistiques.ts";

export interface ConstatChiffres {
  categorie: string;
  cle: string;
  valeur: string;
  fournisseur_id?: string | null;
  niveau: string;
  preuve?: unknown;
}

export interface FicheChiffres extends EntreeStatistique {
  departement?: string | null;
  departement_nom?: string | null;
  population?: number | null;
  constats: ConstatChiffres[];
  detail: { categorie: string; evaluable: boolean; score?: number | null }[];
  fournisseurs: Record<string, { nom: string; niveau: string }>;
  historique?: { date: string; note: string; provisoire?: boolean | null }[] | null;
}

export interface Frequence {
  id: string;
  nom: string;
  nombre: number;
  /** Part (0 à 100) de la population de référence. */
  part: number;
  niveau?: string;
  positif?: boolean;
}

const RANG: Record<string, number> = { A: 0, B: 1, C: 2, D: 3, E: 4 };

/** Tranches de population des villes (habitants). */
export const TRANCHES: { id: string; libelle: string; min: number; max: number }[] = [
  { id: "10-20k", libelle: "10 000 à 20 000 hab.", min: 0, max: 20_000 },
  { id: "20-50k", libelle: "20 000 à 50 000 hab.", min: 20_000, max: 50_000 },
  { id: "50-100k", libelle: "50 000 à 100 000 hab.", min: 50_000, max: 100_000 },
  { id: "100-200k", libelle: "100 000 à 200 000 hab.", min: 100_000, max: 200_000 },
  { id: "200k+", libelle: "200 000 hab. et plus", min: 200_000, max: Infinity },
];

const regle = (c: ConstatChiffres): { id: string; positif: boolean } | null => {
  const preuve = c.preuve as { regle?: unknown; signal_positif?: unknown } | null | undefined;
  return preuve && typeof preuve.regle === "string" ? { id: preuve.regle, positif: preuve.signal_positif === true } : null;
};

const categorieEvaluee = (f: FicheChiffres, categorie: string) => {
  const d = f.detail.find((x) => x.categorie === categorie);
  return d?.evaluable && d.score != null ? d.score : null;
};

/** Nombre d'organisations par fournisseur (une fois par organisation), les plus fréquents d'abord. */
function fournisseursFrequents(
  fiches: readonly FicheChiffres[],
  filtre: (c: ConstatChiffres) => boolean,
  total: number,
  limite: number,
): Frequence[] {
  const comptes = new Map<string, number>();
  const noms = new Map<string, { nom: string; niveau: string }>();
  for (const f of fiches) {
    const ids = new Set(f.constats.filter(filtre).map((c) => c.fournisseur_id).filter((id): id is string => Boolean(id)));
    for (const id of ids) {
      comptes.set(id, (comptes.get(id) ?? 0) + 1);
      if (f.fournisseurs[id]) noms.set(id, f.fournisseurs[id]);
    }
  }
  return [...comptes]
    .map(([id, nombre]) => ({ id, nom: noms.get(id)?.nom ?? id, niveau: noms.get(id)?.niveau, nombre, part: pourcentage(nombre, total) }))
    .sort((a, b) => b.nombre - a.nombre || a.nom.localeCompare(b.nom, "fr"))
    .slice(0, limite);
}

/** Services détectés par les règles (nom affiché = valeur du constat), une fois par organisation. */
function servicesFrequents(
  fiches: readonly FicheChiffres[],
  categories: readonly string[],
  total: number,
  limite: number,
): Frequence[] {
  const comptes = new Map<string, Frequence>();
  for (const f of fiches) {
    const vus = new Set<string>();
    for (const c of f.constats) {
      const r = regle(c);
      if (!r || !categories.includes(c.categorie) || vus.has(r.id)) continue;
      vus.add(r.id);
      const actuel = comptes.get(r.id) ?? { id: r.id, nom: c.valeur, nombre: 0, part: 0, niveau: c.niveau, positif: r.positif };
      actuel.nombre += 1;
      comptes.set(r.id, actuel);
    }
  }
  return [...comptes.values()]
    .map((s) => ({ ...s, part: pourcentage(s.nombre, total) }))
    .sort((a, b) => b.nombre - a.nombre || a.nom.localeCompare(b.nom, "fr"))
    .slice(0, limite);
}

export function calculerChiffres(fiches: readonly FicheChiffres[], ordreTypes: readonly string[]) {
  const total = fiches.length;
  const communes = fiches.filter((f) => f.type === "commune");

  // Messagerie : niveau D = Cloud Act ou loi extraterritoriale équivalente
  const messageries = fiches.filter((f) => categorieEvaluee(f, "messagerie") != null);
  const messagerieD = messageries.filter((f) => categorieEvaluee(f, "messagerie") === 0);
  const habitants = (liste: readonly FicheChiffres[]) =>
    liste.filter((f) => f.type === "commune").reduce((s, f) => s + (f.population ?? 0), 0);

  // Hébergement
  const hebergements = fiches.filter((f) => categorieEvaluee(f, "hebergement") != null);
  const hebergementEurope = hebergements.filter((f) => categorieEvaluee(f, "hebergement") === 100);
  const cdnExtraEuropeen = fiches.filter((f) => f.constats.some((c) => c.categorie === "hebergement" && c.cle === "cdn" && c.niveau !== "A")).length;

  // Mesure d'audience extra-européenne (niveau D)
  const audienceD = fiches.filter((f) => categorieEvaluee(f, "mesure_audience") === 0).length;
  const sansTraceur = fiches.filter((f) => !f.constats.some((c) => c.categorie === "mesure_audience" && c.niveau !== "A")).length;

  // Territoires : départements où cohabitent une note A et une note D ou E ; meilleur score moyen
  const parDepartement = new Map<string, FicheChiffres[]>();
  for (const f of fiches) {
    if (f.departement) parDepartement.set(f.departement, [...(parDepartement.get(f.departement) ?? []), f]);
  }
  const contrastes = [...parDepartement.values()].filter(
    (liste) => liste.some((f) => f.note === "A") && liste.some((f) => f.note === "D" || f.note === "E"),
  ).length;
  const meilleurDepartement =
    [...parDepartement.values()]
      .filter((liste) => liste.length >= 5)
      .map((liste) => ({ code: liste[0].departement!, nom: liste[0].departement_nom ?? liste[0].departement!, ...resumer(liste) }))
      .sort((a, b) => (b.moyenne ?? 0) - (a.moyenne ?? 0) || a.code.localeCompare(b.code))[0] ?? null;

  // Taille des villes
  const tailles = TRANCHES.map((t) => ({
    ...t,
    ...resumer(communes.filter((f) => f.population != null && f.population >= t.min && f.population < t.max)),
  })).filter((t) => t.nombre > 0);

  // Dynamique : note améliorée entre la première et la dernière analyse confirmées
  let progressions = 0;
  let versA = 0;
  for (const f of fiches) {
    const h = [...(f.historique ?? [])].filter((p) => !p.provisoire).sort((a, b) => Date.parse(a.date) - Date.parse(b.date));
    if (h.length >= 2 && RANG[h[h.length - 1].note] < RANG[h[0].note]) {
      progressions += 1;
      if (h[h.length - 1].note === "A") versA += 1;
    }
  }

  return {
    total,
    resume: resumer(fiches),
    parType: resumerParType(fiches, ordreTypes),
    messagerie: {
      evaluees: messageries.length,
      d: messagerieD.length,
      partD: pourcentage(messagerieD.length, messageries.length),
      habitantsD: habitants(messagerieD),
      habitantsTotal: habitants(messageries),
      fournisseurs: fournisseursFrequents(messageries, (c) => c.categorie === "messagerie", messageries.length, 6),
    },
    hebergement: {
      evaluees: hebergements.length,
      partEurope: pourcentage(hebergementEurope.length, hebergements.length),
      fournisseurs: fournisseursFrequents(hebergements, (c) => c.categorie === "hebergement" && c.cle === "hebergeur", hebergements.length, 6),
      cdnExtraEuropeen,
    },
    dns: fournisseursFrequents(fiches, (c) => c.categorie === "dns", total, 6),
    suites: servicesFrequents(fiches, ["suites_saas"], total, 8),
    servicesTiers: servicesFrequents(fiches, ["services_tiers", "mesure_audience"], total, 12),
    audience: { partD: pourcentage(audienceD, total), partSansTraceur: pourcentage(sansTraceur, total) },
    territoires: { departements: parDepartement.size, contrastes, meilleurDepartement },
    tailles,
    dynamique: { progressions, versA },
  };
}

export type Chiffres = ReturnType<typeof calculerChiffres>;
