"""Закреплённые сообщения о готовности.

Для каждой игры и дня в чате хранится одно актуальное сообщение с пати:
при отправке нового прошлое удаляется, новое закрепляется, а в назначенное время
следующего после игрового дня оно открепляется.
"""
import asyncio
import logging
from datetime import date, datetime, time, timedelta

from telegram import Bot, Message, Update
from telegram.error import TelegramError
from telegram.ext import Application, ContextTypes

from bot.config import PINNED_BOARDS_KEY, UNPIN_HOUR

logger = logging.getLogger(__name__)

BoardKey = tuple[int, str, str]
# Задачи открепления живут в памяти процесса; после перезапуска их
# восстанавливает restore_unpins() по данным из bot_data
unpin_tasks: dict[BoardKey, asyncio.Task] = {}


def unpin_moment(day: str) -> datetime:
    """Момент открепления берется из файла конфигурации."""
    game_date = date.fromisoformat(day)
    next_morning = datetime.combine(game_date + timedelta(days=1), time(hour=UNPIN_HOUR))
    # astimezone() без аргумента считает наивное время локальным
    return next_morning.astimezone()


async def pin_board(message: Message,
                    day: str,
                    game: str,
                    context: ContextTypes.DEFAULT_TYPE) -> None:
    """Заменяет прошлое сообщение о готовности новым и закрепляет его."""
    chat_id = message.chat_id
    boards = context.bot_data.setdefault(PINNED_BOARDS_KEY, {})
    chat_boards = boards.setdefault(chat_id, {})
    board_key = (day, game)

    previous_board = chat_boards.get(board_key)
    if previous_board is not None:
        await _delete_message(context.bot, chat_id, previous_board['message_id'])

    await _pin_message(context.bot, chat_id, message.message_id)

    unpin_at = unpin_moment(day)
    chat_boards[board_key] = {
        'message_id': message.message_id,
        'unpin_at': unpin_at.isoformat(),
    }
    schedule_unpin(chat_id, day, game, unpin_at, context.bot, context.bot_data)


async def unpin_board(chat_id: int,
                      day: str,
                      game: str,
                      bot: Bot,
                      bot_data: dict) -> None:
    """Открепляет сообщение и убирает сведения о нём из bot_data."""
    boards = bot_data.get(PINNED_BOARDS_KEY, {})
    chat_boards = boards.get(chat_id, {})
    record = chat_boards.pop((day, game), None)
    if not chat_boards:
        boards.pop(chat_id, None)
    if record is None:
        return
    try:
        await bot.unpin_chat_message(chat_id, record['message_id'])
    except TelegramError as error:
        logger.warning(f'Не удалось открепить сообщение {record["message_id"]} '
                       f'в чате {chat_id}: {error}')


def schedule_unpin(chat_id: int,
                   day: str,
                   game: str,
                   unpin_at: datetime,
                   bot: Bot,
                   bot_data: dict) -> None:
    """Планирует открепление сообщения в указанный момент."""
    task_key = (chat_id, day, game)
    _cancel_unpin(task_key)

    delay = max((unpin_at - datetime.now().astimezone()).total_seconds(), 0)
    task = asyncio.create_task(_unpin_after(delay, chat_id, day, game, bot, bot_data))
    unpin_tasks[task_key] = task
    task.add_done_callback(lambda finished: _forget_task(task_key, finished))


async def restore_unpins(application: Application) -> None:
    """Восстанавливает запланированные открепления после перезапуска бота."""
    boards = application.bot_data.get(PINNED_BOARDS_KEY, {})
    for chat_id, chat_boards in list(boards.items()):
        for (day, game), record in list(chat_boards.items()):
            schedule_unpin(chat_id, day, game,
                           datetime.fromisoformat(record['unpin_at']),
                           application.bot, application.bot_data)


async def _unpin_after(delay: float,
                       chat_id: int,
                       day: str,
                       game: str,
                       bot: Bot,
                       bot_data: dict) -> None:
    await asyncio.sleep(delay)
    await unpin_board(chat_id, day, game, bot, bot_data)


def _cancel_unpin(task_key: BoardKey) -> None:
    task = unpin_tasks.pop(task_key, None)
    if task is not None and not task.done():
        task.cancel()


def _forget_task(task_key: BoardKey, finished_task: asyncio.Task) -> None:
    # Не удаляем запись, если её уже заменила новая задача
    if unpin_tasks.get(task_key) is finished_task:
        unpin_tasks.pop(task_key, None)


async def _delete_message(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.delete_message(chat_id, message_id)
    except TelegramError as error:
        logger.warning(f'Не удалось удалить прошлое сообщение {message_id} '
                       f'в чате {chat_id}: {error}')


async def _pin_message(bot: Bot, chat_id: int, message_id: int) -> None:
    try:
        await bot.pin_chat_message(chat_id, message_id, disable_notification=True)
    except TelegramError as error:
        logger.warning(f'Не удалось закрепить сообщение {message_id} '
                       f'в чате {chat_id}: {error}')


async def hide_pin_notice(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Удаляет сервисное сообщение о закреплении, если закрепили нашу карточку.

    Telegram показывает в чате сообщение «закрепил сообщение»; бот не может
    отправить закрепление без него, поэтому убирает его следующей репликой.
    """
    message = update.effective_message
    pinned_message = message.pinned_message
    if pinned_message is None:
        return

    chat_boards = context.bot_data.get(PINNED_BOARDS_KEY, {}).get(message.chat_id, {})
    if not any(board['message_id'] == pinned_message.message_id
               for board in chat_boards.values()):
        # Чужое закрепление не трогаем
        return

    try:
        await message.delete()
    except TelegramError as error:
        logger.warning(f'Не удалось удалить уведомление о закреплении '
                       f'в чате {message.chat_id}: {error}')
