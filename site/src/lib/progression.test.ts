// Tests de la marge de progression (simulation du passage d'une catégorie au niveau A).
import assert from "node:assert/strict";
import { test } from "node:test";
import { margeProgression, type CategorieScore } from "./progression.ts";

const c = (categorie: string, score: number | null, perdus: number, evaluable = true): CategorieScore => ({
  categorie,
  evaluable,
  score,
  points_perdus_global: perdus,
});

// Fiche de démonstration « Fictif-sur-Mer » : 26/100
const fictif = [
  c("hebergement", 0, 25),
  c("messagerie", 0, 25),
  c("dns", 0, 10),
  c("suites_saas", 75, 3.75),
  c("services_tiers", 100, 0),
  c("mesure_audience", 0, 10),
];

test("score actuel recalculé comme le scanner", () => {
  assert.equal(margeProgression(fictif).scoreActuel, 26);
});

test("pistes triées par gain, avec le score et la note après", () => {
  const { pistes } = margeProgression(fictif);
  assert.deepEqual(
    pistes.map((p) => [p.categorie, p.gain, p.scoreApres, p.noteApres]),
    [
      ["hebergement", 25, 51, "C"],
      ["messagerie", 25, 51, "C"],
      ["dns", 10, 36, "D"],
      ["mesure_audience", 10, 36, "D"],
      ["suites_saas", 4, 30, "D"],
    ],
  );
});

test("cumul : le plus petit nombre de pistes pour atteindre la note A", () => {
  // 26 + 25 + 25 + 10 + 10 = 96 → A avec 4 pistes (86 avec 3 : déjà A)
  assert.deepEqual(margeProgression(fictif).cumul, { nombre: 3, scoreApres: 86, noteApres: "A" });
});

test("note A hors de portée : cumul de toutes les pistes", () => {
  const detail = [c("hebergement", 0, 25), c("messagerie", 0, 25), c("dns", 100, 0)];
  // 50 + 25 = 75 (B), 50 + 50 = 100
  assert.deepEqual(margeProgression([...detail, c("autre", 0, 0)]).cumul, { nombre: 2, scoreApres: 100, noteApres: "A" });
  const loin = [c("a", 0, 10), c("b", 0, 10), c("c", 0, 40, false)];
  // Les catégories non évaluées ne comptent pas : 80 → 90 → 100
  assert.equal(margeProgression(loin).scoreActuel, 80);
});

test("une seule piste suffit : pas de cumul", () => {
  const detail = [c("hebergement", 70, 7.5), c("messagerie", 100, 0), c("dns", 70, 3)];
  const marge = margeProgression(detail);
  assert.equal(marge.scoreActuel, 90);
  assert.equal(marge.cumul, null);
  const unique = margeProgression([c("hebergement", 0, 25), c("dns", 100, 0)]);
  assert.equal(unique.pistes.length, 1);
  assert.equal(unique.cumul, null);
});

test("aucune piste sous un point, ni pour une fiche déjà à 100", () => {
  assert.deepEqual(margeProgression([c("dns", 95, 0.5), c("messagerie", 100, 0)]).pistes, []);
  assert.deepEqual(margeProgression([c("dns", 100, 0)]), { scoreActuel: 100, pistes: [], cumul: null });
});
