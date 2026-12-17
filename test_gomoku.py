import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import gomoku


class GomokuTests(unittest.TestCase):
    def line(self, text):
        return tuple(
            gomoku.Move(0, column, stone)
            for column, stone in enumerate(text.strip())
        )

    def desk_from_history(self, size, win, history):
        desk = gomoku.Desk(size, win)
        center = desk.cell_to_player(size // 2, size // 2)
        self.assertEqual(history[0], (center, gomoku.BLACK))
        desk.messages.clear()
        for place, stone in history[1:]:
            desk.move(place, stone)
            desk.messages.clear()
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

    def test_line_analysis_is_cached(self):
        line = self.line("X·XXXX·X")
        gomoku.winning_part.cache_clear()
        gomoku.winning_part(line, 4)
        gomoku.winning_part(line, 4)
        self.assertEqual(gomoku.winning_part.cache_info().hits, 1)

    def test_reaction_to_one_move(self):
        cases = (
            (5, 3, (("C3", gomoku.BLACK), ("A1", gomoku.BLACK),
                    ("B1", gomoku.BLACK)),
             ("C1", gomoku.BLACK),
             ["Ход: C1 X", "Победа: A1 B1 C1", "Следующий камень: O"]),
            (5, 3, (("C3", gomoku.BLACK), ("A1", gomoku.WHITE),
                    ("A2", gomoku.WHITE)),
             ("A3", gomoku.WHITE),
             ["Ход: A3 O", "Победа: A1 A2 A3", "Следующий камень: X"]),
            (7, 3, (("D4", gomoku.BLACK), ("D1", gomoku.BLACK),
                    ("E2", gomoku.BLACK)),
             ("F3", gomoku.BLACK),
             ["Ход: F3 X", "Победа: D1 E2 F3", "Следующий камень: O"]),
            (7, 3, (("D4", gomoku.BLACK), ("D1", gomoku.WHITE),
                    ("C2", gomoku.WHITE)),
             ("B3", gomoku.WHITE),
             ["Ход: B3 O", "Победа: D1 C2 B3", "Следующий камень: X"]),
            (5, 3, (("C3", gomoku.BLACK), ("A1", gomoku.BLACK)),
             ("E5", gomoku.WHITE),
             ["Ход: E5 O", "Следующий камень: X"]),
        )
        for size, win, history, new_move, expected in cases:
            with self.subTest(size=size, win=win, new_move=new_move):
                desk = self.desk_from_history(size, win, history)
                desk.move(*new_move)
                self.assertEqual(desk.messages, expected)

    def test_desk_state_and_computed_next_stone(self):
        desk = gomoku.Desk(5, 3)
        self.assertEqual(
            set(desk.__dict__),
            {"size", "win", "board", "history", "messages"},
        )
        self.assertEqual(desk.next_stone, gomoku.WHITE)

    def test_undo_changes_history_and_messages(self):
        desk = gomoku.Desk(5, 3)
        desk.messages.clear()
        desk.move("A1")
        desk.move("B1")
        desk.messages.clear()
        desk.undo(2)
        self.assertEqual(len(desk.history), 1)
        self.assertEqual(desk.board[2][2], gomoku.BLACK)
        self.assertEqual(
            desk.messages,
            ["Предыдущий ход: C3 X", "Следующий камень: O"],
        )

    def test_save_name_is_encoded_and_restored(self):
        name = "/:\\"
        desk = gomoku.Desk(5, 3)
        desk.move("A1")
        with tempfile.TemporaryDirectory() as folder:
            folder = Path(folder)
            with patch("gomoku.Path.cwd", return_value=folder):
                desk.messages.clear()
                desk.save(name)
                files = list(folder.glob("*.json"))
                self.assertEqual(len(files), 1)
                self.assertNotIn(name, files[0].name)
                self.assertEqual(gomoku.available_saves(), [name])
                restored = gomoku.Desk.load(name)
                data = json.loads(files[0].read_text(encoding="utf-8"))
        self.assertEqual(set(data), {"version", "size", "win", "history"})
        self.assertEqual(restored.history, desk.history)
        self.assertEqual(restored.board, desk.board)
        self.assertEqual(restored.messages[0], "Игра восстановлена")

    def test_autosave_is_restored_and_deleted(self):
        with tempfile.TemporaryDirectory() as folder:
            auto_save = Path(folder) / "auto.json"
            with patch("gomoku.AUTO_SAVE", auto_save):
                desk = gomoku.Desk(5, 3)
                desk.move("A1")
                desk.save_auto()
                restored = gomoku.Desk.load(size=15, win=5)
                self.assertEqual(restored.size, 5)
                self.assertFalse(auto_save.exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
