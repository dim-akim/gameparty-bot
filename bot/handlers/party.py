import logging
from datetime import date

from telegram import Update
from telegram.constants import ParseMode
from telegram.ext import ContextTypes

from bot.utils import (ReadyMessage, ResolvedMessage, PARTY_TEXT_COMMAND,
                       make_inline_keyboard, log_entry_with_several_lines, pin_board)
from bot.config import TIMESTAMP, CALLBACK_PREFIX, PLUS, MINUS, WEEKDAY, aliases

logger = logging.getLogger(__name__)


async def party_command(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Команда /party: показывает сегодняшние пати по всем играм."""
    logger.info(f'Command /party is triggered by {update.effective_user}')
    await show_party(str(date.today()), update, context)


async def party_by_text(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Текстовый вызов «пати …»: день и игра разбираются из сообщения."""
    message_text = update.effective_message.text or ''
    logger.debug(f'Текстовый вызов пати от {update.effective_user}: {message_text}')
    arguments = PARTY_TEXT_COMMAND.extract_arguments(message_text) or []
    resolved = ResolvedMessage.from_list(arguments)
    day = ReadyMessage.from_resolved(resolved).day
    await show_party(day, update, context, resolved.requested_game)


async def show_party(day: str,
                     update: Update,
                     context: ContextTypes.DEFAULT_TYPE,
                     game_filter: str | None = None) -> None:
    """Показывает пати за день, при необходимости только по одной игре."""
    games = context.chat_data.get(day, {})
    visible_games = [game for game, players in games.items()
                     if players and (game_filter is None or game == game_filter)]
    if not visible_games:
        logger.info(f'No party for {game_filter or "any game"} on day {day}')
        if game_filter:
            text = (f'На {format_date_ru(day)} никто не собирается играть в {game_filter}.\n'
                    '\n'
                    'Будь первым, жми /ready и погнали!')
        else:
            text = (f'На {format_date_ru(day)} пока нет пати, все слишком слабые.\n'
                    '\n'
                    'Будь сильным игроком, жми /ready и погнали!')
        await context.bot.send_message(
            update.effective_chat.id,
            text=text,
            parse_mode=ParseMode.HTML
        )
        return
    for game in visible_games:
        await show_one_game(game, day, update, context)


async def show_one_game(game: str, day: str, update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    logger.info(log_entry_with_several_lines(update.effective_user, game, day, context))
    party = context.chat_data[day][game]
    weekday = _make_weekday_str(day)
    players_amount = len(party)
    text = (f'<code>Дата:    </code>{format_date_ru(day)} <b>{weekday}</b>\n'
            f'<code>Игра:    </code>{game}\n'
            f'\n'
            f'<code>Игроков: </code>{players_amount} из 5\n')
    if players_amount > 0:
        text += (
            f'\n'
            f'Нажми на время, которое ты хочешь изменить.\n'
            f'Кнопки {PLUS} и {MINUS} изменят отмеченное время.\n'
            f'Нажми на свой ник, чтобы выйти из пати.\n')
    keyboard = make_inline_keyboard(party, f'{CALLBACK_PREFIX}{day}&{game}')
    query = update.callback_query
    if query:
        await query.edit_message_text(
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard
        )
    else:
        message = await context.bot.send_message(
            update.effective_chat.id,
            text=text,
            parse_mode=ParseMode.HTML,
            reply_markup=keyboard
        )
        # Новое сообщение о готовности заменяет прошлое и закрепляется в чате
        await pin_board(message, day, game, context)


def _make_weekday_str(day: str):
    weekday = date.fromisoformat(day).weekday()
    return 'Сегодня' if weekday == date.today().weekday() else aliases[WEEKDAY][str(weekday)][0].capitalize()


def format_date_ru(day: str) -> str:
    return date.fromisoformat(day).strftime(TIMESTAMP)


if __name__ == '__main__':
    print(_make_weekday_str('2026-03-28'))
    print(_make_weekday_str('2026-03-29'))
    print(_make_weekday_str('2026-03-30'))
