# Hangman Plugin

Hangman on your board, played by voice from your phone, in English or Portuguese.

![Hangman Display](./docs/board-display.png)

**→ [Setup Guide](./docs/SETUP.md)**

## Overview

The plugin is the referee: it picks a secret word from a theme, keeps track of the guessed letters and lives, and puts the game on the board through a trigger, on top of the normal schedule. The remote is a web page (the `remote/` folder, published with GitHub Pages) that listens for letters, draws the hangman stroke by stroke and sends moves to FiestaBoard's `/v1` API. The secret word never leaves the server while a game is running.

Each game has a language, `en` or `pt`. It picks the word list, the words the board itself shows (`YOU WIN` / `GANHASTE`) and the language the phone listens in. The phone chooses it when starting a game; the **Default language** setting covers games started without one.

### Layout on a Vestaboard Note (15 × 3)

| Row | Shows |
|---|---|
| 1 | The theme, centred. When the game ends: `YOU WIN` between green tiles or `GAME OVER` between red tiles (`GANHASTE` / `PERDESTE` in Portuguese) |
| 2 | The word: one white tile per hidden letter, black gaps for spaces, hyphens shown. When the game ends, the whole word |
| 3 | One tile per life. A wrong letter takes the place of a `❤` from the left; a wrong word turns the last `❤` into a red tile |

The last move always lands first: the finished word stays up for about 5 seconds under its theme, and only then does row 1 turn into the result.

A mistake turns a single tile of row 3, so the letter and the lost life land together. A number counting down needs almost a full turn of its flaps. If you prefer it anyway, set **Show lives as** to Number.

The board has no accents or Ç, so words are shown without them (AÇORES → ACORES) and guessing C reveals Ç. On a Flagship (22 × 6) the three rows go on rows 2, 4 and 6.

### How a move reaches the board

1. The phone sends the move to `POST /v1/plugins/vestaboard_hangman/receive` (`{"action": "guess", "letter": "A"}`).
2. The plugin updates the game, saves it to `hangman_state.json` in FiestaBoard's data folder and re-fires its trigger `vestaboard_hangman-<game id>` with the new lines.
3. The phone reads the public state from `GET /v1/plugins/vestaboard_hangman/data` and calls `POST /v1/boards/{board}/restore`, which runs the send pass now instead of waiting for the next cycle.
4. The Vestaboard Cloud API takes one update every 15 seconds. The phone waits for the window and sends the latest state; FiestaBoard's own cycle also picks it up.

Actions accepted by `receive`: `new_game` (with `category`, or `random`, and optionally `language`), `guess` (`letter`), `solve` (`word`; a wrong guess costs a life), `exit` (takes the game off the board) and `ping`.

### The drawing

Every game has 9 lives. Each mistake adds a stroke to the classic drawing (ground, post, beam, rope, head, body, two arms, two legs), and the fifth adds two, so the ninth completes it (`drawing_step` runs from 0 to 10).

## Template Variables

### Game

| Variable | Example | Description |
|---|---|---|
| `{{vestaboard_hangman.theme}}` | `COUNTRIES` | Theme of the word in play |
| `{{vestaboard_hangman.masked}}` | `P _ _ T _ _ _ L` | The word with hidden letters as `_` |
| `{{vestaboard_hangman.wrong_letters}}` | `ESI` | Wrong letters guessed so far |
| `{{vestaboard_hangman.lives}}` | `6` | Lives left |
| `{{vestaboard_hangman.status}}` | `playing` | `idle`, `playing`, `won` or `lost` |
| `{{vestaboard_hangman.language}}` | `en` | Language of the game in play |

## Example Templates

The plugin draws the board by itself through its trigger. The variables are there if you want a page of your own:

```text
{{vestaboard_hangman.theme}}
{{vestaboard_hangman.masked}}
{{vestaboard_hangman.wrong_letters}} ❤{{vestaboard_hangman.lives}}
```

## Configuration

| Setting | Default | Description |
|---|---|---|
| Default language (`language`) | `en` | Language for games started without one: `en` or `pt` |
| Show lives as (`lives_display`) | `hearts` | `hearts`, or `number` for a counter in the corner |
| Minutes on the board without moves (`board_minutes`) | `480` | After this long without a move, the board goes back to its schedule |
| Your own themes (`custom_words`) | empty | One theme per line: `Theme: word, word`. Up to 15 characters per word. Offered in both languages |
| Trigger page (`trigger_page_id`) | empty | Leave empty: the plugin draws the board itself |

## Features

- 12 themes in English (countries, capitals, cities, animals, fruit, food, jobs, sports, instruments, colours, movies, human body) and 12 in European Portuguese, plus your own
- An Art theme (Arte in Portuguese) whose word is always ORIGAMI, for demos. Random never picks a theme with a single word
- Language chosen per game from the phone
- No repeated words until a theme runs out
- The remote shows a live copy of the board, flap by flap: the game while one is on, or whatever the board is showing otherwise
- Voice remote that understands letter names (“bee”, “aitch” / «bê», «agá»), “letter P”, spelling out (“B for Bravo” / «B de Braga»), “the word is…”, “new game animals” and “quit game”
- Sends each letter as soon as it understands it and says which one it was (the voice can be turned off), with an on-screen keyboard as a fallback
- The result stays on the board until a new game starts or someone takes it off
- A game in progress survives a FiestaBoard restart and goes back on the board
- Respects the Vestaboard Cloud API limit of one update every 15 seconds

### Development

- Plugin tests (they run against FiestaBoard's real `src`): `python scripts/run_plugin_tests.py --plugin=vestaboard_hangman` in a FiestaBoard checkout, or `PYTHONPATH=/path/to/FiestaBoard pytest tests` in this folder.
- The remote uses the Archivo typeface (SIL Open Font License, `remote/archivo-LICENSE.txt`).
- Speech interpretation tests: `node remote/voice.test.js`.

## Author

Diogo
