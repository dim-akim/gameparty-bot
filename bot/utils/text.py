import re

# Текстовый вызов готовности: сообщение начинается со слова «реди»,
# дальше могут идти те же параметры, что раньше передавались команде /ready
READY_TEXT_PATTERN = re.compile(r'^\s*реди\b[,.:;!?]?\s*(?P<arguments>.*)$', re.IGNORECASE | re.DOTALL)


def extract_ready_arguments(message_text: str) -> list[str] | None:
    """Возвращает слова после «реди» или None, если это не вызов готовности."""
    match = READY_TEXT_PATTERN.match(message_text or '')
    if match is None:
        return None
    return match.group('arguments').split()
