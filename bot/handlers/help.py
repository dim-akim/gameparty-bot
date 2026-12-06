import logging

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes


logger = logging.getLogger(__name__)


async def say_help(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.debug(f'Help is triggered by {update.effective_user}')
    text = (
        'Привет!\n'
        'Я помогаю собрать пати в чате\n'
        '\n'
        '<b>Доступные команды:</b>\n'
        '/ready - готов играть сегодня в CS2 с 20 до 24\n'
        '/unready - снять готовность на сегодня во всех играх\n'
        '/party - показать сегодняшние пати по всем играм\n'
        '\n'
        'Вместо команд можно писать в чат слова <b>реди</b>, <b>анреди</b> и <b>пати</b> '
        'и добавлять игру, день и время:\n'
        '\n'
        '<code>реди кс завтра</code>\n'
        '<code>реди сегодня с 9 до 12</code>\n'
        '<code>анреди</code>\n'
        '<code>анреди до 9</code> - поправить час начала\n'
        '<code>анреди кс завтра</code>\n'
        '<code>пати</code>\n'
        '<code>пати кс завтра</code>\n'
    )
    await context.bot.send_message(
        update.effective_chat.id,
        text=text,
        parse_mode=ParseMode.HTML
    )
