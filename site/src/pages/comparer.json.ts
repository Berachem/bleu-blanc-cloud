// Index léger du comparateur (/comparer/), chargé à la demande par le navigateur : score
// global et score de chaque catégorie notée, pour toutes les organisations.
import type { APIRoute } from "astro";
import { index, organisation } from "../lib/donnees";
import type { CategorieComparee, IndexComparaison } from "../lib/comparaison";
import { LIBELLES_CATEGORIES } from "../lib/format";
import type { Categorie } from "../lib/types";

// Ordre et poids de la méthodologie (section « Catégories et pondération »)
const CATEGORIES: CategorieComparee[] = (
  [
    ["hebergement", 25],
    ["messagerie", 25],
    ["dns", 10],
    ["suites_saas", 15],
    ["services_tiers", 15],
    ["mesure_audience", 10],
  ] as [Categorie, number][]
).map(([id, poids]) => [id, LIBELLES_CATEGORIES[id], poids]);

export const GET: APIRoute = () => {
  const contenu: IndexComparaison = {
    categories: CATEGORIES,
    organisations: index().map((e) => {
      const detail = organisation(e.slug).score.detail;
      const scores = CATEGORIES.map(([id]) => {
        const categorie = detail.find((d) => d.categorie === id);
        return categorie?.evaluable && categorie.score != null ? Math.round(categorie.score) : null;
      });
      return [e.slug, e.nom, e.type, e.departement_nom ?? "", e.score, e.note, e.note_provisoire ? 1 : 0, scores];
    }),
  };
  return new Response(JSON.stringify(contenu), { headers: { "Content-Type": "application/json; charset=utf-8" } });
};
