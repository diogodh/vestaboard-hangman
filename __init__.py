"""Hangman plugin for FiestaBoard, playable in Portuguese or English.

A game of hangman played on the board and driven from a phone. The plugin is
the referee: it owns the secret word, the guessed letters and the lives. The
phone page in ``remote/`` sends moves to
``POST /v1/plugins/vestaboard_hangman/receive`` and reads the public state
back from ``GET /v1/plugins/vestaboard_hangman/data`` -- the secret word never
leaves the server while a game is running.

The board shows the game through a trigger: every state change re-fires a
trigger carrying the formatted lines, so the game sits on top of the normal
schedule until the player takes it off the board (or nobody plays for
``board_minutes``).

Each game has a language (``pt`` or ``en``) that picks the word list and the
board's own words (YOU WIN / GANHASTE ...). The phone uses the same language
for speech recognition.

Board layout on a Vestaboard Note (15 x 3):

    row 1  theme, centred                       COUNTRIES
    row 2  one white tile per hidden letter      P..T...L   (. = white tile)
    row 3  one tile per life; a wrong letter       ESI♥♥♥♥♥♥
           takes the place of a heart

A mistake changes a single tile of row 3. Flaps only turn one way, so a
number counting down (7 to 6) needs almost a full turn and lands seconds
after the wrong letter does.
"""

from __future__ import annotations

import json
import logging
import random
import threading
import time
import unicodedata
import uuid
from pathlib import Path
from typing import Any

from src.plugins.base import PluginBase, PluginResult, TriggerResult

logger = logging.getLogger(__name__)

PLUGIN_ID = "vestaboard_hangman"
PLUGIN_DIR = Path(__file__).parent
WORD_FILES = {"pt": PLUGIN_DIR / "words_pt.json", "en": PLUGIN_DIR / "words_en.json"}
LANGUAGES = tuple(WORD_FILES)
DEFAULT_LANGUAGE = "en"
STATE_FILENAME = "hangman_state.json"

WHITE_TILE = "{69}"
GREEN_TILE = "{66}"
RED_TILE = "{63}"
HEART = "❤"  # flap code 62: a heart on every Vestaboard Note

LIVES = 9  # an odd number, so the row of hearts is centred on 15 tiles
LIVES_AS_HEARTS = "hearts"
LIVES_AS_NUMBER = "number"
DEFAULT_BOARD_MINUTES = 480
DEFAULT_COLS = 15
DEFAULT_ROWS = 3
RANDOM_CATEGORY = "random"
HISTORY_SIZE = 150
CUSTOM_PREFIX = "custom_"

STATUS_IDLE = "idle"
STATUS_PLAYING = "playing"
STATUS_WON = "won"
STATUS_LOST = "lost"

# The board shows the last move before the result. The phone asks for the
# result once that move has landed; if it never does, show it after this long.
RESULT_FALLBACK_SECONDS = 30

# The phone draws the classic 10-stroke hangman. With 9 lives the fifth
# mistake draws two strokes, so the last one always completes it.
DRAWING_STEPS = 10

# What the board itself says, per language. Every entry fits 15 tiles.
BOARD_TEXT = {
    "pt": {"title": "ENFORCADO", "prompt": "NOVO JOGO?", "won": "GANHASTE", "lost": "PERDESTE", "random": "Aleatório"},
    "en": {"title": "HANGMAN", "prompt": "NEW GAME?", "won": "YOU WIN", "lost": "GAME OVER", "random": "Random"},
}


# ── Text helpers (pure, unit-tested) ─────────────────────────────────────────


def normalize(text: str) -> str:
    """Upper-case and strip accents: 'Açores' -> 'ACORES'. The board has no accents."""
    decomposed = unicodedata.normalize("NFD", text or "")
    stripped = "".join(c for c in decomposed if unicodedata.category(c) != "Mn")
    return " ".join(stripped.upper().split())


def is_playable(word: str, max_len: int) -> bool:
    """A word fits the board: letters, single spaces and hyphens only, max_len tiles."""
    norm = normalize(word)
    if not norm or len(norm) > max_len:
        return False
    if not any("A" <= c <= "Z" for c in norm):
        return False
    return all(("A" <= c <= "Z") or c in " -" for c in norm)


def letters_only(text: str) -> str:
    """Normalized letters with spaces and hyphens removed, for whole-word guesses."""
    return "".join(c for c in normalize(text) if "A" <= c <= "Z")


def slugify(label: str) -> str:
    norm = normalize(label).lower()
    return "".join(c if c.isalnum() else "_" for c in norm).strip("_") or "theme"


def parse_custom_words(raw: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
    """Parse the settings textarea: one theme per line, 'Theme: word, word, ...'."""
    themes: dict[str, dict[str, Any]] = {}
    errors: list[str] = []
    for number, line in enumerate((raw or "").splitlines(), start=1):
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        if ":" not in line:
            errors.append(f"Line {number}: missing ':' between the theme and its words")
            continue
        label, words_part = line.split(":", 1)
        label = label.strip()
        words = [w.strip() for w in words_part.split(",") if w.strip()]
        if not label or not words:
            errors.append(f"Line {number}: the theme or its words are missing")
            continue
        themes[CUSTOM_PREFIX + slugify(label)] = {"label": label, "words": words}
    return themes, errors


def center_tokens(tokens: list[str], cols: int) -> str:
    """Centre a list of tiles (each token is exactly one tile) in a row."""
    tokens = tokens[:cols]
    left = (cols - len(tokens)) // 2
    return " " * left + "".join(tokens)


def text_tokens(text: str) -> list[str]:
    return list(normalize(text))


def load_word_lists() -> dict[str, dict[str, dict[str, Any]]]:
    lists: dict[str, dict[str, dict[str, Any]]] = {}
    for lang, path in WORD_FILES.items():
        try:
            with open(path, encoding="utf-8") as f:
                lists[lang] = json.load(f)
        except (OSError, ValueError):
            logger.exception("Hangman: could not read %s", path)
            lists[lang] = {}
    return lists


# ── Plugin ───────────────────────────────────────────────────────────────────


class HangmanPlugin(PluginBase):
    """Hangman, refereed on the server, played from a phone."""

    def __init__(self, manifest: dict[str, Any]):
        super().__init__(manifest)
        self._lock = threading.RLock()
        self._word_lists = load_word_lists()
        self._state: dict[str, Any] = self._blank_state()
        self._cols = DEFAULT_COLS
        self._rows = DEFAULT_ROWS
        self._pending_refire = False
        self._load_state()

    @property
    def plugin_id(self) -> str:
        return PLUGIN_ID

    # ── settings ──

    @property
    def lives_display(self) -> str:
        return LIVES_AS_NUMBER if self.config.get("lives_display") == LIVES_AS_NUMBER else LIVES_AS_HEARTS

    @property
    def board_minutes(self) -> int:
        value = self.config.get("board_minutes", DEFAULT_BOARD_MINUTES)
        try:
            return max(5, min(1440, int(value)))
        except (TypeError, ValueError):
            return DEFAULT_BOARD_MINUTES

    @property
    def default_language(self) -> str:
        lang = self.config.get("language", DEFAULT_LANGUAGE)
        return lang if lang in LANGUAGES else DEFAULT_LANGUAGE

    def validate_config(self, config: dict[str, Any]) -> list[str]:
        errors: list[str] = []
        minutes = config.get("board_minutes", DEFAULT_BOARD_MINUTES)
        if not isinstance(minutes, int) or not 5 <= minutes <= 1440:
            errors.append("Minutes on the board must be from 5 to 1440")
        if config.get("language", DEFAULT_LANGUAGE) not in LANGUAGES:
            errors.append(f"Language must be one of: {', '.join(LANGUAGES)}")
        _, custom_errors = parse_custom_words(config.get("custom_words", ""))
        errors.extend(custom_errors)
        return errors

    # ── word lists ──

    def categories(self, language: str) -> dict[str, dict[str, Any]]:
        """One language's built-in themes plus the custom ones, keeping only words that fit."""
        custom, _ = parse_custom_words(self.config.get("custom_words", ""))
        merged: dict[str, dict[str, Any]] = {}
        for cat_id, cat in {**self._word_lists.get(language, {}), **custom}.items():
            words = [w for w in cat.get("words", []) if is_playable(w, self._cols)]
            if words:
                merged[cat_id] = {"label": cat.get("label", cat_id), "words": words}
        return merged

    def category_menu(self, language: str) -> list[dict[str, str]]:
        random_label = BOARD_TEXT[language]["random"]
        return [{"id": RANDOM_CATEGORY, "label": random_label}] + [
            {"id": cid, "label": c["label"]} for cid, c in self.categories(language).items()
        ]

    def _pick_word(self, category_id: str | None, language: str) -> tuple[str, str, str]:
        cats = self.categories(language)
        if not cats:
            raise ValueError("No themes with playable words")
        if not category_id or category_id == RANDOM_CATEGORY:
            # A theme with a single word is only played when asked for.
            varied = [cid for cid, cat in cats.items() if len(cat["words"]) > 1]
            category_id = random.choice(varied or list(cats))
        if category_id not in cats:
            raise ValueError(f"Unknown theme: {category_id}")
        cat = cats[category_id]
        history = set(self._state.get("history", []))
        fresh = [w for w in cat["words"] if normalize(w) not in history]
        word = random.choice(fresh or cat["words"])
        return category_id, cat["label"], word

    # ── state ──

    @staticmethod
    def _blank_state() -> dict[str, Any]:
        return {
            "game_id": "",
            "status": STATUS_IDLE,
            "language": DEFAULT_LANGUAGE,
            "category_id": "",
            "category_label": "",
            "word": "",
            "guessed": [],
            "wrong": [],
            "wrong_words": 0,
            "max_lives": LIVES,
            "history": [],
            "event": {"seq": 0, "type": "none"},
            "on_board": False,
            "result_pending": False,
            "updated_at": 0.0,
        }

    @staticmethod
    def _state_path() -> Path:
        try:
            from src.paths import get_data_dir

            return Path(get_data_dir()) / STATE_FILENAME
        except Exception:  # noqa: BLE001 - fall back when running outside FiestaBoard
            return PLUGIN_DIR / STATE_FILENAME

    def _load_state(self) -> None:
        path = self._state_path()
        try:
            with open(path, encoding="utf-8") as f:
                loaded = json.load(f)
        except (OSError, ValueError):
            return
        if not isinstance(loaded, dict):
            return
        state = self._blank_state()
        state.update({k: loaded[k] for k in state if k in loaded})
        if state["language"] not in LANGUAGES:
            state["language"] = DEFAULT_LANGUAGE
        self._state = state
        # A game that was on the board before a restart goes back on it.
        self._pending_refire = bool(state["on_board"]) and state["status"] != STATUS_IDLE

    def _save_state(self) -> None:
        path = self._state_path()
        tmp = path.with_suffix(".tmp")
        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self._state, f, ensure_ascii=False)
            tmp.replace(path)
        except OSError:
            logger.exception("Hangman: could not save state to %s", path)

    def _bump_event(self, event_type: str, **extra: Any) -> None:
        seq = int(self._state.get("event", {}).get("seq", 0)) + 1
        self._state["event"] = {"seq": seq, "type": event_type, **extra}
        self._state["updated_at"] = time.time()

    # ── derived values ──

    def _target_letters(self) -> set[str]:
        return {c for c in normalize(self._state["word"]) if "A" <= c <= "Z"}

    def errors(self) -> int:
        return len(self._state["wrong"]) + int(self._state["wrong_words"])

    def lives_left(self) -> int:
        return max(0, int(self._state["max_lives"]) - self.errors())

    def drawing_step(self) -> int:
        """How many of the 10 drawing strokes the phone shows."""
        if self._state["status"] == STATUS_LOST:
            return DRAWING_STEPS
        max_lives = int(self._state["max_lives"]) or LIVES
        return min(DRAWING_STEPS, round(self.errors() * DRAWING_STEPS / max_lives))

    def cells(self, reveal: bool = False) -> list[str | None]:
        """The word as cells: a letter, ' ' or '-', or None for a hidden letter."""
        guessed = set(self._state["guessed"])
        out: list[str | None] = []
        for c in normalize(self._state["word"]):
            if c in " -":
                out.append(c)
            elif reveal or c in guessed:
                out.append(c)
            else:
                out.append(None)
        return out

    def board_lines(self) -> list[str]:
        cols, rows = self._cols, self._rows
        status = self._state["status"]
        text = BOARD_TEXT[self._state["language"]]
        if status == STATUS_IDLE:
            lines = [center_tokens(text_tokens(text["title"]), cols), "", center_tokens(text_tokens(text["prompt"]), cols)]
        else:
            finished = status in (STATUS_WON, STATUS_LOST) and not self._state["result_pending"]
            if finished and status == STATUS_WON:
                title = [GREEN_TILE, " ", *text_tokens(text["won"]), " ", GREEN_TILE]
            elif finished:
                title = [RED_TILE, " ", *text_tokens(text["lost"]), " ", RED_TILE]
            else:
                title = text_tokens(self._state["category_label"])
            word_tokens = [c if c is not None else WHITE_TILE for c in self.cells(reveal=finished)]
            lines = [center_tokens(title, cols), center_tokens(word_tokens, cols), self._footer(cols)]

        if rows >= 6:
            lines = ["", lines[0], "", lines[1], "", lines[2]] + [""] * (rows - 6)
        else:
            lines = (lines + [""] * rows)[:rows]
        return lines

    def _footer(self, cols: int) -> str:
        """Wrong letters and lives, on the last row."""
        wrong = self._state["wrong"]
        if self.lives_display == LIVES_AS_NUMBER:
            lives = f"{HEART}{self.lives_left()}"
            letters = "".join(wrong)[: cols - len(lives) - 1]
            return letters + " " * (cols - len(letters) - len(lives)) + lives
        # Letters fill up from the left and wrong words from the right, so
        # each mistake turns exactly one heart and moves nothing else.
        lost_to_words = int(self._state["wrong_words"])
        tiles = [*wrong, *[HEART] * self.lives_left(), *[RED_TILE] * lost_to_words]
        return center_tokens(tiles, cols)

    def public_data(self) -> dict[str, Any]:
        """Everything the phone and templates may see. The word only once the game is over."""
        status = self._state["status"]
        finished = status in (STATUS_WON, STATUS_LOST)
        cells = self.cells(reveal=finished)
        masked = " ".join("_" if c is None else c for c in cells)
        return {
            "status": status,
            "game_id": self._state["game_id"],
            "language": self._state["language"],
            "default_language": self.default_language,
            "theme": normalize(self._state["category_label"]),
            "theme_label": self._state["category_label"],
            "category_id": self._state["category_id"],
            "masked": masked,
            "cells": cells,
            "wrong_letters": "".join(self._state["wrong"]),
            "guessed": list(self._state["guessed"]),
            "wrong_words": int(self._state["wrong_words"]),
            "lives": str(self.lives_left()),
            "max_lives": str(self._state["max_lives"]),
            "errors": self.errors(),
            "drawing_step": self.drawing_step(),
            "word": normalize(self._state["word"]) if finished else "",
            "word_label": self._state["word"] if finished else "",
            "on_board": bool(self._state["on_board"]),
            "result_pending": bool(self._state["result_pending"]),
            "event": dict(self._state["event"]),
            "categories": {lang: self.category_menu(lang) for lang in LANGUAGES},
        }

    # ── actions ──

    def new_game(self, category_id: str | None = None, language: str | None = None) -> None:
        language = language or self.default_language
        if language not in LANGUAGES:
            raise ValueError(f"Unknown language: {language}")
        with self._lock:
            cat_id, label, word = self._pick_word(category_id, language)
            history = (self._state.get("history", []) + [normalize(word)])[-HISTORY_SIZE:]
            event = self._state.get("event", {"seq": 0})
            self._state = self._blank_state()
            self._state.update(
                {
                    "game_id": uuid.uuid4().hex[:10],
                    "status": STATUS_PLAYING,
                    "language": language,
                    "category_id": cat_id,
                    "category_label": label,
                    "word": word,
                    "max_lives": LIVES,
                    "history": history,
                    "event": event,
                    "on_board": True,
                }
            )
            self._bump_event("new_game", category=label)

    def guess_letter(self, raw: str) -> None:
        with self._lock:
            if self._state["status"] != STATUS_PLAYING:
                self._bump_event("not_playing")
                return
            letter = normalize(raw)
            if len(letter) != 1 or not "A" <= letter <= "Z":
                raise ValueError(f"Not a letter: {raw!r}")
            if letter in self._state["guessed"]:
                self._bump_event("repeat", letter=letter)
                return
            self._state["guessed"].append(letter)
            if letter in self._target_letters():
                count = sum(1 for c in normalize(self._state["word"]) if c == letter)
                self._bump_event("hit", letter=letter, count=count)
            else:
                self._state["wrong"].append(letter)
                self._bump_event("miss", letter=letter)
            self._check_end()

    def guess_word(self, raw: str) -> None:
        with self._lock:
            if self._state["status"] != STATUS_PLAYING:
                self._bump_event("not_playing")
                return
            attempt = letters_only(raw)
            if not attempt:
                raise ValueError("Empty word")
            if attempt == letters_only(self._state["word"]):
                for c in self._target_letters():
                    if c not in self._state["guessed"]:
                        self._state["guessed"].append(c)
                self._bump_event("word_hit")
            else:
                self._state["wrong_words"] = int(self._state["wrong_words"]) + 1
                self._bump_event("word_miss", attempt=attempt)
            self._check_end()

    def _check_end(self) -> None:
        if self._target_letters() <= set(self._state["guessed"]):
            self._state["status"] = STATUS_WON
            self._state["result_pending"] = True
            self._bump_event("won")
        elif self.lives_left() == 0:
            self._state["status"] = STATUS_LOST
            self._state["result_pending"] = True
            self._bump_event("lost")

    def exit_game(self) -> str:
        """Take the game off the board. Returns the trigger id to dismiss."""
        with self._lock:
            trigger_id = self._trigger_id()
            self._state["on_board"] = False
            self._bump_event("exit")
            return trigger_id

    # ── board / trigger plumbing ──

    def _trigger_id(self) -> str:
        return f"{PLUGIN_ID}-{self._state['game_id'] or 'idle'}"

    def _trigger(self) -> TriggerResult:
        try:
            from src.triggers import TriggerPriority

            priority = int(TriggerPriority.URGENT)
        except Exception:  # noqa: BLE001 - older platforms without the enum
            priority = 80
        return TriggerResult(
            triggered=True,
            trigger_id=self._trigger_id(),
            formatted_lines=self.board_lines(),
            priority=priority,
            duration_seconds=self.board_minutes * 60,
            data={k: v for k, v in self.public_data().items() if isinstance(v, str)},
        )

    def _dismiss(self, trigger_id: str) -> None:
        try:
            from src.triggers.service import get_trigger_service

            get_trigger_service().dismiss_trigger(trigger_id, suppress=False)
        except Exception:  # noqa: BLE001 - never let board plumbing break a move
            logger.exception("Hangman: could not dismiss trigger %s", trigger_id)

    def check_triggers(self) -> list[TriggerResult]:
        """Put a game back on the board after a FiestaBoard restart.

        FiestaBoard calls this on every engine pass, which also makes it the
        place to notice a move the board never got.
        """
        self._retry_dropped_frame()
        with self._lock:
            waited = time.time() - float(self._state["updated_at"])
            if self._state["on_board"] and self._state["result_pending"] and waited >= RESULT_FALLBACK_SECONDS:
                self._state["result_pending"] = False
                self._save_state()
                self._pending_refire = True
            if not self._pending_refire:
                return []
            self._pending_refire = False
            return [self._trigger()]

    def _retry_dropped_frame(self) -> None:
        """Have FiestaBoard send the game again if its last send was dropped.

        A cloud board takes one update every 15 seconds. FiestaBoard drops a
        trigger sent sooner than that, yet remembers it as shown, so no later
        pass sends it. Forgetting that memory lets this pass try again.
        """
        if not self._state["on_board"]:
            return
        try:
            from src.display_runtime import get_service

            runtime = get_service().runtime_for(None)
            if (
                runtime.last_active_page_id == "__trigger__"
                and getattr(runtime.client, "last_send_throttled", False) is True
            ):
                runtime.last_active_page_content = None
        except Exception:  # noqa: BLE001 - never let board plumbing break a move
            logger.debug("Hangman: could not check the last send", exc_info=True)

    def receive_payload(self, payload: dict[str, Any], headers: dict[str, str], raw_body: bytes = b"") -> None:
        if not isinstance(payload, dict):
            raise ValueError("The body must be a JSON object")
        action = payload.get("action")
        if action == "new_game":
            previous = self._trigger_id() if self._state["on_board"] else None
            self.new_game(payload.get("category"), payload.get("language"))
            if previous and previous != self._trigger_id():
                # Only one game on the board: retire the last one's trigger.
                self._dismiss(previous)
        elif action == "guess":
            self.guess_letter(str(payload.get("letter", "")))
        elif action == "solve":
            self.guess_word(str(payload.get("word", "")))
        elif action == "show_result":
            with self._lock:
                if not self._state["result_pending"]:
                    return
                self._state["result_pending"] = False
        elif action == "exit":
            self._dismiss(self.exit_game())
            self._save_state()
            return
        elif action == "ping":
            return
        else:
            raise ValueError(f"Unknown action: {action!r}")

        self._save_state()
        with self._lock:
            if self._state["on_board"]:
                self.fire_trigger(self._trigger())

    # ── data ──

    def _remember_board(self) -> None:
        board = self.board
        if board is not None:
            self._cols = int(getattr(board, "cols", DEFAULT_COLS) or DEFAULT_COLS)
            self._rows = int(getattr(board, "rows", DEFAULT_ROWS) or DEFAULT_ROWS)

    def fetch_data(self) -> PluginResult:
        try:
            with self._lock:
                self._remember_board()
                return PluginResult(
                    available=True,
                    data=self.public_data(),
                    formatted_lines=self.board_lines(),
                )
        except Exception as e:  # noqa: BLE001 - fetch_data must never raise
            logger.exception("Hangman: fetch_data failed")
            return PluginResult(available=False, error=str(e))
