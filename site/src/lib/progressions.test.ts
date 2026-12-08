// Tests de « Ça bouge » : progressions de note tirées de l'historique.
import assert from "node:assert/strict";
import { test } from "node:test";
import type { PointEvolution } from "./evolution.ts";
import { dernieresProgressions, echapperXml, joursAvant, progressionsOrganisation, titreProgression } from "./progressions.ts";

const p = (date: string, score: number, note: PointEvolution["note"], provisoire = false): PointEvolution => ({
  date: `${date}T03:00:00Z`,
  score,
  note,
  provisoire,
});
const org = (nom: string, historique: PointEvolution[]) => ({
  slug: nom.toLowerCase(),
  nom,
  type: "commune",
  departement_nom: "Gironde",
  historique,
});

// Historique de la fiche de démonstration Exempleville : C → B → A
const exempleville = org("Exempleville", [
  p("2026-07-05", 62, "C"),
  p("2026-07-26", 62, "C"),
  p("2026-08-16", 74, "B"),
  p("2026-09-06", 88, "A"),
  p("2026-09-27", 100, "A"),
]);

test("chaque passage à une meilleure note, dans l'ordre", () => {
  const progressions = progressionsOrganisation(exempleville);
  assert.deepEqual(
    progressions.map((x) => [x.date.slice(0, 10), x.avant.note, x.apres.note]),
    [
      ["2026-08-16", "C", "B"],
      ["2026-09-06", "B", "A"],
    ],
  );
  assert.equal(titreProgression(progressions[1]), "Exempleville passe de B à A");
});

test("jamais les baisses, ni une hausse de score sans changement de note", () => {
  const baisse = org("Baisse", [p("2026-08-01", 81, "B"), p("2026-09-01", 68, "C")]);
  const stable = org("Stable", [p("2026-08-01", 70, "B"), p("2026-09-01", 84, "B")]);
  assert.deepEqual(progressionsOrganisation(baisse), []);
  assert.deepEqual(progressionsOrganisation(stable), []);
});

test("une progression retombée depuis n'est plus affichée", () => {
  const yoyo = org("Yoyo", [p("2026-08-01", 60, "C"), p("2026-08-15", 86, "A"), p("2026-09-01", 72, "B")]);
  assert.deepEqual(progressionsOrganisation(yoyo), []);
  const partielle = org("Partielle", [p("2026-07-01", 40, "D"), p("2026-08-01", 72, "B"), p("2026-09-01", 86, "A"), p("2026-09-20", 74, "B")]);
  assert.deepEqual(progressionsOrganisation(partielle).map((x) => x.apres.note), ["B"]);
});

test("notes provisoires ignorées", () => {
  const provisoire = org("Provisoire", [p("2026-08-01", 60, "C"), p("2026-09-01", 90, "A", true)]);
  assert.deepEqual(progressionsOrganisation(provisoire), []);
});

test("historique dans le désordre ou trop court", () => {
  const desordre = org("Desordre", [p("2026-09-01", 90, "A"), p("2026-08-01", 60, "C")]);
  assert.equal(progressionsOrganisation(desordre).length, 1);
  assert.deepEqual(progressionsOrganisation(org("Seule", [p("2026-09-01", 90, "A")])), []);
  assert.deepEqual(progressionsOrganisation({ ...exempleville, historique: null }), []);
});

test("dernières progressions : période, plus récentes d'abord, puis le plus grand gain", () => {
  const autre = org("Autre", [p("2026-08-20", 30, "D"), p("2026-09-06", 90, "A")]);
  const liste = dernieresProgressions([exempleville, autre], "2026-09-01T00:00:00Z");
  assert.deepEqual(liste.map((x) => `${x.nom}:${x.avant.note}${x.apres.note}`), ["Autre:DA", "Exempleville:BA"]);
  assert.equal(dernieresProgressions([exempleville], joursAvant("2026-09-27T03:00:00Z", 90)).length, 2);
});

test("échappement XML", () => {
  assert.equal(echapperXml(`L'Haÿ-les-Roses & <Fresnes> "A"`), "L&apos;Haÿ-les-Roses &amp; &lt;Fresnes&gt; &quot;A&quot;");
});
