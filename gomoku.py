import json
import string
from base64 import b32decode, b32encode
from functools import cache
from pathlib import Path
from typing import NamedTuple

EMPTY = "·"
BLACK = "X"
WHITE = "O"
STONES = (BLACK, WHITE)
COLUMNS = string.ascii_uppercase.replace("I", "")
DEFAULT_SIZE = 15
MIN_SIZE = 3
MAX_SIZE = 25
DEFAULT_WIN = 5
MIN_WIN = 3
MAX_WIN = 5
DATA_VERSION = 1
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
AUTO_SAVE = Path(__file__).with_name("gomoku_autosave.json")
HELP = f"""Команды:
  q          выйти
  sq         сохранить игру автоматически и выйти
  ?          показать справку
  =          начать новую игру
  -          отменить последний ход
  -N         отменить N последних ходов
  b2         поставить очередной камень
  c3 {BLACK}       поставить указанный камень {BLACK} или {WHITE}
  s имя      сохранить игру
  l имя      загрузить игру
  l          показать доступные сохранения
Команды, координаты и камни можно вводить в любом регистре.
"""


class Move(NamedTuple):
    row: int
    column: int
    stone: str


@cache
def winning_part(line, length):
    chain = []
    for move in line:
        if move.stone == EMPTY:
            chain = []
        elif not chain or chain[-1].stone == move.stone:
            chain.append(move)
        else:
            chain = [move]
        if len(chain) == length:
            return tuple(chain)
    return ()


class Desk:
    HEADERS = {
        size: " " * (len(str(size)) + 1) + " ".join(COLUMNS[:size])
        for size in range(MIN_SIZE, MAX_SIZE + 1, 2)
    }
    ROW_FORMATS = {
        size: ("{} " * size).rstrip()
        for size in range(MIN_SIZE, MAX_SIZE + 1, 2)
    }

    def __init__(self, size=DEFAULT_SIZE, win=DEFAULT_WIN):
        self.size = size
        self.WIN = win
        self.board = []
        self.history = []
        self.messages = []
        self.start()

    def start(self):
        self.board = [[EMPTY for _ in range(self.size)] for _ in range(self.size)]
        center = self.size // 2
        first = Move(center, center, BLACK)
        self.board[center][center] = first.stone
        self.history = [first]
        self.messages = [
            f"Цель игры: {self.WIN} в ряд",
            self.last_move_message("Первый ход"),
            self.next_stone_message(),
        ]

    @property
    def next_stone(self):
        return WHITE if self.history[-1].stone == BLACK else BLACK

    def next_stone_message(self):
        return f"Следующий камень: {self.next_stone}"

    def last_move_message(self, title="Последний ход"):
        move = self.history[-1]
        place = self.cell_to_player(move.row, move.column)
        return f"{title}: {place} {move.stone}"

    def show(self):
        width = len(str(self.size))
        rows = (
            f"{number:>{width}} {self.ROW_FORMATS[self.size].format(*row)} {number}"
            for number, row in enumerate(self.board, 1)
        )
        print(
            self.HEADERS[self.size],
            *rows,
            self.HEADERS[self.size],
            *self.messages,
            sep="\n",
        )
        self.messages.clear()

    def player_to_cell(self, place):
        place = place.strip().upper()
        if len(place) < 2 or place[0] not in COLUMNS:
            raise ValueError("неверные координаты")
        column = COLUMNS.index(place[0])
        row = int(place[1:]) - 1
        if not self.inside(row, column):
            raise ValueError("координаты вне поля")
        return row, column, self.cell_to_player(row, column)

    def cell_to_player(self, row, column):
        return f"{COLUMNS[column]}{row + 1}"

    def move(self, place, stone=None):
        if self.find_win_line():
            self.messages.append("Игра уже окончена: есть победитель")
            return
        if len(self.history) == self.size * self.size:
            self.messages.append("Игра окончена: свободных ячеек нет")
            return
        row, column, place = self.player_to_cell(place)
        if self.board[row][column] != EMPTY:
            self.messages.append(f"Ячейка {place} уже занята")
            return
        stone = (stone or self.next_stone).upper()
        if stone not in STONES:
            raise ValueError(f"камень должен быть {BLACK} или {WHITE}")
        move = Move(row, column, stone)
        self.board[row][column] = stone
        self.history.append(move)
        self.messages.append(f"Ход: {place} {stone}")
        if line := self.find_win_line():
            cells = " ".join(self.cell_to_player(item.row, item.column) for item in line)
            self.messages.append(f"Победа: {cells}")
        self.messages.append(self.next_stone_message())

    def inside(self, row, column):
        return 0 <= row < self.size and 0 <= column < self.size

    def find_win_line(self):
        last = self.history[-1]
        for row_step, column_step in DIRECTIONS:
            line = tuple(
                Move(row, column, self.board[row][column])
                for shift in range(1 - self.WIN, self.WIN)
                if self.inside(
                    row := last.row + row_step * shift,
                    column := last.column + column_step * shift,
                )
            )
            if result := winning_part(line, self.WIN):
                return result
        return []

    def undo(self, count=1):
        count = min(count, len(self.history) - 1)
        if count < 1:
            self.messages.append("Центральный ход отменить нельзя")
            return
        for move in self.history[-count:]:
            self.board[move.row][move.column] = EMPTY
        del self.history[-count:]
        self.messages.extend([
            self.last_move_message("Предыдущий ход"),
            self.next_stone_message(),
        ])

    def save_data(self, path):
        data = {
            "version": DATA_VERSION,
            "size": self.size,
            "win": self.WIN,
            "history": self.history,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save(self, name):
        self.save_data(save_path(name))
        self.messages.append(f"Сохранено: {name}")

    def save_auto(self):
        self.save_data(AUTO_SAVE)

    @staticmethod
    def load(name=None, size=None, win=None):
        if name is None and (size is not None or win is not None):
            AUTO_SAVE.unlink(missing_ok=True)
            return Desk(size or DEFAULT_SIZE, win or DEFAULT_WIN)
        path = AUTO_SAVE if name is None else save_path(name)
        if not path.exists():
            if name is None:
                return Desk(DEFAULT_SIZE, DEFAULT_WIN)
            raise ValueError("сохранение не найдено")
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if data.get("version") != DATA_VERSION:
                raise ValueError("неподдерживаемая версия сохранения")
            desk = Desk(data["size"], data["win"])
            desk.board = [[EMPTY for _ in range(desk.size)] for _ in range(desk.size)]
            desk.history = []
            for move in map(Move._make, data["history"]):
                desk.board[move.row][move.column] = move.stone
                desk.history.append(move)
                if desk.find_win_line():
                    break
            desk.messages = [
                "Игра восстановлена",
                f"Цель игры: {desk.WIN} в ряд",
                desk.last_move_message(),
                desk.next_stone_message(),
            ]
            return desk
        finally:
            if name is None:
                path.unlink(missing_ok=True)


def save_path(name):
    encoded = b32encode(str(name).encode("utf-8")).decode("ascii")
    return Path.cwd() / f"{encoded}.json"


def available_saves():
    names = []
    for path in Path.cwd().glob("*.json"):
        if path.resolve() == AUTO_SAVE.resolve():
            continue
        try:
            name = b32decode(path.stem).decode("utf-8")
            data = json.loads(path.read_text(encoding="utf-8"))
            names.append((
                name,
                data["size"],
                data["win"],
                len(data["history"]),
            ))
        except (ValueError, UnicodeDecodeError, KeyError, TypeError, OSError,
                json.JSONDecodeError):
            pass
    return sorted(names, key=lambda item: item[0])


def main(size, win, restore=True):
    desk = Desk.load() if restore else Desk.load(size=size, win=win)
    while True:
        try:
            desk.show()
            text = input("> ").strip()
            if not text:
                continue
            parts = text.split(maxsplit=1)
            command = parts[0].lower()
            argument = parts[1] if len(parts) == 2 else ""
            match command, argument:
                case "q", "":
                    break
                case "sq", "":
                    desk.save_auto()
                    break
                case "?", "":
                    print(HELP)
                case "=", "":
                    desk.start()
                case command, "" if command.startswith("-"):
                    count = 1 if command == "-" else int(command[1:])
                    desk.undo(count)
                case "s", name if name:
                    desk.save(name)
                case "l", name if name:
                    desk = Desk.load(name)
                case "l", "":
                    saves = available_saves()
                    if saves:
                        desk.messages.append("Сохранения:")
                        desk.messages.extend(
                            f"  {name}: поле {size}×{size}, победа {win}, ходов {moves}"
                            for name, size, win, moves in saves
                        )
                    else:
                        desk.messages.append("Сохранений нет")
                case place, "":
                    desk.move(place)
                case place, stone:
                    desk.move(place, stone)
                case _:
                    print(HELP)
        except EOFError:
            break
        except Exception as error:
            desk.messages.append(f"Ошибка: {error}")
    return desk


if __name__ == "__main__":
    import argparse
    import sys

    def odd_size(text):
        value = int(text)
        if value not in range(MIN_SIZE, MAX_SIZE + 1, 2):
            raise ValueError(
                f"размер должен быть нечётным числом от {MIN_SIZE} до {MAX_SIZE}"
            )
        return value

    def win_size(text):
        value = int(text)
        if not MIN_WIN <= value <= MAX_WIN:
            raise ValueError(
                f"длина победы должна быть от {MIN_WIN} до {MAX_WIN}"
            )
        return value

    parser = argparse.ArgumentParser(description="Консольная игра Гомоку")
    parser.add_argument("-s", type=odd_size, default=DEFAULT_SIZE, help="размер поля")
    parser.add_argument("-w", type=win_size, default=None,
                        help="длина победной цепочки")
    args = parser.parse_args()
    win = args.w if args.w is not None else min(DEFAULT_WIN, args.s)
    if win > args.s:
        parser.error("длина победной цепочки не может быть больше поля")
    has_parameters = len(sys.argv) > 1
    main(args.s, win, restore=not has_parameters)
