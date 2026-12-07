// Tests des statistiques agrégées (dossiers par type, pages des territoires).
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  formaterPart,
  meilleursScores,
  noteDepuisScore,
  rapport,
  resumer,
  resumerParType,
  slugTerritoire,
  type EntreeStatistique,
} from "./statistiques.ts";

const e = (nom: string, type: string, score: number, note: string, provisoire = false): EntreeStatistique => ({
  slug: slugTerritoire(nom),
  nom,
  type,
  score,
  note,
  note_provisoire: provisoire,
});

const jeu: EntreeStatistique[] = [
  e("CHU Alpha", "hopital", 100, "A"),
  e("CHU Bêta", "hopital", 95, "A", true),
  e("CHU Gamma", "hopital", 40, "D"),
  e("CHU Delta", "hopital", 20, "E"),
  e("Ville Une", "commune", 90, "A"),
  e("Ville Deux", "commune", 72, "B"),
  e("Ville Trois", "commune", 60, "C"),
  e("Ville Quatre", "commune", 35, "D"),
];

test("seuils des notes identiques à la méthodologie", () => {
  assert.equal(noteDepuisScore(85), "A");
  assert.equal(noteDepuisScore(84.9), "B");
  assert.equal(noteDepuisScore(70), "B");
  assert.equal(noteDepuisScore(50), "C");
  assert.equal(noteDepuisScore(30), "D");
  assert.equal(noteDepuisScore(29.9), "E");
});

test("résumé : moyenne, répartition et parts", () => {
  const r = resumer(jeu.filter((x) => x.type === "hopital"));
  assert.equal(r.nombre, 4);
  assert.equal(r.moyenne, 63.75);
  assert.equal(r.noteMoyenne, "C");
  assert.deepEqual(r.repartition, { A: 2, B: 0, C: 0, D: 1, E: 1 });
  assert.equal(r.partA, 50);
  assert.equal(r.partDE, 50);
});

test("résumé vide : aucune division par zéro", () => {
  const r = resumer([]);
  assert.equal(r.nombre, 0);
  assert.equal(r.moyenne, null);
  assert.equal(r.noteMoyenne, null);
  assert.equal(r.partA, 0);
  assert.equal(r.partDE, 0);
});

test("résumé par type : ordre respecté, types absents ignorés", () => {
  const lignes = resumerParType(jeu, ["commune", "region", "hopital"]);
  assert.deepEqual(lignes.map((l) => l.type), ["commune", "hopital"]);
  assert.equal(lignes[0].nombre, 4);
  assert.equal(lignes[0].partDE, 25);
});

test("meilleurs scores : note A confirmée seulement, jamais les moins bien notés", () => {
  const meilleurs = meilleursScores(jeu, 5);
  assert.deepEqual(meilleurs.map((m) => m.nom), ["CHU Alpha", "Ville Une"]);
  assert.ok(meilleurs.every((m) => m.note === "A" && !m.note_provisoire));
  assert.equal(meilleursScores(jeu, 1).length, 1);
});

test("rapport entre deux parts", () => {
  assert.equal(rapport(18, 6), 3);
  assert.equal(rapport(18, 0), null);
  assert.equal(rapport(0, 6), null);
});

test("adresse lisible des territoires", () => {
  assert.equal(slugTerritoire("Île-de-France"), "ile-de-france");
  assert.equal(slugTerritoire("Provence-Alpes-Côte d'Azur"), "provence-alpes-cote-d-azur");
  assert.equal(slugTerritoire("  La Réunion "), "la-reunion");
});

test("pourcentages affichés à la française", () => {
  assert.equal(formaterPart(18.18), "18 %");
  assert.equal(formaterPart(5.89), "5,9 %");
  assert.equal(formaterPart(0), "0 %");
  assert.equal(formaterPart(100), "100 %");
});
