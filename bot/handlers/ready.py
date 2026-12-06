import logging

from telegram import Update
from telegram.ext import ContextTypes

from bot.config import UNTIL
from bot.utils import ReadyMessage, ResolvedMessage, ReadyTime, extract_ready_arguments
from bot.handlers.party import show_one_game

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
    arguments = extract_ready_arguments(message_text) or []
    ready_message: ReadyMessage = ReadyMessage.from_resolved(
        ResolvedMessage.from_list(arguments)
    )
    await register_ready(update, context, ready_message)


async def unready(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.debug(f'Command /unready is triggered by {update.effective_user}')
    unready_message: ReadyMessage = ReadyMessage.from_resolved(
        ResolvedMessage.from_list(context.args)
    )
    username = update.effective_user.name

    await set_unready(username, unready_message, context)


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


async def set_unready(username: str, message: ReadyMessage, context: ContextTypes.DEFAULT_TYPE) -> None:
    games = context.chat_data.get(message.day)
    if games:
        for game in games:
            if not message.game or game == message.game:
                context.chat_data[message.day][game].pop(username, None)
                logger.info(f'Success: user {username} is now NOT ready for {game} on {message.day}')
