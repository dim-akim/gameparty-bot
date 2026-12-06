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
        '/unready - отменить готовность играть\n'
        '/party - посмотреть собранное пати\n'
        '\n'
        'Можно не писать команду, а просто написать <b>реди</b> и добавить '
        'игру, день, время старта и длительность:\n'
        '\n'
        '<code>реди</code>\n'
        '<code>реди кс завтра</code>\n'
        '<code>реди сегодня с 9 до 12</code>\n'
        '<code>реди послезавтра с 19 на 3 часа</code>\n'
        '\n'
        'Команды /unready и /party тоже понимают день и игру:\n'
        '\n'
        '<code>/unready в четверг</code>\n'
        '<code>/party завтра</code>\n'
    )
    await context.bot.send_message(
        update.effective_chat.id,
        text=text,
        parse_mode=ParseMode.HTML
    )
