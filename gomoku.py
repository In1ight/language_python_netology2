import argparse
import json
import string
import sys
from pathlib import Path
from typing import NamedTuple

EMPTY = "·"
X = "X"
O = "O"
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
AUTO_SAVE = Path(__file__).with_name("gomoku_autosave.json")
HELP = """Команды:
  q          выйти
  sq         сохранить игру автоматически и выйти
  ?          показать справку
  =          начать новую игру
  -          отменить последний ход
  -N         отменить N последних ходов
  b2         поставить очередной камень
  c3 x       поставить указанный камень X или O
  s имя      сохранить игру в JSON-файл
  l имя      загрузить игру из JSON-файла
  l          показать доступные сохранения
"""


class Move(NamedTuple):
    row: int
    column: int
    stone: str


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
            return chain
    return []


class Desk:
    def __init__(self, size=15, win=5):
        self.size = size
        self.win = win
        self.board = []
        self.history = []
        self.next_stone = O
        self.note = ""
        self.start()

    def start(self):
        self.board = [[EMPTY for _ in range(self.size)] for _ in range(self.size)]
        center = self.size // 2
        first = Move(center, center, X)
        self.board[center][center] = X
        self.history = [first]
        self.next_stone = O
        self.note = f"Первый ход: {self.cell_to_player(center, center)} {X}"

    def show(self):
        width = len(str(self.size))
        letters = " " * (width + 2) + " ".join(string.ascii_uppercase[:self.size])
        rows = "\n".join(
            f"{number:>{width}}  {' '.join(row)}  {number}"
            for number, row in enumerate(self.board, 1)
        )
        print(letters)
        print(rows)
        print(letters)

    def player_to_cell(self, place):
        place = place.strip().upper()
        if len(place) < 2 or place[0] not in string.ascii_uppercase:
            raise ValueError("неверные координаты")
        column = string.ascii_uppercase.index(place[0])
        row = int(place[1:]) - 1
        if not (0 <= row < self.size and 0 <= column < self.size):
            raise ValueError("координаты вне поля")
        return row, column

    def cell_to_player(self, row, column):
        return f"{string.ascii_uppercase[column]}{row + 1}"

    def move(self, place, stone=None):
        row, column = self.player_to_cell(place)
        name = self.cell_to_player(row, column)
        if self.board[row][column] != EMPTY:
            return f"Ячейка {name} уже занята"
        stone = (stone or self.next_stone).upper()
        if stone not in (X, O):
            raise ValueError("камень должен быть X или O")
        move = Move(row, column, stone)
        self.board[row][column] = stone
        self.history.append(move)
        self.next_stone = O if stone == X else X
        line = self.find_win_line()
        if line:
            cells = " ".join(self.cell_to_player(item.row, item.column) for item in line)
            return f"Победа: {cells}"
        return f"Ход: {name} {stone}"

    def inside(self, row, column):
        return 0 <= row < self.size and 0 <= column < self.size

    def find_win_line(self):
        if not self.history:
            return []
        last = self.history[-1]
        for row_step, column_step in DIRECTIONS:
            line = []
            for shift in range(1 - self.win, self.win):
                row = last.row + row_step * shift
                column = last.column + column_step * shift
                if self.inside(row, column):
                    line.append(Move(row, column, self.board[row][column]))
            result = winning_part(line, self.win)
            if result:
                return result
        return []

    def undo(self, count=1):
        count = min(count, len(self.history) - 1)
        if count < 1:
            return "Центральный ход отменить нельзя"
        for _ in range(count):
            move = self.history.pop()
            self.board[move.row][move.column] = EMPTY
        previous = self.history[-1]
        self.next_stone = O if previous.stone == X else X
        place = self.cell_to_player(previous.row, previous.column)
        return f"Предыдущий ход: {place} {previous.stone}"

    def save(self, name):
        path = save_path(name)
        data = {
            "size": self.size,
            "win": self.win,
            "board": self.board,
            "history": [move._asdict() for move in self.history],
            "next_stone": self.next_stone,
        }
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        return path

    @staticmethod
    def load(name):
        path = save_path(name)
        data = json.loads(path.read_text(encoding="utf-8"))
        size, win, board, history, next_stone = validate_save(data)
        desk = Desk(size, win)
        desk.board = board
        desk.history = history
        desk.next_stone = next_stone
        desk.note = "Игра восстановлена"
        return desk


def save_path(name):
    path = Path(name)
    if path.suffix.lower() == ".json":
        return path.with_suffix(".json")
    return Path(f"{path}.json")


def validate_save(data):
    try:
        size = data["size"]
        win = data["win"]
        board = data["board"]
        raw_history = data["history"]
        next_stone = data["next_stone"]
    except (TypeError, KeyError) as error:
        raise ValueError("в сохранении не хватает данных") from error

    if not isinstance(size, int) or not 3 <= size <= 25 or size % 2 == 0:
        raise ValueError("неверный размер поля в сохранении")
    if not isinstance(win, int) or not 3 <= win <= 5 or win > size:
        raise ValueError("неверная длина цепочки в сохранении")
    if not isinstance(board, list) or len(board) != size:
        raise ValueError("неверное поле в сохранении")

    for row in board:
        if not isinstance(row, list) or len(row) != size:
            raise ValueError("неверное поле в сохранении")
        for cell in row:
            if cell not in (EMPTY, X, O):
                raise ValueError("неверные символы в сохранении")

    if not isinstance(raw_history, list):
        raise ValueError("неверная история в сохранении")
    history = []
    used_cells = set()
    for item in raw_history:
        try:
            move = Move(**item)
        except (TypeError, KeyError):
            raise ValueError("неверная история в сохранении") from None
        if not isinstance(move.row, int) or not isinstance(move.column, int):
            raise ValueError("неверный ход в сохранении")
        if not (0 <= move.row < size and 0 <= move.column < size):
            raise ValueError("неверный ход в сохранении")
        if move.stone not in (X, O):
            raise ValueError("неверный ход в сохранении")
        cell = (move.row, move.column)
        if cell in used_cells:
            raise ValueError("повторный ход в сохранении")
        used_cells.add(cell)
        history.append(move)

    center = size // 2
    if not history or history[0] != Move(center, center, X):
        raise ValueError("неверный первый ход в сохранении")
    for move in history:
        if board[move.row][move.column] != move.stone:
            raise ValueError("позиция и история не совпадают")
    occupied = set()
    for row in range(size):
        for column in range(size):
            if board[row][column] != EMPTY:
                occupied.add((row, column))
    if occupied != used_cells:
        raise ValueError("позиция и история не совпадают")
    expected_next = O if history[-1].stone == X else X
    if next_stone != expected_next:
        raise ValueError("неверная очередь хода")
    return size, win, board, history, next_stone


def available_saves():
    auto_name = AUTO_SAVE.resolve()
    names = []
    for path in Path.cwd().glob("*.json"):
        if path.resolve() == auto_name:
            continue
        try:
            Desk.load(path)
            names.append(path.name)
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    return sorted(names)


def read_args(argv=None):
    parser = argparse.ArgumentParser(description="Консольная игра Гомоку")
    parser.add_argument("-s", type=int, choices=range(3, 26, 2), default=15,
                        help="размер поля")
    parser.add_argument("-w", type=int, choices=range(3, 6), default=5,
                        help="длина победной цепочки")
    args = parser.parse_args(argv)
    if args.w > args.s:
        parser.error("длина победной цепочки не может быть больше поля")
    return args


def desk_at_start(args, use_auto_save):
    if AUTO_SAVE.exists():
        try:
            if use_auto_save:
                return Desk.load(AUTO_SAVE)
        except (OSError, ValueError):
            print("Автосохранение повреждено и пропущено")
        finally:
            AUTO_SAVE.unlink(missing_ok=True)
    return Desk(args.s, args.w)


def play(desk):
    while True:
        desk.show()
        try:
            parts = input(f"{desk.note}\n> ").split()
            if not parts:
                continue
            parts[0] = parts[0].lower()
            match parts:
                case ["q"]:
                    break
                case ["sq"]:
                    desk.save(AUTO_SAVE)
                    break
                case ["?"]:
                    print(HELP)
                case ["="]:
                    desk.start()
                case [command] if command.startswith("-"):
                    count = 1 if command == "-" else int(command[1:])
                    desk.note = desk.undo(count)
                case ["s", name]:
                    path = desk.save(name)
                    desk.note = f"Сохранено: {path}"
                case ["l", name]:
                    desk = Desk.load(name)
                case ["l"]:
                    names = available_saves()
                    print("Сохранения:", ", ".join(names) if names else "нет")
                case [place]:
                    desk.note = desk.move(place)
                case [place, stone]:
                    desk.note = desk.move(place, stone)
                case _:
                    print(HELP)
        except (EOFError, KeyboardInterrupt):
            print()
            break
        except (ValueError, OSError) as error:
            print(f"Ошибка: {error}")
    return desk


def main(argv=None):
    args = read_args(argv)
    if argv is None:
        use_auto_save = len(sys.argv) == 1
    else:
        use_auto_save = len(argv) == 0
    desk = desk_at_start(args, use_auto_save)
    play(desk)


if __name__ == "__main__":
    main()
