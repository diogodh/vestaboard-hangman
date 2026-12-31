# Hangman Setup Guide

How to install Hangman on FiestaBoard and play it from your phone.

## Overview

The plugin puts a game of hangman on your board and your phone becomes the remote: say a letter and the board reveals it or crosses it out, while the phone draws the hangman. Games can be played in English or Portuguese.

**Prerequisites**

- FiestaBoard 10 or later, reachable over HTTPS from your phone
- A FiestaBoard API token (Settings → AI)
- An Android phone with Chrome for voice (speech recognition runs in Chrome and needs an internet connection). In other browsers the on-screen keyboard still works.

## Quick Setup

1. **Publish the remote.** In the GitHub repository: Settings → Pages → Source: **GitHub Actions**. The included workflow publishes the `remote/` folder to `https://<your-username>.github.io/vestaboard-hangman/`. The page holds no secrets, so it can be public.
2. **Enable the plugin.** In FiestaBoard: Integrations → **Add from Git** → the repository URL. Turn on **Hangman**. Leave **Trigger page** empty. Optionally set **Default language**.
3. **Get a token.** Settings → AI → API token. Copy it (if an older token was ever shared, rotate it first).
4. **Set up the phone.** Open the page from step 1 in Chrome. The first time, the settings sheet opens:
   - FiestaBoard address: `https://fiestaboard.example.com` (no `/api` at the end)
   - API token: the one from step 3
   - Board: `primary`
   - Seconds between board updates: `15` with the Vestaboard Cloud API, `0` with the Local API
   - Language: the one you'll usually play in
   - Tap **Test connection**, then **Save**.
5. **Add it to your home screen (optional).** Chrome menu → Add to home screen.
6. **Play.** New game → pick the language and a theme → tap the microphone and say a letter. To take the game off the board and go back to the normal schedule: **Take off board**.

## Template Variables

| Variable | Example | Description |
|---|---|---|
| `{{vestaboard_hangman.theme}}` | `COUNTRIES` | Theme of the word in play |
| `{{vestaboard_hangman.masked}}` | `P _ _ T _ _ _ L` | The word with hidden letters as `_` |
| `{{vestaboard_hangman.wrong_letters}}` | `ESI` | Wrong letters guessed so far |
| `{{vestaboard_hangman.lives}}` | `7` | Lives left |
| `{{vestaboard_hangman.status}}` | `playing` | `idle`, `playing`, `won` or `lost` |
| `{{vestaboard_hangman.language}}` | `en` | Language of the game in play |

## Configuration Reference

| Setting | Type | Default | Description |
|---|---|---|---|
| Default language | `en` / `pt` | `en` | Language for games started without one. The phone picks one for each game it starts |
| Lives | number (3–10) | `10` | Mistakes allowed. With 10, each mistake is one stroke of the drawing |
| Show lives as | `hearts` / `number` | `hearts` | Hearts: a wrong letter takes the place of a heart. Number: a counter in the corner, a few seconds slower to turn |
| Minutes on the board without moves | number (5–1440) | `480` | After this long without a move, the board goes back to its schedule |
| Your own themes | text | empty | One theme per line: `Bands: Queen, Abba, Blur`. Up to 15 characters per word, spaces included. Letters, spaces and hyphens only. Offered in both languages |
| Trigger page | page | empty | Leave empty: the plugin draws the board itself |

The plugin uses no environment variables.

### What you can say

| English | Portuguese | What happens |
|---|---|---|
| “bee”, “letter P”, “aitch”, “zed” | «bê», «letra P», «agá», «xis» | Guesses that letter |
| “B for Bravo”, “P as in Papa” | «B de Braga», «P de Porto» | Guesses the first letter of the word (handy when B/D/P/T get mixed up) |
| “the word is Portugal” | «a palavra é Portugal» | Guesses the whole word (a wrong guess costs a life) |
| “new game”, “new game animals” | «novo jogo», «novo jogo países» | Starts a game (without a theme, opens the theme picker) |
| “quit game” | «sair do jogo» | Takes the game off the board |

The phone listens in the language of the game in play.

## Troubleshooting

- **“The token was refused.”** The token in Settings → AI changed or was rotated. Copy the current one into the phone's settings.
- **“The Hangman plugin isn't installed on that FiestaBoard.”** Check that the plugin shows up and is on in Integrations.
- **“Can't reach FiestaBoard.”** Check the address (with `https://`, without `/api`). The page only talks to HTTPS addresses.
- **“Board is paused.”** FiestaBoard writes nothing to a paused board. Open Displays and tap **Resume**.
- **The board is slow to change.** The Vestaboard Cloud API takes one update every 15 seconds. The phone shows a countdown and sends the latest move by itself.
- **The game doesn't show on the board.** If you changed page by hand in FiestaBoard, FiestaBoard respects that and won't show that game again. Start a new game to put it back.
- **The microphone does nothing.** Open the page in Chrome and allow the microphone for the site. Speech recognition needs an internet connection.
- **It hears the wrong letter.** Letters are sent without asking first, so spell out the ones that sound alike (“D for Delta” / «D de Dado»).
