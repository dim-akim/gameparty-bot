import re
from dataclasses import dataclass, field


def _build_trigger_pattern(trigger: str) -> re.Pattern:
    """Шаблон сообщения, которое начинается со слова-триггера."""
    return re.compile(rf'^\s*{re.escape(trigger)}\b[,.:;!?]?\s*(?P<arguments>.*)$',
                      re.IGNORECASE | re.DOTALL)


@dataclass(frozen=True)
class TextCommand:
    """Текстовая замена команды: слово-триггер и разбор остатка сообщения."""
    trigger: str
    pattern: re.Pattern = field(init=False)

    def __post_init__(self):
        object.__setattr__(self, 'pattern', _build_trigger_pattern(self.trigger))

    def extract_arguments(self, message_text: str) -> list[str] | None:
        """Возвращает слова после триггера или None, если это не вызов команды."""
        match = self.pattern.match(message_text or '')
        if match is None:
            return None
        return match.group('arguments').split()


READY_TEXT_COMMAND = TextCommand('реди')
UNREADY_TEXT_COMMAND = TextCommand('анреди')
PARTY_TEXT_COMMAND = TextCommand('пати')
