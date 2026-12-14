import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gomoku


class GomokuTests(unittest.TestCase):
    def line(self, text):
        return [
            gomoku.Move(0, column, stone)
            for column, stone in enumerate(text.strip())
        ]

    def desk_from_history(self, size, win, history):
        desk = gomoku.Desk(size, win)
        center = desk.cell_to_player(size // 2, size // 2)
        self.assertEqual(history[0], (center, gomoku.STONES[0]))
        for place, stone in history[1:]:
            desk.move(place, stone)
        return desk

    def test_line_analysis(self):
        cases = (
            (4, "X·XXXX·X", True),
            (5, "X·XXXX·X", False),
            (5, "·XOOOOOX·", True),
            (5, "····OOOOXXXXX", True),
            (3, "XXX", True),
            (3, "XX·X", False),
            (4, "OOOO", True),
            (4, "OOOXOOOO", True),
            (5, "XXXXX·", True),
            (5, "XXXX·X", False),
            (3, "·OOO·", True),
            (3, "XOXOXO", False),
        )
        for length, text, expected in cases:
            with self.subTest(length=length, text=text):
                result = gomoku.winning_part(self.line(text), length)
                self.assertEqual(bool(result), expected)

    def test_reaction_to_one_move(self):
        black, white = gomoku.STONES
        cases = (
            (5, 3, (("C3", black), ("A1", black), ("B1", black)),
             ("C1", black), ["Ход: C1 X", "Победа: A1 B1 C1"]),
            (5, 3, (("C3", black), ("A1", white), ("A2", white)),
             ("A3", white), ["Ход: A3 O", "Победа: A1 A2 A3"]),
            (7, 3, (("D4", black), ("D1", black), ("E2", black)),
             ("F3", black), ["Ход: F3 X", "Победа: D1 E2 F3"]),
            (7, 3, (("D4", black), ("D1", white), ("C2", white)),
             ("B3", white), ["Ход: B3 O", "Победа: D1 C2 B3"]),
            (5, 3, (("C3", black), ("A1", black)),
             ("E5", white), ["Ход: E5 O"]),
        )
        for size, win, history, new_move, expected in cases:
            with self.subTest(size=size, win=win, new_move=new_move):
                desk = self.desk_from_history(size, win, history)
                self.assertEqual(desk.move(*new_move), expected)

    def test_desk_keeps_only_game_state(self):
        desk = gomoku.Desk(5, 3)
        self.assertEqual(
            set(desk.__dict__),
            {"size", "win", "board", "history"},
        )
        self.assertEqual(desk.next_stone, gomoku.STONES[1])

    def test_coordinates_ignore_case(self):
        desk = gomoku.Desk(15, 5)
        self.assertEqual(desk.player_to_cell("b12"), (11, 1, "B12"))
        self.assertEqual(desk.player_to_cell("a01"), (0, 0, "A1"))
        self.assertEqual(desk.cell_to_player(11, 1), "B12")

    def test_occupied_cell_is_rejected(self):
        desk = gomoku.Desk(5, 3)
        self.assertEqual(desk.move("C3"), ["Ячейка C3 уже занята"])
        self.assertEqual(len(desk.history), 1)

    def test_undo_keeps_the_first_center_move(self):
        desk = gomoku.Desk(5, 3)
        desk.move("A1")
        desk.move("B1")
        message = desk.undo(10)
        self.assertEqual(len(desk.history), 1)
        self.assertEqual(desk.board[2][2], gomoku.STONES[0])
        self.assertEqual(message, "Предыдущий ход: C3 X")

    def test_save_uses_arbitrary_name_and_only_critical_data(self):
        name = "/:\\  Моя   " + "игра" * 80
        desk = gomoku.Desk(5, 3)
        desk.move("A1")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with patch("gomoku.Path.cwd", return_value=folder):
                desk.save(name)
                self.assertEqual(gomoku.available_saves(), [name])
                restored = gomoku.Desk.load(name)
                path = gomoku.save_path(name)
                data = json.loads(path.read_text(encoding="utf-8"))
                bad_path = gomoku.save_path("битое")
                bad_path.parent.mkdir(parents=True, exist_ok=True)
                bad_path.write_text("{}", encoding="utf-8")
                self.assertEqual(gomoku.available_saves(), [name])
                with self.assertRaises(ValueError):
                    gomoku.Desk.load("битое")
        self.assertEqual(set(data), {"version", "size", "win", "history"})
        self.assertEqual(restored.history, desk.history)
        self.assertEqual(restored.board, desk.board)

    def test_old_save_version_is_rejected(self):
        desk = gomoku.Desk(5, 3)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with patch("gomoku.Path.cwd", return_value=folder):
                desk.save("game")
                path = gomoku.save_path("game")
                data = json.loads(path.read_text(encoding="utf-8"))
                data["version"] += 1
                path.write_text(json.dumps(data), encoding="utf-8")
                with self.assertRaises(ValueError):
                    gomoku.Desk.load("game")

    def test_small_board_gets_possible_default_win(self):
        args = gomoku.read_args(["-s", "3"])
        self.assertEqual((args.s, args.w), (3, 3))

    def test_victory_is_reported_after_later_move(self):
        black, white = gomoku.STONES
        desk = self.desk_from_history(
            5,
            3,
            (("C3", black), ("A1", black), ("B1", black)),
        )
        desk.move("C1", black)
        self.assertIn("Победа: A1 B1 C1", desk.move("E5", white))

    def test_move_can_connect_two_parts_of_a_line(self):
        black = gomoku.STONES[0]
        desk = gomoku.Desk(15, 5)
        for place in ("A1", "B1", "D1", "E1"):
            desk.move(place, black)
        self.assertIn("Победа: A1 B1 C1 D1 E1", desk.move("C1", black))

    def test_autosave_is_deleted_and_bad_autosave_is_skipped(self):
        with tempfile.TemporaryDirectory() as folder:
            auto_save = Path(folder) / "auto.json"
            with patch("gomoku.AUTO_SAVE", auto_save):
                desk = gomoku.Desk(5, 3)
                desk.save_auto()
                new_game = gomoku.Desk.load(size=7, win=3, restore_auto=False)
                self.assertEqual(new_game.size, 7)
                self.assertFalse(auto_save.exists())

                auto_save.write_text("{}", encoding="utf-8")
                new_game = gomoku.Desk.load(size=5, win=3)
                self.assertEqual(len(new_game.history), 1)
                self.assertFalse(auto_save.exists())

                auto_save.mkdir()
                new_game = gomoku.Desk.load(size=5, win=3)
                self.assertEqual(len(new_game.history), 1)
                self.assertFalse(auto_save.exists())

                auto_save.write_text("[" * 2000 + "0" + "]" * 2000,
                                     encoding="utf-8")
                new_game = gomoku.Desk.load(size=5, win=3)
                self.assertEqual(len(new_game.history), 1)
                self.assertFalse(auto_save.exists())

    def test_bad_index_and_bad_history_are_not_available(self):
        desk = gomoku.Desk(5, 3)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with patch("gomoku.Path.cwd", return_value=folder):
                desk.save("good")
                root = folder / gomoku.SAVE_FOLDER
                index = root / gomoku.SAVE_INDEX

                index.write_text("[]", encoding="utf-8")
                self.assertEqual(gomoku.available_saves(), [])

                desk.save("good")
                names = json.loads(index.read_text(encoding="utf-8"))
                key = next(iter(names))
                names[key] = gomoku.encode_name("другое имя")
                index.write_text(json.dumps(names), encoding="utf-8")
                self.assertEqual(gomoku.available_saves(), [])

                desk.save("good")
                path = gomoku.save_path("good")
                data = json.loads(path.read_text(encoding="utf-8"))
                data["history"].append(data["history"][0])
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertEqual(gomoku.available_saves(), [])
                with self.assertRaises(ValueError):
                    gomoku.Desk.load("good")

                desk.save("fractional")
                path = gomoku.save_path("fractional")
                data = json.loads(path.read_text(encoding="utf-8"))
                data["size"] = 5.0
                path.write_text(json.dumps(data), encoding="utf-8")
                self.assertNotIn("fractional", gomoku.available_saves())
                with self.assertRaises(ValueError):
                    gomoku.Desk.load("fractional")

    def test_save_folder_symlink_is_rejected(self):
        desk = gomoku.Desk(5, 3)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            target = folder / "target"
            target.mkdir()
            (folder / gomoku.SAVE_FOLDER).symlink_to(target, target_is_directory=True)
            with patch("gomoku.Path.cwd", return_value=folder):
                with self.assertRaises(OSError):
                    desk.save("game")
                with self.assertRaises(ValueError):
                    gomoku.Desk.load("game")

    def test_control_characters_are_not_allowed_in_save_name(self):
        desk = gomoku.Desk(5, 3)
        with self.assertRaises(ValueError):
            desk.save("game\x1b[31m")


if __name__ == "__main__":
    unittest.main(verbosity=2)
