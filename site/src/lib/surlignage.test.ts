// Tests du surlignage des lettres tapées dans la recherche.
import assert from "node:assert/strict";
import { test } from "node:test";
import { passageTrouve } from "./surlignage.ts";

const surligner = (texte: string, requete: string) => {
  const passage = passageTrouve(texte, requete);
  return passage ? `${texte.slice(0, passage[0])}[${texte.slice(...passage)}]${texte.slice(passage[1])}` : texte;
};

test("début du nom, sans tenir compte des majuscules", () => {
  assert.equal(surligner("Paris", "par"), "[Par]is");
  assert.equal(surligner("Paris", "PARIS"), "[Paris]");
});

test("début d'un mot préféré à une occurrence au milieu d'un mot", () => {
  assert.equal(surligner("Cormeilles-en-Parisis", "paris"), "Cormeilles-en-[Paris]is");
  assert.equal(surligner("Comparaison de Paris", "par"), "Comparaison de [Par]is");
});

test("occurrence au milieu d'un mot si aucun mot ne commence par la saisie", () => {
  assert.equal(surligner("Comparaison", "par"), "Com[par]aison");
});

test("accents ignorés, texte d'origine conservé", () => {
  assert.equal(surligner("Université de Besançon", "besanc"), "Université de [Besanç]on");
  assert.equal(surligner("Île-de-France", "ile"), "[Île]-de-France");
  assert.equal(surligner("Évry-Courcouronnes", "évry"), "[Évry]-Courcouronnes");
});

test("absent ou saisie vide : rien à surligner", () => {
  assert.equal(passageTrouve("Paris", "lyon"), null);
  assert.equal(passageTrouve("Paris", "  "), null);
});
