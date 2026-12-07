// Chiffres des dossiers par type d'organisation (hôpitaux, universités), calculés au build
// depuis les exports : aucun chiffre écrit en dur. Totaux uniquement ; seuls les meilleurs
// scores (note A confirmée) sont cités nommément.
import { meta, observatoire, organisations } from "./donnees";
import type { EntreeIndex, OrganisationExport } from "./types";
import { meilleursScores, pourcentage, rapport, resumer, resumerParType, type Resume } from "./statistiques";
import { ORDRE_TYPES } from "./types-organisation";

export interface LigneComparaison extends Resume {
  type: string;
  /** Part des messageries identifiées de niveau D (Cloud Act ou loi équivalente). */
  partMessagerieD: number | null;
}

/** Part des organisations dont la catégorie est évaluée et au score donné (0 = niveau D,
 * 100 = niveau A), parmi celles où elle est évaluée. */
function partCategorie(
  fiches: readonly OrganisationExport[],
  categorie: string,
  score: number,
): { part: number; evaluees: number } | null {
  const evaluees = fiches
    .map((f) => f.score.detail.find((d) => d.categorie === categorie))
    .filter((d) => d?.evaluable && d.score != null);
  if (!evaluees.length) return null;
  return { part: pourcentage(evaluees.filter((d) => d!.score === score).length, evaluees.length), evaluees: evaluees.length };
}

export function chiffresType(type: string) {
  const entrees = observatoire();
  const fiches = new Map(organisations().map((o) => [o.slug, o]));
  const fichesDe = (liste: readonly EntreeIndex[]) =>
    liste.map((e) => fiches.get(e.slug)).filter((f): f is OrganisationExport => Boolean(f));
  const membres = entrees.filter((e) => e.type === type);
  const autres = entrees.filter((e) => e.type !== type);
  const resume = resumer(membres);
  const comparaison: LigneComparaison[] = resumerParType(entrees, ORDRE_TYPES).map((ligne) => ({
    ...ligne,
    partMessagerieD: partCategorie(fichesDe(entrees.filter((e) => e.type === ligne.type)), "messagerie", 0)?.part ?? null,
  }));
  const villes = comparaison.find((l) => l.type === "commune") ?? null;
  const messagerie = partCategorie(fichesDe(membres), "messagerie", 0);
  const hebergement = partCategorie(fichesDe(membres), "hebergement", 100);
  return {
    date: meta().date_campagne,
    versionMethodo: meta().version_methodo,
    resume,
    resumeAutres: resumer(autres),
    villes,
    /** « N fois plus souvent noté D ou E qu'une ville » (null si non significatif). */
    rapportDEVilles: villes && type !== "commune" ? rapport(resume.partDE, villes.partDE) : null,
    comparaison,
    messagerieD: messagerie,
    hebergementEuropeen: hebergement,
    provisoires: membres.filter((e) => e.note_provisoire).length,
    meilleurs: meilleursScores(membres, 5),
    notesAConfirmees: membres.filter((e) => e.note === "A" && !e.note_provisoire).length,
  };
}
