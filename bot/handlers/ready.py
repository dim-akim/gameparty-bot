import logging
from datetime import date

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bot.config import UNTIL
from bot.utils import (ReadyMessage, ResolvedMessage, ReadyTime,
                       READY_TEXT_COMMAND, UNREADY_TEXT_COMMAND)
from bot.handlers.party import show_one_game, format_date_ru

logger = logging.getLogger(__name__)


async def ready(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /ready: отмечает готовность на значения по умолчанию.

    Параметры команде не передаются — игру, день и время можно указать
    обычным сообщением «реди …», которое обрабатывает ready_by_text.
    """
    logger.debug(f'Команда /ready от {update.effective_user}')
    await register_ready(update, context, ReadyMessage.from_defaults())


async def ready_by_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Текстовый вызов «реди …»: то же, что /ready, но с разбором параметров.

    Например «реди сегодня с 9 до 12» или «реди кс завтра».
    """
    message_text = update.effective_message.text or ''
    logger.debug(f'Текстовый вызов готовности от {update.effective_user}: {message_text}')
    arguments = READY_TEXT_COMMAND.extract_arguments(message_text) or []
    ready_message: ReadyMessage = ReadyMessage.from_resolved(
        ResolvedMessage.from_list(arguments)
    )
    await register_ready(update, context, ready_message)


async def unready(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /unready: снимает готовность на сегодня во всех играх."""
    logger.debug(f'Команда /unready от {update.effective_user}')
    day = str(date.today())
    removed_games = await remove_ready(update.effective_user.name, day, None, context)
    await show_unready_result(update, context, day, None, removed_games)


async def unready_by_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Текстовый вызов «анреди …».

    Без параметров времени снимает готовность (как /unready), а с параметрами
    времени — корректирует уже поставленную готовность.
    """
    message_text = update.effective_message.text or ''
    logger.debug(f'Текстовый вызов отмены готовности от {update.effective_user}: {message_text}')
    arguments = UNREADY_TEXT_COMMAND.extract_arguments(message_text) or []
    resolved = ResolvedMessage.from_list(arguments)
    day = ReadyMessage.from_resolved(resolved).day
    game = resolved.requested_game
    username = update.effective_user.name

    if _has_time_arguments(resolved):
        adjusted_games = await adjust_ready_time(username, day, game, resolved, context)
        if not adjusted_games:
            return await say_no_readiness(update, context, day, game)
        # Показываем обновлённое пати каждой затронутой игры
        for adjusted_game in adjusted_games:
            await show_one_game(adjusted_game, day, update, context)
        return

    removed_games = await remove_ready(username, day, game, context)
    await show_unready_result(update, context, day, game, removed_games)


async def register_ready(update: Update,
                         context: ContextTypes.DEFAULT_TYPE,
                         ready_message: ReadyMessage) -> None:
    """Отмечает игрока готовым и показывает пати по его игре и дню."""
    day = ready_message.day
    game = ready_message.game
    # Готовим хранилище чата: день → игра → игроки
    context.chat_data.setdefault(day, {}).setdefault(game, {})

    await set_ready(update.effective_user.name, ready_message, context)
    return await show_one_game(game, day, update, context)


async def set_ready(username: str, message: ReadyMessage, context: ContextTypes.DEFAULT_TYPE) -> None:
    day = message.day
    game = message.game
    ready_time = ReadyTime(message.ready_from, message.ready_until, UNTIL)
    context.chat_data[day][game][username] = ready_time
    logger.info(f'Success: user {username} is ready for {game} on {day} '
                f'from {ready_time.since} to {ready_time.until}')


async def remove_ready(username: str,
                       day: str,
                       game: str | None,
                       context: ContextTypes.DEFAULT_TYPE) -> list[str]:
    """Убирает готовность игрока и возвращает список игр, откуда она снята."""
    games = context.chat_data.get(day, {})
    removed_games = []
    for game_name, players in games.items():
        if game is not None and game_name != game:
            continue
        if players.pop(username, None) is not None:
            removed_games.append(game_name)
    logger.info(f'User {username} is not ready anymore on {day} for {removed_games}')
    return removed_games


async def set_unready(username: str,
                      message: ReadyMessage,
                      context: ContextTypes.DEFAULT_TYPE) -> None:
    """Снимает готовность по готовому сообщению — используется кнопкой с ником."""
    await remove_ready(username, message.day, message.game, context)


async def adjust_ready_time(username: str,
                            day: str,
                            game: str | None,
                            resolved: ResolvedMessage,
                            context: ContextTypes.DEFAULT_TYPE) -> list[str]:
    """Корректирует время готовности и возвращает список затронутых игр."""
    games = context.chat_data.get(day, {})
    explicit_start = resolved.ready_from if resolved.ready_from is not None else resolved.ready_at
    # «анреди до 9» по договорённости меняет час начала, а не окончания
    new_start = explicit_start if explicit_start is not None else resolved.ready_until
    # Полный интервал «с 9 до 12» меняет обе границы
    new_finish = resolved.ready_until if explicit_start is not None else None

    adjusted_games = []
    for game_name, players in games.items():
        if game is not None and game_name != game:
            continue
        ready_time: ReadyTime | None = players.get(username)
        if ready_time is None:
            continue

        finish = new_finish
        if resolved.ready_for:
            # Длительность считаем от нового или текущего часа начала
            duration_start = new_start if new_start is not None else ready_time.since
            finish = duration_start + resolved.ready_for
        ready_time.adjust(start=new_start, finish=finish)
        adjusted_games.append(game_name)
        logger.info(f'Adjusted readiness of {username} for {game_name} on {day}: {ready_time}')
    return adjusted_games


async def say_no_readiness(update: Update,
                           context: ContextTypes.DEFAULT_TYPE,
                           day: str,
                           game: str | None) -> None:
    if game:
        text = (f'Ты не отмечен как готовый в {game} на {format_date_ru(day)}.\n'
                'Сначала напиши «реди …».')
    else:
        text = (f'На {format_date_ru(day)} у тебя нет отметки готовности.\n'
                'Сначала напиши «реди …».')
    await _send_text(update, context, text)


async def show_unready_result(update: Update,
                              context: ContextTypes.DEFAULT_TYPE,
                              day: str,
                              game: str | None,
                              removed_games: list[str]) -> None:
    """Показывает карточки игр, откуда снята готовность, или сообщает об её отсутствии."""
    if not removed_games:
        if game:
            text = f'Ты не отмечен как готовый в {game} на {format_date_ru(day)}.'
        else:
            text = f'На {format_date_ru(day)} у тебя нет отметок готовности.'
        return await _send_text(update, context, text)
    # Карточки отменённых игр показываем вместо короткого подтверждения
    for removed_game in removed_games:
        await show_one_game(removed_game, day, update, context)


async def _send_text(update: Update, context: ContextTypes.DEFAULT_TYPE, text: str) -> None:
    await context.bot.send_message(
        update.effective_chat.id,
        text=text,
        parse_mode=ParseMode.HTML
    )


def _has_time_arguments(resolved: ResolvedMessage) -> bool:
    return any(value is not None for value in (resolved.ready_from,
                                                resolved.ready_at,
                                                resolved.ready_until,
                                                resolved.ready_for))
