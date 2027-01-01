"""Tests for the Hangman (hangman) plugin."""

import json

import pytest

from src.devices import BoardContext
from src.text_to_board import text_to_board_array

HEART_CODE = 62
WHITE_CODE = 69
GREEN_CODE = 66
RED_CODE = 63


def note_grid(lines):
    return text_to_board_array("\n".join(lines), rows=3, cols=15)


def active_trigger():
    from src.triggers.service import get_trigger_service

    return get_trigger_service().get_active_trigger()


# ── text helpers ─────────────────────────────────────────────────────────────


class TestTextHelpers:
    def test_normalize_strips_accents_and_uppercases(self, mod):
        assert mod.normalize("Açores  do   Sul") == "ACORES DO SUL"

    def test_is_playable_accepts_letters_spaces_hyphens(self, mod):
        assert mod.is_playable("Guiné-Bissau", 15)

    def test_is_playable_rejects_too_long(self, mod):
        assert not mod.is_playable("Viana do Castelo", 15)

    def test_is_playable_rejects_digits_and_symbols(self, mod):
        assert not mod.is_playable("Se7en", 15)
        assert not mod.is_playable("---", 15)

    def test_letters_only_ignores_spaces_hyphens_accents(self, mod):
        assert mod.letters_only("Timor-Leste") == mod.letters_only("timor leste") == "TIMORLESTE"

    def test_parse_custom_words(self, mod):
        themes, errors = mod.parse_custom_words("Bandas: Xutos, GNR\n# comentário\n\nsem dois pontos")
        assert themes == {"custom_bandas": {"label": "Bandas", "words": ["Xutos", "GNR"]}}
        assert len(errors) == 1 and "Line 4" in errors[0]

    def test_parse_custom_words_requires_words(self, mod):
        _, errors = mod.parse_custom_words("Vazio:")
        assert errors

    def test_center_tokens_counts_color_tiles_as_one(self, mod):
        assert mod.center_tokens(["{69}"] * 5, 15) == " " * 5 + "{69}" * 5


# ── word pool ────────────────────────────────────────────────────────────────


def load_pool(mod, lang):
    with open(mod.WORD_FILES[lang], encoding="utf-8") as f:
        return json.load(f)


class TestWordPool:
    @pytest.mark.parametrize("lang", ["en", "pt"])
    def test_every_builtin_word_fits_a_note(self, mod, lang):
        pool = load_pool(mod, lang)
        bad = [w for cat in pool.values() for w in cat["words"] if not mod.is_playable(w, 15)]
        assert bad == []

    @pytest.mark.parametrize("lang", ["en", "pt"])
    def test_every_builtin_theme_name_fits_and_has_enough_words(self, mod, lang):
        for cat in load_pool(mod, lang).values():
            assert len(mod.normalize(cat["label"])) <= 15
            if cat["words"] != ["Origami"]:
                assert len(cat["words"]) >= 25

    def test_both_languages_have_the_same_number_of_themes(self, mod):
        assert len(load_pool(mod, "en")) == len(load_pool(mod, "pt"))

    def test_categories_are_listed_per_language_starting_with_random(self, plugin):
        cats = plugin.public_data()["categories"]
        assert cats["en"][0] == {"id": "random", "label": "Random"}
        assert cats["pt"][0] == {"id": "random", "label": "Aleatório"}
        assert {"id": "countries", "label": "Countries"} in cats["en"]
        assert {"id": "paises", "label": "Países"} in cats["pt"]

    def test_custom_theme_is_offered_in_both_languages(self, plugin):
        plugin.config = {**plugin.config, "custom_words": "Bandas: Xutos, GNR"}
        cats = plugin.public_data()["categories"]
        for lang in ("en", "pt"):
            assert "custom_bandas" in [c["id"] for c in cats[lang]]


# ── playing ──────────────────────────────────────────────────────────────────


class TestNewGame:
    def test_new_game_hides_the_word(self, game):
        data = game.public_data()
        assert data["status"] == "playing"
        assert data["word"] == "" and data["word_label"] == ""
        assert data["cells"] == [None] * 6
        assert "ACORES" not in json.dumps(data)

    def test_new_game_has_nine_lives(self, game):
        assert game.public_data()["lives"] == "9"

    @pytest.mark.parametrize(("language", "theme", "title"), [("pt", "arte", "ARTE"), ("en", "art", "ART")])
    def test_art_is_always_origami(self, plugin, language, theme, title):
        for _ in range(5):
            plugin.new_game(theme, language)
            assert plugin.board_lines()[0].strip() == title
            plugin.guess_word("origami")
            assert plugin.public_data()["word"] == "ORIGAMI" and plugin.public_data()["status"] == "won"

    def test_random_skips_themes_with_a_single_word(self, plugin):
        for _ in range(300):
            plugin.new_game("random", "pt")
            assert plugin.public_data()["word_label"] != "Origami"

    def test_random_category(self, plugin):
        plugin.receive_payload({"action": "new_game", "category": "random"}, {})
        assert plugin.public_data()["status"] == "playing"

    def test_unknown_category_is_rejected(self, plugin):
        with pytest.raises(ValueError):
            plugin.receive_payload({"action": "new_game", "category": "nao_existe"}, {})

    def test_words_do_not_repeat_until_theme_is_exhausted(self, plugin):
        plugin.config = {**plugin.config, "custom_words": "Duas: Sol, Lua"}
        plugin.new_game("custom_duas")
        first = plugin._state["word"]
        plugin.new_game("custom_duas")
        assert plugin._state["word"] != first


class TestGuessing:
    def test_hit_reveals_every_occurrence_including_accented(self, game):
        game.receive_payload({"action": "guess", "letter": "c"}, {})
        data = game.public_data()
        assert data["cells"] == [None, "C", None, None, None, None]
        assert data["event"]["type"] == "hit" and data["event"]["count"] == 1

    def test_hit_accepts_accented_input(self, game):
        game.receive_payload({"action": "guess", "letter": "Ó"}, {})
        assert game.public_data()["cells"][2] == "O"

    def test_miss_costs_a_life_and_lists_the_letter(self, game):
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        data = game.public_data()
        assert data["lives"] == "8" and data["wrong_letters"] == "Z"
        assert data["event"]["type"] == "miss"

    def test_repeat_costs_nothing(self, game):
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        data = game.public_data()
        assert data["lives"] == "8" and data["event"]["type"] == "repeat"

    def test_invalid_letter_is_rejected(self, game):
        with pytest.raises(ValueError):
            game.receive_payload({"action": "guess", "letter": "AB"}, {})

    def test_win_by_letters_reveals_word(self, game):
        for letter in "ACORES":
            game.receive_payload({"action": "guess", "letter": letter}, {})
        data = game.public_data()
        assert data["status"] == "won"
        assert data["word"] == "ACORES" and data["word_label"] == "Açores"

    def test_nine_misses_lose(self, game):
        for letter in "BDFGHIJKL":
            game.receive_payload({"action": "guess", "letter": letter}, {})
        data = game.public_data()
        assert data["status"] == "lost"
        assert data["lives"] == "0" and data["drawing_step"] == 10
        assert data["word"] == "ACORES"

    def test_moves_after_the_end_change_nothing(self, game):
        game.receive_payload({"action": "solve", "word": "Açores"}, {})
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        data = game.public_data()
        assert data["status"] == "won" and data["event"]["type"] == "not_playing"
        game.receive_payload({"action": "solve", "word": "x"}, {})
        assert game.public_data()["event"]["type"] == "not_playing"

    def test_solve_ignores_case_and_accents(self, game):
        game.receive_payload({"action": "solve", "word": "acores"}, {})
        assert game.public_data()["status"] == "won"

    def test_wrong_solve_costs_a_life_without_listing_letters(self, game):
        game.receive_payload({"action": "solve", "word": "Madeira"}, {})
        data = game.public_data()
        assert data["lives"] == "8" and data["wrong_letters"] == ""
        assert data["event"]["type"] == "word_miss"

    def test_empty_solve_is_rejected(self, game):
        with pytest.raises(ValueError):
            game.receive_payload({"action": "solve", "word": "  "}, {})

    def test_every_mistake_adds_to_the_drawing(self, game):
        steps = []
        for letter in "BDFGHIJKL":
            game.guess_letter(letter)
            steps.append(game.public_data()["drawing_step"])
        assert steps == [1, 2, 3, 4, 6, 7, 8, 9, 10]

    def test_a_lives_setting_saved_by_an_older_version_is_ignored(self, game):
        game.config = {**game.config, "lives": 10}
        game.new_game("custom_ilhas")
        assert game.public_data()["max_lives"] == "9"


class TestPayloadValidation:
    def test_non_object_payload(self, plugin):
        with pytest.raises(ValueError):
            plugin.receive_payload(["guess"], {})

    def test_unknown_action(self, plugin):
        with pytest.raises(ValueError):
            plugin.receive_payload({"action": "dance"}, {})

    def test_ping_changes_nothing(self, plugin):
        plugin.receive_payload({"action": "ping"}, {})
        assert plugin.public_data()["status"] == "idle" and active_trigger() is None


# ── board rendering, on the real renderer ───────────────────────────────────


class TestBoardLines:
    def test_hidden_letters_are_white_tiles(self, game):
        grid = note_grid(game.board_lines())
        assert grid[1].count(WHITE_CODE) == 6

    def test_start_shows_one_heart_per_life(self, game):
        assert game.board_lines()[2].count("❤") == 9

    def test_lives_are_centred(self, game):
        row = note_grid(game.board_lines())[2]
        assert row == [0] * 3 + [HEART_CODE] * 9 + [0] * 3

    @pytest.mark.parametrize(
        ("mistake", "expected"),
        [({"action": "guess", "letter": "Z"}, 26), ({"action": "solve", "word": "Madeira"}, RED_CODE)],
    )
    def test_each_mistake_turns_a_single_heart(self, game, mistake, expected):
        game.guess_letter("B")
        game.guess_word("Pico")
        before = note_grid(game.board_lines())[2]
        game.receive_payload(mistake, {})
        after = note_grid(game.board_lines())[2]
        changed = [(old, new) for old, new in zip(before, after, strict=True) if old != new]
        assert changed == [(HEART_CODE, expected)]
        assert after.count(HEART_CODE) == int(game.public_data()["lives"])

    def test_nine_wrong_letters_use_up_every_heart(self, game):
        for letter in "BDFGHIJKL":
            game.guess_letter(letter)
        assert game.board_lines()[2].strip() == "BDFGHIJKL"

    def test_lives_can_be_a_number(self, game):
        game.config = {**game.config, "lives_display": "number"}
        assert game.board_lines()[2] == " " * 13 + "❤9"
        game.guess_letter("Z")
        assert game.board_lines()[2] == "Z" + " " * 12 + "❤8"

    def test_theme_is_on_the_first_row(self, game):
        assert game.board_lines()[0].strip() == "ILHAS"

    def test_won_title_has_green_tiles_and_word_revealed(self, game):
        game.guess_word("Açores")
        game.receive_payload({"action": "show_result"}, {})
        grid = note_grid(game.board_lines())
        assert grid[0].count(GREEN_CODE) == 2
        assert WHITE_CODE not in grid[1]

    def test_lost_title_has_red_tiles(self, game):
        for letter in "BDFGHIJKLM":
            game.guess_letter(letter)
        game.receive_payload({"action": "show_result"}, {})
        assert note_grid(game.board_lines())[0].count(RED_CODE) == 2

    def test_spaces_in_word_stay_black(self, plugin):
        plugin.config = {**plugin.config, "custom_words": "Ilhas: Ponta Delgada"}
        plugin.new_game("custom_ilhas")
        grid = note_grid(plugin.board_lines())
        assert grid[1].count(WHITE_CODE) == 12

    def test_idle_screen(self, plugin):
        assert plugin.board_lines()[0].strip() == "HANGMAN"

    def test_every_line_fits_fifteen_tiles(self, game):
        import re

        for line in game.board_lines():
            assert len(re.sub(r"\{\d+\}", "#", line)) <= 15

    def test_flagship_layout_uses_six_rows(self, game):
        game._cols, game._rows = 22, 6
        lines = game.board_lines()
        assert len(lines) == 6 and lines[1].strip() == "ILHAS"


class TestFetchData:
    def test_fetch_data_returns_lines_and_state(self, game):
        result = game.fetch_data()
        assert result.available and result.formatted_lines == game.board_lines()
        assert result.data["status"] == "playing"

    def test_fetch_data_learns_board_size(self, game):
        with game._bound_board(BoardContext("flagship", rows=6, cols=22)):
            result = game.fetch_data()
        assert len(result.formatted_lines) == 6

    def test_fetch_data_never_raises(self, game, monkeypatch):
        monkeypatch.setattr(game, "public_data", lambda: 1 / 0)
        result = game.fetch_data()
        assert not result.available and result.error


# ── trigger / board plumbing ─────────────────────────────────────────────────


class TestTriggers:
    def test_a_move_puts_the_game_on_the_board(self, game):
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        trig = active_trigger()
        assert trig is not None
        assert trig.trigger_id == f"vestaboard_hangman-{game.public_data()['game_id']}"
        assert list(trig.formatted_lines) == game.board_lines()

    def test_trigger_lasts_board_minutes(self, game):
        game.config = {**game.config, "board_minutes": 30}
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        assert active_trigger().duration_seconds == 1800

    def test_exit_takes_the_game_off_the_board(self, game):
        game.receive_payload({"action": "exit"}, {})
        assert active_trigger() is None
        assert game.public_data()["on_board"] is False

    def test_moves_after_exit_do_not_reshow_the_game(self, game):
        game.receive_payload({"action": "exit"}, {})
        game.receive_payload({"action": "guess", "letter": "A"}, {})
        assert active_trigger() is None

    def test_new_game_replaces_the_previous_trigger(self, game):
        from src.triggers.service import get_trigger_service

        game.receive_payload({"action": "new_game", "category": "custom_ilhas"}, {})
        active = get_trigger_service().list_active_triggers()
        assert len(active) == 1
        assert active[0].trigger_id == f"vestaboard_hangman-{game.public_data()['game_id']}"

    def test_dismiss_failure_never_breaks_a_move(self, game, monkeypatch):
        import src.triggers.service as svc

        monkeypatch.setattr(svc, "get_trigger_service", lambda: 1 / 0)
        game.receive_payload({"action": "exit"}, {})
        assert game.public_data()["on_board"] is False


class TestDroppedSends:
    """A send inside the cloud limit is dropped but remembered as shown."""

    @staticmethod
    def runtime(monkeypatch, throttled, page="__trigger__"):
        from types import SimpleNamespace

        import src.display_runtime as dr

        rt = SimpleNamespace(
            last_active_page_id=page,
            last_active_page_content="frame",
            client=SimpleNamespace(last_send_throttled=throttled),
        )
        monkeypatch.setattr(dr, "get_service", lambda: SimpleNamespace(runtime_for=lambda _id: rt))
        return rt

    def test_dropped_frame_is_sent_again(self, game, monkeypatch):
        rt = self.runtime(monkeypatch, throttled=True)
        game.check_triggers()
        assert rt.last_active_page_content is None

    @pytest.mark.parametrize(("throttled", "page"), [(False, "__trigger__"), (True, "some-page")])
    def test_delivered_or_foreign_frames_are_left_alone(self, game, monkeypatch, throttled, page):
        rt = self.runtime(monkeypatch, throttled, page)
        game.check_triggers()
        assert rt.last_active_page_content == "frame"

    def test_does_nothing_once_off_the_board(self, game, monkeypatch):
        rt = self.runtime(monkeypatch, throttled=True)
        game.receive_payload({"action": "exit"}, {})
        game.check_triggers()
        assert rt.last_active_page_content == "frame"

    def test_missing_platform_pieces_are_harmless(self, game, monkeypatch):
        import src.display_runtime as dr

        monkeypatch.setattr(dr, "get_service", lambda: None)
        assert game.check_triggers() == []


# ── persistence ──────────────────────────────────────────────────────────────


class TestPersistence:
    def test_game_survives_a_restart_and_goes_back_on_the_board(self, mod, manifest, game):
        game.receive_payload({"action": "guess", "letter": "C"}, {})
        reborn = mod.HangmanPlugin(manifest)
        assert reborn.public_data()["cells"][1] == "C"
        triggers = reborn.check_triggers()
        assert len(triggers) == 1 and triggers[0].triggered
        assert reborn.check_triggers() == []

    def test_exited_game_stays_off_the_board_after_restart(self, mod, manifest, game):
        game.receive_payload({"action": "exit"}, {})
        assert mod.HangmanPlugin(manifest).check_triggers() == []

    def test_corrupt_state_file_starts_fresh(self, mod, manifest, isolated_data_dir):
        (isolated_data_dir / mod.STATE_FILENAME).write_text("{not json", encoding="utf-8")
        assert mod.HangmanPlugin(manifest).public_data()["status"] == "idle"

    def test_non_object_state_file_starts_fresh(self, mod, manifest, isolated_data_dir):
        (isolated_data_dir / mod.STATE_FILENAME).write_text("[]", encoding="utf-8")
        assert mod.HangmanPlugin(manifest).public_data()["status"] == "idle"

    def test_unwritable_state_file_does_not_break_play(self, game, monkeypatch, tmp_path):
        blocker = tmp_path / "file-not-dir"
        blocker.write_text("x")
        monkeypatch.setattr(game, "_state_path", lambda: blocker / "state.json")
        game.receive_payload({"action": "guess", "letter": "Z"}, {})
        assert game.public_data()["lives"] == "8"


# ── the last move, then the result ───────────────────────────────────────────


class TestLastMoveBeforeResult:
    @staticmethod
    def shown():
        from src.triggers.service import get_trigger_service

        return [line.strip() for line in get_trigger_service().get_active_trigger().formatted_lines]

    def win(self, game):
        for letter in "ACORES":
            game.receive_payload({"action": "guess", "letter": letter}, {})

    def test_full_word_first_then_the_result(self, game):
        self.win(game)
        assert self.shown()[:2] == ["ILHAS", "ACORES"]
        assert game.public_data()["status"] == "won" and game.public_data()["result_pending"] is True
        game.receive_payload({"action": "show_result"}, {})
        assert self.shown()[:2] == ["{66} YOU WIN {66}", "ACORES"]
        assert game.public_data()["result_pending"] is False

    def test_last_miss_lands_before_the_word_is_revealed(self, game):
        for letter in "BDFGHIJKL":
            game.receive_payload({"action": "guess", "letter": letter}, {})
        assert self.shown() == ["ILHAS", "{69}" * 6, "BDFGHIJKL"]
        game.receive_payload({"action": "show_result"}, {})
        assert self.shown()[:2] == ["{63} GAME OVER {63}", "ACORES"]

    def test_result_shows_by_itself_if_the_phone_is_gone(self, game, mod, monkeypatch):
        self.win(game)
        assert game.check_triggers() == []
        later = mod.time.time() + mod.RESULT_FALLBACK_SECONDS + 1
        monkeypatch.setattr(mod.time, "time", lambda: later)
        (trigger,) = game.check_triggers()
        assert "YOU WIN" in trigger.formatted_lines[0]
        assert game.check_triggers() == []

    def test_late_request_does_not_touch_a_new_game(self, game):
        self.win(game)
        game.receive_payload({"action": "new_game", "category": "custom_ilhas"}, {})
        game.receive_payload({"action": "show_result"}, {})
        assert game.public_data()["status"] == "playing"
        assert self.shown()[:2] == ["ILHAS", "{69}" * 6]


# ── settings ─────────────────────────────────────────────────────────────────


class TestSettings:
    def test_valid_config(self, plugin):
        assert plugin.validate_config({"board_minutes": 480, "custom_words": ""}) == []

    def test_minutes_out_of_range(self, plugin):
        assert plugin.validate_config({"board_minutes": 1})

    def test_bad_custom_words_reported(self, plugin):
        assert plugin.validate_config({"custom_words": "sem dois pontos"})

    def test_garbage_settings_fall_back_to_defaults(self, plugin):
        plugin.config = {"board_minutes": None}
        assert plugin.board_minutes == 480

    def test_manifest_variables_are_all_reported(self, game, manifest):
        data = game.public_data()
        for name in manifest["variables"]["simple"]:
            assert isinstance(data[name], str)

    def test_manifest_id_matches(self, plugin, manifest):
        assert plugin.plugin_id == manifest["id"]


# ── languages ────────────────────────────────────────────────────────────────


class TestLanguages:
    def test_default_language_is_english(self, plugin):
        plugin.new_game("countries")
        assert plugin.public_data()["language"] == "en"

    def test_setting_changes_the_default_language(self, plugin):
        plugin.config = {**plugin.config, "language": "pt"}
        plugin.receive_payload({"action": "new_game", "category": "paises"}, {})
        data = plugin.public_data()
        assert data["language"] == "pt" and data["theme"] == "PAISES"

    def test_phone_can_choose_the_language_per_game(self, plugin):
        plugin.receive_payload({"action": "new_game", "category": "paises", "language": "pt"}, {})
        assert plugin.public_data()["theme_label"] == "Países"

    def test_theme_must_exist_in_the_chosen_language(self, plugin):
        with pytest.raises(ValueError):
            plugin.receive_payload({"action": "new_game", "category": "paises", "language": "en"}, {})

    def test_unknown_language_is_rejected(self, plugin):
        with pytest.raises(ValueError):
            plugin.receive_payload({"action": "new_game", "language": "fr"}, {})

    def test_english_end_screens(self, plugin):
        plugin.config = {**plugin.config, "custom_words": "Islands: Azores"}
        plugin.new_game("custom_islands", "en")
        plugin.guess_word("Azores")
        plugin.receive_payload({"action": "show_result"}, {})
        assert "YOU WIN" in plugin.board_lines()[0]
        plugin.new_game("custom_islands", "en")
        for letter in "BCDFGHIJKL":
            plugin.guess_letter(letter)
        plugin.receive_payload({"action": "show_result"}, {})
        assert "GAME OVER" in plugin.board_lines()[0]

    def test_portuguese_end_screens(self, plugin):
        plugin.config = {**plugin.config, "custom_words": "Ilhas: Açores"}
        plugin.new_game("custom_ilhas", "pt")
        plugin.guess_word("Açores")
        plugin.receive_payload({"action": "show_result"}, {})
        assert "GANHASTE" in plugin.board_lines()[0]
        plugin.new_game("custom_ilhas", "pt")
        for letter in "BDFGHIJKLM":
            plugin.guess_letter(letter)
        plugin.receive_payload({"action": "show_result"}, {})
        assert "PERDESTE" in plugin.board_lines()[0]

    def test_portuguese_idle_screen(self, plugin):
        plugin._state["language"] = "pt"
        assert plugin.board_lines()[0].strip() == "ENFORCADO"

    def test_invalid_language_setting_falls_back_to_english(self, plugin):
        plugin.config = {"language": "xx"}
        assert plugin.default_language == "en"
        assert plugin.validate_config({"language": "xx"})

    def test_saved_game_with_unknown_language_falls_back(self, mod, manifest, isolated_data_dir):
        (isolated_data_dir / mod.STATE_FILENAME).write_text('{"language": "xx"}', encoding="utf-8")
        assert mod.HangmanPlugin(manifest).public_data()["language"] == "en"

    def test_missing_word_list_does_not_crash(self, mod, manifest, monkeypatch, tmp_path):
        monkeypatch.setitem(mod.WORD_FILES, "en", tmp_path / "missing.json")
        plugin = mod.HangmanPlugin(manifest)
        assert plugin.public_data()["categories"]["en"] == [{"id": "random", "label": "Random"}]
        with pytest.raises(ValueError):
            plugin.new_game("random", "en")
