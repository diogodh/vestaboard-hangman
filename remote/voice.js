/* Hangman — turning what the speech recogniser heard into a move.
 *
 * Takes the recogniser's alternatives (most likely first) and works out
 * what the player meant, in Portuguese (pt) or English (en):
 *   a letter      "bê", "letra P", "B de Braga" / "bee", "letter P", "B for Bravo"
 *   solve         "a palavra é Portugal" / "the word is Portugal"
 *   new game      "novo jogo países" / "new game countries"
 *   exit          "sair do jogo" / "quit game"
 * Runs in the browser and in Node (for the tests).
 */
(function (root) {
  "use strict";

  function plain(text) {
    return String(text || "")
      .normalize("NFD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[.,!?;:"'()]/g, " ")
      .replace(/\s+/g, " ")
      .trim();
  }

  // Letter names as people say them, already lower-cased and without accents.
  var NAMES = {
    pt: {
      a: "A", ah: "A", b: "B", be: "B", c: "C", ce: "C", "ce cedilhado": "C", "c cedilhado": "C", cedilha: "C",
      d: "D", de: "D", e: "E", eh: "E", f: "F", efe: "F", ef: "F", g: "G", ge: "G", gue: "G",
      h: "H", aga: "H", haga: "H", i: "I", j: "J", jota: "J", k: "K", capa: "K", ka: "K", kapa: "K",
      l: "L", ele: "L", el: "L", m: "M", eme: "M", em: "M", n: "N", ene: "N", o: "O", oh: "O",
      p: "P", pe: "P", q: "Q", que: "Q", r: "R", erre: "R", re: "R", s: "S", esse: "S", es: "S",
      t: "T", te: "T", u: "U", v: "V", ve: "V", w: "W", dablio: "W", dabliu: "W", "duplo ve": "W",
      x: "X", xis: "X", chis: "X", y: "Y", ipsilon: "Y", ipsilone: "Y", "i grego": "Y", z: "Z", ze: "Z"
    },
    en: {
      a: "A", ay: "A", eh: "A", b: "B", be: "B", bee: "B", c: "C", see: "C", sea: "C", cee: "C",
      d: "D", dee: "D", e: "E", ee: "E", f: "F", ef: "F", eff: "F", g: "G", gee: "G", jee: "G",
      h: "H", aitch: "H", haitch: "H", i: "I", eye: "I", aye: "I", j: "J", jay: "J", k: "K", kay: "K",
      l: "L", el: "L", elle: "L", m: "M", em: "M", n: "N", en: "N", o: "O", oh: "O", owe: "O",
      p: "P", pee: "P", pea: "P", q: "Q", queue: "Q", cue: "Q", r: "R", are: "R", ar: "R",
      s: "S", es: "S", ess: "S", t: "T", tee: "T", tea: "T", u: "U", you: "U", v: "V", vee: "V",
      w: "W", "double u": "W", "double you": "W", x: "X", ex: "X", y: "Y", why: "Y", wye: "Y",
      z: "Z", zed: "Z", zee: "Z"
    }
  };

  var RULES = {
    pt: {
      newGame: /\b(?:novo jogo|outro jogo|outra palavra)\b(.*)$/,
      exit: /\b(sair do jogo|terminar o jogo|terminar jogo|acabar o jogo|sair do enforcado)\b/,
      solve: /\b(?:a )?palavra (?:e|sera|deve ser) (.+)$/,
      spelled: /(?:^|\s)([a-z]{1,8}) de ([a-z]{3,})/,
      fillers: /^(e |entao |pode ser |quero |digo )?(a |o )?(letra |letras )/,
      anyTheme: /\b(qualquer|aleatori|tanto faz|surpresa)/
    },
    en: {
      newGame: /\b(?:new game|another game|another word|play again)\b(.*)$/,
      exit: /\b(quit game|quit the game|exit game|exit the game|stop game|stop the game|end game|end the game)\b/,
      solve: /\b(?:the )?(?:word|answer) (?:is|must be|could be) (.+)$/,
      spelled: /(?:^|\s)([a-z]{1,8}) (?:for|as in) ([a-z]{3,})/,
      fillers: /^(um |ok |okay |i say |i guess )?(the )?(letter |letters )/,
      anyTheme: /\b(any|random|surprise|whatever|don t care)\b/
    }
  };

  function lang(code) { return code === "pt" ? "pt" : "en"; }

  function letterFromName(token, code) {
    var table = NAMES[code];
    return token && Object.prototype.hasOwnProperty.call(table, token) ? table[token] : null;
  }

  function matchCategory(rest, categories) {
    var wanted = plain(rest);
    if (!wanted) return null;
    var best = null;
    (categories || []).forEach(function (c) {
      var label = plain(c.label);
      var stem = label.replace(/s$/, "");
      if (wanted.indexOf(stem) !== -1 || label.indexOf(wanted) !== -1) {
        if (!best || label.length > plain(best.label).length) best = c;
      }
    });
    return best ? best.id : null;
  }

  function parseOne(raw, categories, code) {
    var rules = RULES[code];
    var t = plain(raw);
    if (!t) return null;

    var m = t.match(rules.newGame);
    if (m) return { type: "new", category: matchCategory(m[1], categories) };

    if (rules.exit.test(t)) return { type: "exit" };

    m = t.match(rules.solve);
    if (m) return { type: "solve", word: m[1].trim() };

    // Spelling it out: "B de Braga" / "B for Bravo".
    m = t.match(rules.spelled);
    if (m) {
      var spelled = m[2].charAt(0).toUpperCase();
      if (/[A-Z]/.test(spelled)) return { type: "letter", letter: spelled, how: "spelled" };
    }

    t = t.replace(rules.fillers, "").trim();
    var direct = letterFromName(t, code);
    if (direct) return { type: "letter", letter: direct, how: "name" };

    var words = t.split(" ");
    var last = letterFromName(words[words.length - 1], code);
    if (last && words.length <= 3) return { type: "letter", letter: last, how: "last" };
    return null;
  }

  /* Alternatives from the recogniser, most likely first. */
  function interpret(alternatives, categories, code) {
    code = lang(code);
    var list = Array.isArray(alternatives) ? alternatives : [alternatives];
    for (var i = 0; i < list.length; i++) {
      var result = parseOne(list[i], categories, code);
      if (result) {
        result.heard = String(list[i]);
        return result;
      }
    }
    return { type: "unknown", heard: String(list[0] || "") };
  }

  /* While the theme picker is open: "países", "animals", "anything". */
  function interpretCategory(alternatives, categories, code) {
    code = lang(code);
    var list = Array.isArray(alternatives) ? alternatives : [alternatives];
    for (var i = 0; i < list.length; i++) {
      var t = plain(list[i]);
      if (RULES[code].anyTheme.test(t)) return "random";
      var id = matchCategory(t, categories);
      if (id) return id;
    }
    return null;
  }

  var api = { interpret: interpret, interpretCategory: interpretCategory, plain: plain };
  if (typeof module !== "undefined" && module.exports) module.exports = api;
  else root.HangmanVoice = api;
})(this);
