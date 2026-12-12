// Tests de la page « Chiffres clés » (statistiques agrégées prêtes à citer).
import assert from "node:assert/strict";
import { test } from "node:test";
import { calculerChiffres, type ConstatChiffres, type FicheChiffres } from "./chiffres.ts";

const mx = (fournisseur: string, niveau: string): ConstatChiffres => ({ categorie: "messagerie", cle: "mx", valeur: "mx", fournisseur_id: fournisseur, niveau });
const service = (regle: string, nom: string, niveau: string, positif = false, categorie = "services_tiers"): ConstatChiffres => ({
  categorie,
  cle: "script_tiers",
  valeur: nom,
  fournisseur_id: null,
  niveau,
  preuve: { regle, signal_positif: positif },
});
const FOURNISSEURS = { microsoft: { nom: "Microsoft", niveau: "D" }, ovhcloud: { nom: "OVHcloud", niveau: "A" } };

const fiche = (
  nom: string,
  departement: string,
  population: number,
  note: string,
  score: number,
  messagerie: number,
  constats: ConstatChiffres[],
  historique: FicheChiffres["historique"] = null,
): FicheChiffres => ({
  slug: nom,
  nom,
  type: "commune",
  departement,
  departement_nom: `Dép. ${departement}`,
  population,
  note,
  score,
  constats,
  detail: [
    { categorie: "messagerie", evaluable: true, score: messagerie },
    { categorie: "hebergement", evaluable: true, score: messagerie },
    { categorie: "mesure_audience", evaluable: true, score: constats.some((c) => c.categorie === "mesure_audience" && c.niveau === "D") ? 0 : 100 },
  ],
  fournisseurs: FOURNISSEURS,
  historique,
});

const fiches = [
  fiche("A1", "33", 15_000, "A", 95, 100, [mx("ovhcloud", "A"), service("matomo", "Matomo", "A", true, "mesure_audience")], [
    { date: "2026-08-01", note: "C" },
    { date: "2026-09-01", note: "A" },
  ]),
  fiche("A2", "33", 60_000, "A", 90, 100, [mx("ovhcloud", "A"), service("google-fonts", "Google Fonts", "D")]),
  fiche("D1", "33", 30_000, "D", 40, 0, [mx("microsoft", "D"), service("google-analytics", "Google Analytics", "D", false, "mesure_audience"), service("google-fonts", "Google Fonts", "D")]),
  fiche("B1", "75", 250_000, "B", 75, 0, [mx("microsoft", "D")]),
];
const c = calculerChiffres(fiches, ["commune"]);

test("vue d'ensemble", () => {
  assert.equal(c.total, 4);
  assert.equal(c.resume.repartition.A, 2);
  assert.equal(c.parType[0].nombre, 4);
});

test("messagerie : part Cloud Act, habitants concernés, fournisseurs nommés", () => {
  assert.equal(c.messagerie.partD, 50);
  assert.equal(c.messagerie.habitantsD, 280_000);
  assert.equal(c.messagerie.habitantsTotal, 355_000);
  assert.deepEqual(c.messagerie.fournisseurs.map((f) => [f.nom, f.nombre, f.part]), [
    ["Microsoft", 2, 50],
    ["OVHcloud", 2, 50],
  ]);
});

test("services tiers comptés une fois par organisation, signaux positifs repérés", () => {
  const fonts = c.servicesTiers.find((s) => s.id === "google-fonts");
  assert.equal(fonts?.nombre, 2);
  assert.equal(fonts?.part, 50);
  assert.equal(c.servicesTiers.find((s) => s.id === "matomo")?.positif, true);
  assert.equal(c.audience.partD, 25);
  assert.equal(c.audience.partSansTraceur, 75);
});

test("territoires : contrastes A / D-E, pas de meilleur département sous 5 organisations", () => {
  assert.equal(c.territoires.departements, 2);
  assert.equal(c.territoires.contrastes, 1);
  assert.equal(c.territoires.meilleurDepartement, null);
});

test("taille des villes et progressions", () => {
  assert.deepEqual(c.tailles.map((t) => [t.id, t.nombre]), [
    ["10-20k", 1],
    ["20-50k", 1],
    ["50-100k", 1],
    ["200k+", 1],
  ]);
  assert.deepEqual(c.dynamique, { progressions: 1, versA: 1 });
});
