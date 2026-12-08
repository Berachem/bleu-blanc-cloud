// Index léger pour la recherche instantanée, chargé à la demande par le navigateur :
// organisations (analyses sur demande comprises) et territoires ayant une page.
import type { APIRoute } from "astro";
import { index } from "../lib/donnees";
import type { IndexRecherche } from "../lib/recherche";
import { resumer } from "../lib/statistiques";
import {
  listeDepartements,
  listeRegions,
  organisationsDeLaRegion,
  organisationsDuDepartement,
  urlDepartement,
  urlRegion,
} from "../lib/territoires";

export const GET: APIRoute = () => {
  const contenu: IndexRecherche = {
    organisations: index().map((e) => [
      e.slug,
      e.nom,
      e.departement_nom ?? "",
      e.note,
      e.score,
      e.domaine,
      e.note_provisoire ? 1 : 0,
      e.type,
    ]),
    territoires: [
      ...listeDepartements().map((d) => {
        const r = resumer(organisationsDuDepartement(d.code));
        return [urlDepartement(d.code), d.nom, "departement", d.code, r.nombre, Math.round(r.moyenne ?? 0), r.noteMoyenne ?? ""] as const;
      }),
      ...listeRegions().map((region) => {
        const r = resumer(organisationsDeLaRegion(region.code));
        return [urlRegion(region), region.nom, "region", region.code, r.nombre, Math.round(r.moyenne ?? 0), r.noteMoyenne ?? ""] as const;
      }),
    ].map((ligne) => [...ligne]) as IndexRecherche["territoires"],
  };
  return new Response(JSON.stringify(contenu), { headers: { "Content-Type": "application/json; charset=utf-8" } });
};
