import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gomoku


class GomokuTests(unittest.TestCase):
    def line(self, text):
        text = text.strip()
        return [gomoku.Move(0, index, stone) for index, stone in enumerate(text)]

    def desk_with_rows(self, rows, win):
        desk = gomoku.Desk(len(rows), win)
        desk.board = [list(row) for row in rows]
        desk.history = []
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
        empty = "·····"
        cases = (
            (["XX···", empty, empty, empty, empty], "C1", "X",
             "Победа: A1 B1 C1"),
            (["O····", "O····", empty, empty, empty], "A3", "O",
             "Победа: A1 A2 A3"),
            (["X····", "·X···", empty, empty, empty], "C3", "X",
             "Победа: A1 B2 C3"),
            (["··O··", "·O···", empty, empty, empty], "A3", "O",
             "Победа: C1 B2 A3"),
            (["X····", empty, empty, empty, empty], "C3", "O",
             "Ход: C3 O"),
        )
        for rows, place, stone, expected in cases:
            with self.subTest(place=place, stone=stone):
                desk = self.desk_with_rows(rows, 3)
                self.assertEqual(desk.move(place, stone), expected)

    def test_move_between_two_long_parts_is_a_win(self):
        desk = gomoku.Desk(15, 5)
        desk.board = [[gomoku.EMPTY for _ in range(15)] for _ in range(15)]
        desk.history = []
        for column in list(range(5)) + list(range(6, 11)):
            desk.board[0][column] = gomoku.X
        self.assertTrue(desk.move("F1", "X").startswith("Победа:"))

    def test_new_game_starts_with_x_in_the_center(self):
        desk = gomoku.Desk(5, 4)
        self.assertEqual(desk.board[2][2], gomoku.X)
        self.assertEqual(desk.history, [gomoku.Move(2, 2, gomoku.X)])
        self.assertEqual(desk.next_stone, gomoku.O)

    def test_coordinates_ignore_case(self):
        desk = gomoku.Desk(15, 5)
        self.assertEqual(desk.player_to_cell("b12"), (11, 1))
        self.assertEqual(desk.cell_to_player(11, 1), "B12")

    def test_occupied_cell_is_rejected(self):
        desk = gomoku.Desk(5, 3)
        self.assertEqual(desk.move("C3"), "Ячейка C3 уже занята")
        self.assertEqual(len(desk.history), 1)

    def test_undo_keeps_the_first_center_move(self):
        desk = gomoku.Desk(5, 3)
        desk.move("A1")
        desk.move("B1")
        message = desk.undo(10)
        self.assertEqual(len(desk.history), 1)
        self.assertEqual(desk.board[2][2], gomoku.X)
        self.assertEqual(message, "Предыдущий ход: C3 X")

    def test_save_and_load(self):
        desk = gomoku.Desk(5, 3)
        desk.move("A1")
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.json"
            desk.save(path)
            restored = gomoku.Desk.load(path)
        self.assertEqual(restored.board, desk.board)
        self.assertEqual(restored.history, desk.history)
        self.assertEqual(restored.next_stone, desk.next_stone)

    def test_invalid_save_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "bad.json"
            path.write_text(json.dumps({
                "size": 3,
                "win": 3,
                "board": None,
                "history": [],
                "next_stone": "O",
            }), encoding="utf-8")
            with self.assertRaises(ValueError):
                gomoku.Desk.load(path)

    def test_inconsistent_save_is_rejected(self):
        desk = gomoku.Desk(5, 3)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "game.json"
            desk.save(path)
            original = json.loads(path.read_text(encoding="utf-8"))
            cases = []

            extra_stone = json.loads(json.dumps(original))
            extra_stone["board"][0][0] = gomoku.X
            cases.append(extra_stone)

            duplicate_move = json.loads(json.dumps(original))
            duplicate_move["history"].append(duplicate_move["history"][0])
            cases.append(duplicate_move)

            wrong_turn = json.loads(json.dumps(original))
            wrong_turn["next_stone"] = gomoku.X
            cases.append(wrong_turn)

            for data in cases:
                with self.subTest(data=data):
                    path.write_text(json.dumps(data), encoding="utf-8")
                    with self.assertRaises(ValueError):
                        gomoku.Desk.load(path)

    def test_names_from_save_list_can_be_loaded(self):
        desk = gomoku.Desk(5, 3)
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            desk.save(folder / "game.v1")
            desk.save(folder / "double.json.json")
            desk.save(folder / "upper.JSON")
            (folder / "other.json").write_text("{}", encoding="utf-8")
            with patch("gomoku.Path.cwd", return_value=folder):
                names = gomoku.available_saves()
            self.assertEqual(
                names,
                ["double.json.json", "game.v1.json", "upper.json"],
            )
            for name in names:
                restored = gomoku.Desk.load(folder / name)
                self.assertEqual(restored.board, desk.board)

if __name__ == "__main__":
    unittest.main(verbosity=2)
