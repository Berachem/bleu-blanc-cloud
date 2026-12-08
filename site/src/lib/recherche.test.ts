// Tests du classement de la recherche instantanée (organisations, territoires, fautes de frappe).
import assert from "node:assert/strict";
import { test } from "node:test";
import {
  distanceEdition,
  pertinence,
  rechercher,
  tolerance,
  type IndexRecherche,
  type LigneOrganisation,
  type LigneTerritoire,
} from "./recherche.ts";

const org = (nom: string, departement = "Gironde", type = "commune"): LigneOrganisation => [
  nom.toLowerCase().replace(/\W+/g, "-"),
  nom,
  departement,
  "A",
  90,
  `${nom.toLowerCase().replace(/\W+/g, "")}.example`,
  0,
  type,
];
const territoire = (nom: string, niveau: "departement" | "region", code: string): LigneTerritoire => [
  `/${niveau}/${code}/`,
  nom,
  niveau,
  code,
  12,
  71,
  "B",
];
const index: IndexRecherche = {
  organisations: [
    org("Paris", "Paris"),
    org("Cormeilles-en-Parisis", "Val-d'Oise"),
    org("Montpellier", "Hérault"),
    org("Montreuil", "Seine-Saint-Denis"),
    org("CHU de Montpellier", "Hérault", "hopital"),
    org("Région Bretagne", "Ille-et-Vilaine", "region"),
    org("Saint-Denis", "Seine-Saint-Denis"),
  ],
  territoires: [
    territoire("Paris", "departement", "75"),
    territoire("Seine-Saint-Denis", "departement", "93"),
    territoire("Corse-du-Sud", "departement", "2A"),
    territoire("Bretagne", "region", "53"),
    territoire("Île-de-France", "region", "11"),
  ],
};
const noms = (saisie: string) => rechercher(index, saisie).map((r) => `${r.genre[0]}:${r.ligne[1]}`);

test("distance d'édition, inversion de lettres comprise", () => {
  assert.equal(distanceEdition("montpelier", "montpellier", 2), 1);
  assert.equal(distanceEdition("pairs", "paris", 2), 1);
  assert.equal(distanceEdition("abc", "abc", 1), 0);
  assert.equal(distanceEdition("lyon", "marseille", 2), 3);
});

test("tolérance selon la longueur de la saisie", () => {
  assert.equal(tolerance(3), 0);
  assert.equal(tolerance(4), 1);
  assert.equal(tolerance(8), 2);
});

test("pertinence : exact, début, mot, approchant", () => {
  assert.equal(pertinence("Paris", "paris"), 0);
  assert.equal(pertinence("Montpellier", "montp"), 1);
  assert.equal(pertinence("CHU de Montpellier", "montpellier"), 2);
  assert.ok(pertinence("Montpellier", "montpelier") >= 6 && pertinence("Montpellier", "montpelier") < 7);
  assert.equal(pertinence("Montpellier", "lyon"), 99);
});

test("la ville avant le département du même nom, puis les autres", () => {
  assert.deepEqual(noms("paris").slice(0, 3), ["o:Paris", "t:Paris", "o:Cormeilles-en-Parisis"]);
});

test("territoires trouvés par leur nom, sans accents, ou par leur numéro", () => {
  assert.deepEqual(noms("ile de france"), ["t:Île-de-France"]);
  assert.ok(noms("seine-saint").includes("t:Seine-Saint-Denis"));
  assert.deepEqual(noms("93"), ["t:Seine-Saint-Denis"]);
  assert.deepEqual(noms("2a"), ["t:Corse-du-Sud"]);
  assert.deepEqual(noms("bretagne"), ["t:Bretagne", "o:Région Bretagne"]);
});

test("fautes de frappe tolérées quand rien ne correspond exactement", () => {
  assert.deepEqual(noms("montpelier"), ["o:Montpellier", "o:CHU de Montpellier"]);
  assert.ok(rechercher(index, "montpelier").every((r) => r.approchant));
  assert.equal(noms("pairs")[0], "o:Paris");
  assert.ok(noms("pairs").includes("t:Paris"));
  assert.deepEqual(noms("britagne"), ["t:Bretagne", "o:Région Bretagne"]);
});

test("pas de noms approchants quand une correspondance exacte existe", () => {
  assert.ok(rechercher(index, "montreuil").every((r) => !r.approchant));
  assert.deepEqual(noms("montreuil"), ["o:Montreuil"]);
});

test("saisie trop courte ou introuvable", () => {
  assert.deepEqual(noms("p"), []);
  assert.deepEqual(noms("xyz"), []);
  assert.deepEqual(noms("lyonnais"), []);
});

test("au plus 8 résultats, dont 3 territoires", () => {
  const grand: IndexRecherche = {
    organisations: Array.from({ length: 20 }, (_, i) => org(`Saint-Exemple ${i}`)),
    territoires: Array.from({ length: 6 }, (_, i) => territoire(`Saint-Territoire ${i}`, "departement", `${i}`)),
  };
  const resultats = rechercher(grand, "saint");
  assert.equal(resultats.length, 8);
  assert.ok(resultats.filter((r) => r.genre === "territoire").length <= 3);
});
