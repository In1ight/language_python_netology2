import argparse
import json
import string
import sys
from base64 import b32decode, b32encode
from binascii import Error as Base32Error
from hashlib import sha256
from pathlib import Path
from typing import NamedTuple

EMPTY = "·"
STONES = ("X", "O")
COLUMNS = string.ascii_uppercase
DEFAULT_SIZE = 15
MIN_SIZE = 3
MAX_SIZE = 25
DEFAULT_WIN = 5
MIN_WIN = 3
MAX_WIN = 5
DATA_VERSION = 1
MAX_SAVE_BYTES = 1_000_000
DIRECTIONS = ((0, 1), (1, 0), (1, 1), (1, -1))
AUTO_SAVE = Path(__file__).with_name("gomoku_autosave.json")
SAVE_FOLDER = ".gomoku_saves"
SAVE_INDEX = "names.json"
HELP = f"""Команды:
  q          выйти
  sq         сохранить игру автоматически и выйти
  ?          показать справку
  =          начать новую игру
  -          отменить последний ход
  -N         отменить N последних ходов
  b2         поставить очередной камень
  c3 {STONES[0]}       поставить указанный камень {STONES[0]} или {STONES[1]}
  s имя      сохранить игру
  l имя      загрузить игру
  l          показать доступные сохранения
Команды, координаты и камни можно вводить в любом регистре.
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
    headers = {
        size: " " * (len(str(size)) + 2) + " ".join(COLUMNS[:size])
        for size in range(MIN_SIZE, MAX_SIZE + 1, 2)
    }
    row_formats = {
        size: ("{} " * size).rstrip()
        for size in range(MIN_SIZE, MAX_SIZE + 1, 2)
    }

    def __init__(self, size=DEFAULT_SIZE, win=DEFAULT_WIN):
        self.size = size
        self.win = win
        self.board = []
        self.history = []
        self.start()

    def start(self):
        self.board = [[EMPTY for _ in range(self.size)] for _ in range(self.size)]
        center = self.size // 2
        first = Move(center, center, STONES[0])
        self.board[center][center] = first.stone
        self.history = [first]

    @property
    def next_stone(self):
        return STONES[1] if self.history[-1].stone == STONES[0] else STONES[0]

    def last_move_message(self, title="Последний ход"):
        move = self.history[-1]
        place = self.cell_to_player(move.row, move.column)
        return f"{title}: {place} {move.stone}"

    def show(self):
        width = len(str(self.size))
        rows = (
            f"{number:>{width}}  {self.row_formats[self.size].format(*row)}  {number}"
            for number, row in enumerate(self.board, 1)
        )
        print(self.headers[self.size], *rows, self.headers[self.size], sep="\n")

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
        row, column, place = self.player_to_cell(place)
        if self.board[row][column] != EMPTY:
            return [f"Ячейка {place} уже занята"]
        stone = (stone or self.next_stone).upper()
        if stone not in STONES:
            raise ValueError(f"камень должен быть {STONES[0]} или {STONES[1]}")
        move = Move(row, column, stone)
        self.board[row][column] = stone
        self.history.append(move)
        messages = [f"Ход: {place} {stone}"]
        if line := self.find_win_line():
            cells = " ".join(self.cell_to_player(item.row, item.column) for item in line)
            messages.append(f"Победа: {cells}")
        return messages

    def inside(self, row, column):
        return 0 <= row < self.size and 0 <= column < self.size

    def find_win_line(self):
        for last in reversed(self.history):
            for row_step, column_step in DIRECTIONS:
                line = [
                    Move(row, column, self.board[row][column])
                    for shift in range(1 - self.win, self.win)
                    if self.inside(
                        row := last.row + row_step * shift,
                        column := last.column + column_step * shift,
                    )
                ]
                if result := winning_part(line, self.win):
                    return result
        return []

    def undo(self, count=1):
        count = min(count, len(self.history) - 1)
        if count < 1:
            return "Центральный ход отменить нельзя"
        removed = self.history[-count:]
        del self.history[-count:]
        for move in removed:
            self.board[move.row][move.column] = EMPTY
        return self.last_move_message("Предыдущий ход")

    def save_data(self, path):
        data = {
            "version": DATA_VERSION,
            "size": self.size,
            "win": self.win,
            "history": self.history,
        }
        if path == AUTO_SAVE:
            if path.is_symlink():
                raise OSError("автосохранение не должно быть ссылкой")
        else:
            prepare_save_path(path)
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")

    def save(self, name):
        self.save_data(save_path(name))
        remember_name(name)

    def save_auto(self):
        self.save_data(AUTO_SAVE)

    @staticmethod
    def load(name=None, size=DEFAULT_SIZE, win=DEFAULT_WIN, restore_auto=True):
        path = AUTO_SAVE if name is None else save_path(name)
        if name is None and not restore_auto:
            remove_auto_save(path)
            return Desk(size, win)
        if name is None and not path.exists() and not path.is_symlink():
            return Desk(size, win)
        try:
            data, history = read_save_data(path)
            desk = Desk(data["size"], data["win"])
            desk.board = [[EMPTY for _ in range(desk.size)] for _ in range(desk.size)]
            desk.history = history
            for move in desk.history:
                desk.board[move.row][move.column] = move.stone
            return desk
        except (OSError, ValueError, KeyError, TypeError,
                json.JSONDecodeError, RecursionError) as error:
            if name is None:
                return Desk(size, win)
            raise ValueError("повреждённое сохранение") from error
        finally:
            if name is None:
                remove_auto_save(path)


def encode_name(name):
    name = str(name)
    if not name or not name.isprintable():
        raise ValueError("имя должно состоять из печатных символов")
    return b32encode(name.encode("utf-8")).decode("ascii").rstrip("=")


def decode_name(code):
    padding = "=" * (-len(code) % 8)
    return b32decode(code + padding).decode("utf-8")


def save_path(name):
    root = Path.cwd() / SAVE_FOLDER
    digest = sha256(str(name).encode("utf-8")).digest()
    key = b32encode(digest).decode("ascii").rstrip("=")
    return root / f"{key}.json"


def prepare_save_path(path):
    root = Path.cwd() / SAVE_FOLDER
    if root.is_symlink():
        raise OSError("папка сохранений не должна быть ссылкой")
    root.mkdir(exist_ok=True)
    current = root
    for part in path.relative_to(root).parts[:-1]:
        current /= part
        if current.is_symlink():
            raise OSError("папка сохранения не должна быть ссылкой")
        current.mkdir(exist_ok=True)
    if path.is_symlink():
        raise OSError("файл сохранения не должен быть ссылкой")


def remove_auto_save(path):
    try:
        if path.is_dir() and not path.is_symlink():
            path.rmdir()
        else:
            path.unlink(missing_ok=True)
    except OSError:
        pass


def remember_name(name):
    root = Path.cwd() / SAVE_FOLDER
    index = root / SAVE_INDEX
    if index.is_symlink():
        raise OSError("список сохранений не должен быть ссылкой")
    try:
        names = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError):
        names = {}
    if not isinstance(names, dict):
        names = {}
    names[save_path(name).stem] = encode_name(name)
    index.write_text(json.dumps(names, indent=2), encoding="utf-8")


def read_save_data(path):
    root = Path.cwd() / SAVE_FOLDER
    if path != AUTO_SAVE and root.is_symlink():
        raise OSError("папка сохранений не должна быть ссылкой")
    if path.is_symlink():
        raise OSError("сохранение не должно быть ссылкой")
    if path.stat().st_size > MAX_SAVE_BYTES:
        raise ValueError("слишком большой файл сохранения")
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("version") != DATA_VERSION:
        raise ValueError("неподдерживаемая версия сохранения")
    size = data["size"]
    win = data["win"]
    if type(size) is not int or size not in range(MIN_SIZE, MAX_SIZE + 1, 2):
        raise ValueError("неверный размер поля")
    if type(win) is not int or not MIN_WIN <= win <= min(MAX_WIN, size):
        raise ValueError("неверная длина победы")
    raw_history = data["history"]
    if not isinstance(raw_history, list) or not 1 <= len(raw_history) <= size * size:
        raise ValueError("пустая история")
    history = []
    used_cells = set()
    for raw_move in raw_history:
        move = Move(*raw_move)
        if not isinstance(move.row, int) or not isinstance(move.column, int):
            raise ValueError("неверные координаты хода")
        if move.stone not in STONES:
            raise ValueError("неверный камень")
        if not (0 <= move.row < size and 0 <= move.column < size):
            raise ValueError("неверные координаты хода")
        cell = (move.row, move.column)
        if cell in used_cells:
            raise ValueError("повторный ход")
        used_cells.add(cell)
        history.append(move)
    center = size // 2
    if history[0] != Move(center, center, STONES[0]):
        raise ValueError("неверный первый ход")
    return data, history


def available_saves():
    root = Path.cwd() / SAVE_FOLDER
    if not root.exists() or root.is_symlink():
        return []
    index = root / SAVE_INDEX
    if not index.exists() or index.is_symlink():
        return []
    try:
        saved_names = json.loads(index.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError, json.JSONDecodeError, RecursionError):
        return []
    if not isinstance(saved_names, dict):
        return []
    names = []
    for key, code in saved_names.items():
        try:
            name = decode_name(code)
            if key != save_path(name).stem:
                continue
            read_save_data(root / f"{key}.json")
            names.append(name)
        except (OSError, ValueError, KeyError, TypeError, RecursionError,
                json.JSONDecodeError, Base32Error, UnicodeDecodeError):
            pass
    return sorted(names)


def odd_size(text):
    value = int(text)
    if value not in range(MIN_SIZE, MAX_SIZE + 1, 2):
        raise argparse.ArgumentTypeError(
            f"размер должен быть нечётным числом от {MIN_SIZE} до {MAX_SIZE}"
        )
    return value


def win_size(text, board_size=MAX_SIZE):
    value = int(text)
    if not MIN_WIN <= value <= min(MAX_WIN, board_size):
        raise argparse.ArgumentTypeError(
            f"длина победы должна быть от {MIN_WIN} до {min(MAX_WIN, board_size)}"
        )
    return value


def read_args(argv=None):
    values = sys.argv[1:] if argv is None else argv
    size_parser = argparse.ArgumentParser(add_help=False)
    size_parser.add_argument("-s", type=odd_size, default=DEFAULT_SIZE)
    known, _ = size_parser.parse_known_args(values)

    parser = argparse.ArgumentParser(description="Консольная игра Гомоку")
    default_win = min(DEFAULT_WIN, known.s)
    parser.add_argument("-s", type=odd_size, default=DEFAULT_SIZE, help="размер поля")
    parser.add_argument("-w", type=lambda text: win_size(text, known.s),
                        default=default_win, help="длина победной цепочки")
    return parser.parse_args(values)


def next_stone_message(desk):
    return f"Следующий камень: {desk.next_stone}"


def play(desk):
    title = "Первый ход" if len(desk.history) == 1 else "Последний ход"
    messages = [desk.last_move_message(title), next_stone_message(desk)]
    while True:
        desk.show()
        if messages:
            print(*messages, sep="\n")
            messages.clear()
        try:
            text = input("> ").lstrip()
            if not text:
                continue
            parts = text.split(maxsplit=1)
            command = parts[0].lower()
            rest = parts[1] if len(parts) == 2 else ""
            has_argument = len(parts) == 2
            match command, rest:
                case "q", "":
                    break
                case "sq", "":
                    desk.save_auto()
                    break
                case "?", "":
                    print(HELP)
                case "=", "":
                    desk.start()
                    messages.extend([
                        desk.last_move_message("Первый ход"),
                        next_stone_message(desk),
                    ])
                case command, "" if command.startswith("-"):
                    count = 1 if command == "-" else int(command[1:])
                    messages.extend([desk.undo(count), next_stone_message(desk)])
                case "s", name if has_argument:
                    desk.save(name)
                    messages.append(f"Сохранено: {name}")
                case "l", name if has_argument:
                    desk = Desk.load(name)
                    messages.extend([
                        "Игра восстановлена",
                        desk.last_move_message(),
                        next_stone_message(desk),
                    ])
                case "l", "":
                    names = available_saves()
                    if names:
                        messages.append("Сохранения:")
                        messages.extend(f"- {name}" for name in names)
                    else:
                        messages.append("Сохранений нет")
                case place, "":
                    messages.extend(desk.move(place))
                    messages.append(next_stone_message(desk))
                case place, stone:
                    messages.extend(desk.move(place, stone.strip()))
                    messages.append(next_stone_message(desk))
                case _:
                    print(HELP)
        except EOFError:
            break
        except (ValueError, OSError, KeyError, TypeError, json.JSONDecodeError) as error:
            messages.append(f"Ошибка: {error}")
    return desk


def main(argv=None):
    args = read_args(argv)
    has_parameters = sys.argv[1:] if argv is None else argv
    play(Desk.load(
        size=args.s,
        win=args.w,
        restore_auto=not has_parameters,
    ))


if __name__ == "__main__":
    main()
