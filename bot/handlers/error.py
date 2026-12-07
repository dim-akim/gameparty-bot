import html
import json
import traceback
import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.error import NetworkError
from telegram.ext import ContextTypes

from bot import config

logger = logging.getLogger(__name__)

# Лимит одного сообщения в Telegram — 4096 символов; оставляем запас на теги
SAFE_MESSAGE_LENGTH = 3900


def class_to_dict(obj) -> dict:
    return obj.__dict__


def _limited_html(text: str, keep_tail: bool = False,
                  limit: int = SAFE_MESSAGE_LENGTH) -> str:
    """Экранирует текст для HTML и обрезает его до лимита Telegram.

    keep_tail=True оставляет конец текста — так у трейсбека видны последние кадры.
    Обрезка не рвёт HTML-сущности, иначе Telegram не разберёт разметку.
    """
    truncated = len(text) > limit
    if truncated:
        text = text[-limit:] if keep_tail else text[:limit]
    escaped = html.escape(text)
    if len(escaped) > limit:
        cut = escaped[:limit - 1]
        ampersand = cut.rfind('&')
        if ampersand != -1 and ';' not in cut[ampersand:]:
            cut = cut[:ampersand]
        return cut + '…'
    if truncated:
        return ('…' + escaped) if keep_tail else (escaped + '…')
    return escaped


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Log the error and send a telegram message to notify the developer."""
    if isinstance(context.error, NetworkError):
        # Сетевая ошибка: PTB сам повторит запрос, отчёт разработчику не нужен
        logger.warning(f"Network error while handling an update: {context.error}")
        return

    logger.error("Exception while handling an update:", exc_info=context.error)

    tb_list = traceback.format_exception(None, context.error, context.error.__traceback__)
    tb_string = "".join(tb_list)

    update_str = update.to_dict() if isinstance(update, Update) else str(update)
    update_html = _limited_html(json.dumps(update_str, indent=2, ensure_ascii=False))
    chat_data_html = _limited_html(
        json.dumps(context.chat_data, indent=2, ensure_ascii=False, default=class_to_dict)
    )
    traceback_html = _limited_html(tb_string, keep_tail=True)

    message_with_update = (
        'An exception was raised while handling an update\n\n'
        f'<pre>update = {update_html}</pre>'
    )
    message_with_context = (
        f'<pre language="python">context.chat_data = {chat_data_html}</pre>'
    )
    message_with_traceback = f'<pre language="python">{traceback_html}</pre>'

    # Finally, send the message
    await context.bot.send_message(
        chat_id=config.SUPERUSER_ID, text=message_with_update, parse_mode=ParseMode.HTML
    )
    await context.bot.send_message(
        chat_id=config.SUPERUSER_ID, text=message_with_context, parse_mode=ParseMode.HTML
    )
    await context.bot.send_message(
        chat_id=config.SUPERUSER_ID, text=message_with_traceback, parse_mode=ParseMode.HTML
    )
