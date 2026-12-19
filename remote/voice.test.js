// Speech interpreter tests. Run with: node remote/voice.test.js
const assert = require("assert");
const { interpret, interpretCategory } = require("./voice.js");

const ptCats = [
  { id: "random", label: "Aleatório" }, { id: "paises", label: "Países" },
  { id: "cidades_pt", label: "Cidades PT" }, { id: "animais", label: "Animais" },
];
const enCats = [
  { id: "random", label: "Random" }, { id: "countries", label: "Countries" },
  { id: "cities", label: "Cities" }, { id: "animals", label: "Animals" }, { id: "human_body", label: "Human body" },
];

const cases = [
  // Portuguese
  ["pt", ["A"], { type: "letter", letter: "A" }],
  ["pt", ["á"], { type: "letter", letter: "A" }],
  ["pt", ["bê"], { type: "letter", letter: "B" }],
  ["pt", ["Letra P"], { type: "letter", letter: "P" }],
  ["pt", ["a letra erre"], { type: "letter", letter: "R" }],
  ["pt", ["B de Braga"], { type: "letter", letter: "B" }],
  ["pt", ["letra T de Tomar"], { type: "letter", letter: "T" }],
  ["pt", ["xis"], { type: "letter", letter: "X" }],
  ["pt", ["cê cedilhado"], { type: "letter", letter: "C" }],
  ["pt", ["agá"], { type: "letter", letter: "H" }],
  ["pt", ["ípsilon"], { type: "letter", letter: "Y" }],
  ["pt", ["duplo vê"], { type: "letter", letter: "W" }],
  ["pt", ["é"], { type: "letter", letter: "E" }],
  ["pt", ["blá blá blá", "eme"], { type: "letter", letter: "M" }],
  ["pt", ["novo jogo"], { type: "new", category: null }],
  ["pt", ["Novo jogo países"], { type: "new", category: "paises" }],
  ["pt", ["outro jogo cidades"], { type: "new", category: "cidades_pt" }],
  ["pt", ["a palavra é Portugal"], { type: "solve", word: "portugal" }],
  ["pt", ["sair do jogo"], { type: "exit" }],
  ["pt", ["olá bom dia como estás"], { type: "unknown" }],
  // English
  ["en", ["bee"], { type: "letter", letter: "B" }],
  ["en", ["letter P"], { type: "letter", letter: "P" }],
  ["en", ["the letter aitch"], { type: "letter", letter: "H" }],
  ["en", ["B for Bravo"], { type: "letter", letter: "B" }],
  ["en", ["T as in Tango"], { type: "letter", letter: "T" }],
  ["en", ["double u"], { type: "letter", letter: "W" }],
  ["en", ["why"], { type: "letter", letter: "Y" }],
  ["en", ["zed"], { type: "letter", letter: "Z" }],
  ["en", ["queue"], { type: "letter", letter: "Q" }],
  ["en", ["Are"], { type: "letter", letter: "R" }],
  ["en", ["new game"], { type: "new", category: null }],
  ["en", ["new game animals"], { type: "new", category: "animals" }],
  ["en", ["play again cities"], { type: "new", category: "cities" }],
  ["en", ["the word is Portugal"], { type: "solve", word: "portugal" }],
  ["en", ["quit game"], { type: "exit" }],
  ["en", ["what a lovely morning today"], { type: "unknown" }],
  // The same sound means different letters in each language
  ["pt", ["e"], { type: "letter", letter: "E" }],
  ["en", ["e"], { type: "letter", letter: "E" }],
  ["pt", ["i"], { type: "letter", letter: "I" }],
];

let failed = 0;
for (const [lang, alts, expected] of cases) {
  const got = interpret(alts, lang === "pt" ? ptCats : enCats, lang);
  try {
    for (const key of Object.keys(expected)) assert.deepStrictEqual(got[key], expected[key], key);
  } catch (e) {
    failed++;
    console.error("FAIL", lang, JSON.stringify(alts), "→", JSON.stringify(got), "expected", JSON.stringify(expected));
  }
}

const catCases = [
  ["pt", ["países"], "paises"], ["pt", ["tanto faz"], "random"], ["pt", ["batatas"], null],
  ["en", ["animals please"], "animals"], ["en", ["human body"], "human_body"], ["en", ["surprise me"], "random"],
  ["en", ["potatoes"], null],
];
for (const [lang, alts, expected] of catCases) {
  const got = interpretCategory(alts, lang === "pt" ? ptCats : enCats, lang);
  if (got !== expected) { failed++; console.error("FAIL theme", lang, alts, "→", got, "expected", expected); }
}

const total = cases.length + catCases.length;
console.log(`${total - failed}/${total} cases pass`);
process.exit(failed ? 1 : 0);
