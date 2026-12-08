// Tests du comparateur de deux organisations.
import assert from "node:assert/strict";
import { test } from "node:test";
import { comparer, differencesPrincipales, phraseSynthese, type IndexComparaison, type LigneComparaison } from "./comparaison.ts";

const index: IndexComparaison = {
  categories: [
    ["hebergement", "Hébergement du site", 25],
    ["messagerie", "Messagerie", 25],
    ["dns", "DNS", 10],
  ],
  organisations: [],
};
const a: LigneComparaison = ["ville-a", "Ville A", "commune", "Gironde", 60, "C", 0, [100, 0, 100]];
const b: LigneComparaison = ["ville-b", "Ville B", "commune", "Gironde", 85, "A", 0, [100, 100, null]];

test("écarts par catégorie, null si une catégorie n'est pas évaluée", () => {
  const resultat = comparer(index, a, b);
  assert.equal(resultat.ecartGlobal, 25);
  assert.deepEqual(
    resultat.categories.map((c) => [c.id, c.a, c.b, c.ecart]),
    [
      ["hebergement", 100, 100, 0],
      ["messagerie", 0, 100, 100],
      ["dns", 100, null, null],
    ],
  );
});

test("phrase de synthèse neutre, dans les deux sens et à égalité", () => {
  assert.equal(phraseSynthese(a, b), "Ville B obtient 25 points de plus que Ville A (85/100 contre 60/100).");
  assert.equal(phraseSynthese(b, a), "Ville B obtient 25 points de plus que Ville A (85/100 contre 60/100).");
  assert.equal(phraseSynthese(a, a), "Ville A et Ville A ont le même score : 60/100.");
  const c: LigneComparaison = ["ville-c", "Ville C", "commune", "Gironde", 61, "C", 0, [100, 0, 100]];
  assert.equal(phraseSynthese(a, c), "Ville C obtient 1 point de plus que Ville A (61/100 contre 60/100).");
});

test("différences principales : écarts non nuls, les plus grands d'abord", () => {
  const { categories } = comparer(index, a, b);
  assert.deepEqual(differencesPrincipales(categories).map((c) => c.id), ["messagerie"]);
});
