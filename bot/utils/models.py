import logging
from dataclasses import dataclass, field
from datetime import date, timedelta
from typing import Any

from bot.config import (aliases, DEFAULT, configure_logging, NOT_RESOLVED, PLUS, MINUS,
                        GAME, DAY, WEEKDAY, TIME, NUMERALS, OTHER,
                        FROM, UNTIL, AT, FOR, HOUR, HOURS)


logger = logging.getLogger(__name__)

# Категории из aliases.json, значения которых записаны числами
NUMERIC_CATEGORIES = (DAY, WEEKDAY, TIME, NUMERALS)
# Все группы псевдонимов, среди которых ищем слова
ALIAS_GROUPS = (GAME, DAY, WEEKDAY, TIME, NUMERALS, OTHER)
# Слова, обозначающие длительность игры: «час», «часа», «часиков» и т.п.
HOUR_WORDS = frozenset(aliases[OTHER][HOUR] + aliases[OTHER][HOURS])
# Знаки, которые пользователи ставят вокруг слов и которые не несут смысла
PUNCTUATION = '.,;:!?"«»()'


def _clean_word(word: str) -> str:
    """Убирает знаки препинания, которые пользователь поставил вокруг слова."""
    return word.strip(PUNCTUATION)


def _build_alias_index() -> dict[str, list[tuple[str, Any]]]:
    """Собирает обратный словарь «слово → все его значения» из aliases.json."""
    alias_index: dict[str, list[tuple[str, Any]]] = {}
    for category in ALIAS_GROUPS:
        for raw_value, words in aliases[category].items():
            value = int(raw_value) if category in NUMERIC_CATEGORIES else raw_value
            for word in words:
                alias_index.setdefault(word.lower(), []).append((category, value))
    return alias_index


ALIAS_INDEX = _build_alias_index()


def resolve_alias(word: str, preferred_categories: tuple[str, ...] = ()) -> tuple[str, Any]:
    """Ищет слово в словаре псевдонимов и возвращает пару «категория → значение».

    Одно слово может значить разное: «9» — это и 21 час, и число 9,
    «час» — и 13 часов, и единица длительности. Параметр preferred_categories
    задаёт, каким категориям отдать приоритет в текущем контексте.
    """
    matches = ALIAS_INDEX.get(word.lower())
    if not matches:
        return NOT_RESOLVED, word

    for category in preferred_categories:
        for match_category, match_value in matches:
            if match_category == category:
                return match_category, match_value

    # Без контекста берём последнее совпадение — так числительные перекрывают
    # время, а «час» из группы other перекрывает «час» из группы time.
    return matches[-1]


def resolve_duration(words: list[str], position: int) -> tuple[int, int | None]:
    """Разбирает «час», «пару часиков», «3 часа» начиная с позиции position.

    Возвращает позицию, с которой нужно продолжить разбор, и длительность в часах.
    Если длительность не распознана, позиция не сдвигается — слово разберётся дальше.
    """
    if position >= len(words):
        return position, None

    word = _clean_word(words[position])
    if word in HOUR_WORDS:
        # «реди на час» — играем один час
        return position + 1, 1

    numeral_category, numeral_value = resolve_alias(word, (NUMERALS,))
    if numeral_category != NUMERALS:
        return position, None

    hours_word_position = position + 1
    if hours_word_position < len(words) and _clean_word(words[hours_word_position]) in HOUR_WORDS:
        return hours_word_position + 1, numeral_value

    # Число без слова «час» — не длительность, пусть его разберёт основной цикл
    return position, None


@dataclass
class ResolvedMessage:
    game: str | None = None
    day: int | None = None
    weekday: int | None = None
    ready_from: int | None = None
    ready_until: int | None = None
    ready_at: int | None = None
    ready_for: int | None = None
    not_resolved: list[str] = field(default_factory=list)

    @property
    def requested_game(self) -> str | None:
        """Игра, которую явно указал игрок, или None, если он её не называл."""
        if self.game:
            return self.game
        if self.not_resolved:
            # Незнакомое слово считаем названием игры
            return self.not_resolved[0]
        return None

    @classmethod
    def from_list(cls, words: list[str] | None) -> 'ResolvedMessage':
        """Разбирает список слов в игру, день, время начала и длительность игры."""
        words = words or []
        logger.debug(f'Распознаю параметры: {words}')
        message = cls()
        position = 0

        while position < len(words):
            word = _clean_word(words[position])
            if not word:
                position += 1
                continue

            category, value = resolve_alias(word)

            if category == OTHER and value in (FROM, UNTIL):
                # «с 9», «до 12»: число после предлога — час начала или конца игры
                position += 1
                if position < len(words):
                    next_word = _clean_word(words[position])
                    time_category, time_value = resolve_alias(next_word, (TIME,))
                    if time_category == TIME:
                        if value == FROM:
                            message.ready_from = time_value
                        else:
                            message.ready_until = time_value
                    else:
                        message.not_resolved.append(next_word)
                position += 1
                continue

            if category == OTHER and value == AT:
                # «в 19» — время начала, «в четверг» — день недели
                position += 1
                if position < len(words):
                    next_word = _clean_word(words[position])
                    next_category, next_value = resolve_alias(next_word, (TIME, WEEKDAY, DAY))
                    if next_category == TIME:
                        message.ready_at = next_value
                    elif next_category == WEEKDAY:
                        message.weekday = next_value
                    elif next_category == DAY:
                        message.day = next_value
                    else:
                        message.not_resolved.append(next_word)
                position += 1
                continue

            if category == OTHER and value == FOR:
                # «на пару часиков», «на 3 часа» — сколько играем
                position, duration_hours = resolve_duration(words, position + 1)
                if duration_hours is not None:
                    message.ready_for = duration_hours
                continue

            if category == OTHER and value in (HOUR, HOURS):
                # Слово «час/часа» без числа ничего не значит
                position += 1
                continue

            if category in (TIME, NUMERALS):
                # Одиночное число без предлога («реди 9») считаем часом начала
                time_category, time_value = resolve_alias(word, (TIME,))
                if time_category == TIME:
                    message.ready_at = time_value
                else:
                    message.not_resolved.append(word)
                position += 1
                continue

            if category == NOT_RESOLVED:
                message.not_resolved.append(value)
            else:
                setattr(message, category, value)
            position += 1

        logger.info(f'Распознано {message} из {words}')
        return message


@dataclass
class ReadyMessage:
    game: str
    day: str
    ready_from: int | None = None
    ready_until: int | None = None

    def __post_init__(self):
        # Незаданное время заменяем значением по умолчанию из aliases.json
        if self.ready_from is None:
            self.ready_from = DEFAULT['ready_from']
        if self.ready_until is None:
            self.ready_until = DEFAULT['ready_until']

    @classmethod
    def from_defaults(cls) -> 'ReadyMessage':
        """Готовность по умолчанию: текущий день и игра из aliases.json."""
        return cls(game=DEFAULT['game'], day=_make_datestr(ResolvedMessage()))

    @classmethod
    def from_resolved(cls, message: ResolvedMessage) -> 'ReadyMessage':
        ready_from = message.ready_from if message.ready_from is not None else message.ready_at
        if ready_from is None:
            ready_from = DEFAULT['ready_from']
        ready_until = message.ready_until
        if ready_until is None and message.ready_for:
            # Длительность «на 3 часа» превращаем в час окончания игры
            ready_until = ready_from + message.ready_for
        game = message.requested_game or DEFAULT['game']
        ready_message = cls(game=game,
                            day=_make_datestr(message),
                            ready_from=ready_from,
                            ready_until=ready_until)

        logger.info(f'Создано {ready_message} из {message}')
        return ready_message


@dataclass
class ReadyTime:
    since: int
    until: int
    changing: str

    def __post_init__(self):
        self.validate_time()

    def update(self, action: str) -> None:
        if action == PLUS:
            self.__dict__[self.changing] += 1
        elif action == MINUS:
            self.__dict__[self.changing] -= 1
        else:
            logger.error(f'Неизвестное действие с временем: {action}')

        self.validate_time(action)

    def adjust(self, start: int | None = None, finish: int | None = None) -> None:
        """Меняет начало и/или конец готовности по просьбе игрока.

        Если явный конец не передан, следит, чтобы интервал не схлопнулся.
        """
        if start is None and finish is None:
            return
        if start is not None:
            self.since = start % 24
        if finish is not None:
            self.until = min(max(finish, 1), 24)
        elif self.since >= self.until:
            self.until = min(self.since + 1, 24)

        self.validate_time()

    def validate_time(self, action: str = PLUS) -> None:
        """Держит часы в допустимых пределах: начало 0–23, окончание 1–24."""
        self.since %= 24
        self.until = min(max(self.until, 1), 24)

        # Не даём началу и концу совпасть при изменении кнопками
        if self.changing == FROM and action == PLUS and self.until == self.since:
            self.until = self.since + 1
        elif self.changing == UNTIL and action == MINUS and self.until == self.since:
            self.since = self.until - 1


def _make_datestr(message: ResolvedMessage) -> str:
    if message.day is not None:
        day = _make_datestr_from_number(message.day)
    elif message.weekday is not None:
        day = _make_datestr_from_number(message.weekday, True)
    else:
        day = _make_datestr_from_number(DEFAULT['day'])
    return day


def _make_datestr_from_number(days: int, weekdays_mode: bool = False) -> str:
    if weekdays_mode:
        return _make_datestr_from_number((days - date.today().weekday() + 7) % 7)
    return str(date.today() + timedelta(days=days))


if __name__ == '__main__':
    configure_logging(logging.DEBUG)
    for example in (['реди', 'кс', 'завтра', 'с', '7', 'на', 'пару', 'часиков'],
                    ['реди', 'сегодня', 'с', '9', 'до', '12'],
                    ['реди', 'в', 'четверг']):
        ReadyMessage.from_resolved(ResolvedMessage.from_list(example[1:]))
