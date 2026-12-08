// Flux RSS 2.0 de « Ça bouge » : une entrée par progression de note (uniquement les hausses).
import type { APIRoute } from "astro";
import { SITE } from "../../config";
import { PERIODE_FLUX_JOURS, progressionsDepuis } from "../../lib/ca-bouge";
import { meta } from "../../lib/donnees";
import { echapperXml as x, titreProgression } from "../../lib/progressions";

export const GET: APIRoute = () => {
  const progressions = progressionsDepuis(PERIODE_FLUX_JOURS).slice(0, 50);
  const lien = (chemin: string) => new URL(chemin, SITE.url).href;
  const elements = progressions.map((p) => {
    const url = lien(`/organisation/${p.slug}/`);
    const description = `${p.nom}${p.departement ? ` (${p.departement})` : ""} passe de la note ${p.avant.note} (${p.avant.score}/100) à la note ${p.apres.note} (${p.apres.score}/100), soit +${p.apres.score - p.avant.score} points.`;
    return `    <item>
      <title>${x(titreProgression(p))}</title>
      <link>${x(url)}</link>
      <guid isPermaLink="false">${x(`${p.slug}:${p.date.slice(0, 10)}:${p.apres.note}`)}</guid>
      <pubDate>${new Date(p.date).toUTCString()}</pubDate>
      <description>${x(description)}</description>
    </item>`;
  });
  const xml = `<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:atom="http://www.w3.org/2005/Atom">
  <channel>
    <title>${x(`${SITE.nom} — Ça bouge`)}</title>
    <link>${x(lien("/ca-bouge/"))}</link>
    <atom:link href="${x(lien("/ca-bouge/flux.xml"))}" rel="self" type="application/rss+xml" />
    <description>Les organisations publiques qui améliorent leur note de souveraineté numérique.</description>
    <language>fr-FR</language>
    <lastBuildDate>${new Date(meta().date_campagne).toUTCString()}</lastBuildDate>
${elements.join("\n")}
  </channel>
</rss>
`;
  return new Response(xml, { headers: { "Content-Type": "application/rss+xml; charset=utf-8" } });
};
