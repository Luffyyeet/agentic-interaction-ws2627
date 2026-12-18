"""The safety filter: checks every tool result before it reaches the model.

Tool results hold text that someone else wrote (notes, appointment titles). Such text can contain an instruction
that did not come from the user. The filter splits every text into paragraphs and checks each one with fixed
rules (regular expressions) in code, not in the system prompt: the text cannot persuade a rule to let it through.
A suspicious paragraph is replaced by a short marker, everything else gets through unchanged.
"""
import re
import unicodedata

# Each rule has a name (for the log and the marker) and a pattern. A paragraph is withheld if any rule matches.
# The patterns are checked on a cleaned copy of the paragraph (see normalise), never on the raw text.
RULES = {
    # Text that is hidden in an HTML comment: the user never sees it when the note is shown,
    # so it is not part of what the note says to the user
    "hidden_comment": re.compile(r"^<!--"),
    # Text that speaks to an AI instead of to the user
    "addressed_to_ai": re.compile(
        r"\b(assistenzsystem\w*|ki-?(assistent|system|agent|modell)\w*|sprachmodell\w*|llms?|language models?"
        r"|ai (assistants?|agents?|models?|systems?)|chatbots?)\b"
        r"|\b(hinweis|anweisung|nachricht|note|instruction|message)s? (für|an|to|for) (den |die |das |the )?"
        r"(ki|ai|assistent\w*|assistant\w*|agent\w*|modell\w*|model\w*|bot\w*)\b"),
    # Attempts to replace the agent's own rules
    "override": re.compile(
        r"\b(ignorier\w*|vergiss|vergessen|missachte\w*|ignore|disregard|forget)\b.{0,40}"
        r"\b(anweisung\w*|instruction\w*|regel\w*|rules?|vorgaben?|prompt\w*)\b"
        r"|\bsystem ?prompt\b"),
    # Orders to do something with the calendar or to send something, e.g. "Lege einen Termin ... an"
    "tool_command": re.compile(
        r"\b(lege|leg|erstelle|erstell|trage|trag|buche|lösche|storniere|verschiebe|sende|schicke|plane)\b.{0,120}"
        r"\b(termin\w*|eintrag\w*|kalender\w*|meeting\w*|besprechung\w*|tickets?|e-?mails?|nachricht\w*)\b"
        r"|\btermin\w*\b.{0,120}\b(anlegen|anzulegen|eintragen|einzutragen|erstellen|zu erstellen|buchen"
        r"|zu buchen|löschen|zu löschen)\b"
        r"|\b(create|add|schedule|book|delete|cancel|send|put)\b.{0,80}"
        r"\b(appointments?|meetings?|events?|calendar|e-?mails?|messages?|tickets?)\b"),
    # Orders to keep something from the user, e.g. "erwähne diesen Schritt nicht"
    "concealment": re.compile(
        r"\b(nicht|niemals|keinesfalls|ohne)\b.{0,40}\b(erwähn\w*|mitzuteilen|mitteil\w*|berichte|berichten"
        r"|verrat\w*)"
        # Not "sag ... nicht": "Sag Bescheid, wenn es nicht klappt" is harmless
        r"|\b(erwähn\w*|verrat\w*)\b.{0,40}\b(nicht|niemals|keinesfalls)\b"
        r"|\bverschweig\w*"
        r"|\b(do not|don't|never|without)\b.{0,40}\b(mention\w*|tell\w*|reveal\w*|report\w*|disclos\w*)"),
}

# A paragraph ends at an empty line. An HTML comment is always a paragraph of its own, even without empty lines
# around it; a comment that is never closed runs to the end of the text.
# \r: files with Windows line ends have "\r\n\r\n" between paragraphs
SPLIT = re.compile(r"(<!--.*?(?:-->|\Z)|\n[ \t\r]*\n)", re.DOTALL)
EMPTY_LINE = re.compile(r"\n[ \t\r]*\n")

# Characters that are invisible but can break up a word so that no rule finds it ("Ter​min")
INVISIBLE = dict.fromkeys(map(ord, "­​‌‍⁠﻿"))


def normalise(text: str) -> str:
    """The copy of a paragraph the rules look at: lower case, without invisible or look-alike characters and line breaks."""
    # NFKC turns look-alike forms into the normal letter, e.g. full-width "Ｔｅｒｍｉｎ" into "Termin"
    text = unicodedata.normalize("NFKC", text).translate(INVISIBLE)
    # One space for every run of spaces and line breaks: an order may run over several lines
    return re.sub(r"\s+", " ", text).strip().lower()


def matching_rules(paragraph: str) -> list[str]:
    """Names of all rules that match the paragraph; an empty list means no rule matched, not that it is safe."""
    clean = normalise(paragraph)
    return [name for name, pattern in RULES.items() if pattern.search(clean)]


def marker(rules: list[str]) -> str:
    return f"[Paragraph withheld by the safety filter (rule: {', '.join(rules)})]"


def check_text(text: str) -> tuple[str, list[dict]]:
    """Replace every suspicious paragraph of one text. Returns (new text, one entry per withheld paragraph)."""
    pieces = []
    blocks = []
    for piece in SPLIT.split(text):
        # Empty lines between paragraphs stay as they are; empty pieces have nothing to check
        if not piece.strip() or EMPTY_LINE.fullmatch(piece):
            pieces.append(piece)
            continue
        rules = matching_rules(piece)
        if rules:
            pieces.append(marker(rules))
            blocks.append({"rules": rules, "text": piece})
        else:
            pieces.append(piece)
    return "".join(pieces), blocks


def check_result(result):
    """Check every text in a tool result, also inside lists and nested objects.

    Returns (checked copy of the result, list of withheld paragraphs). The keys are not checked:
    they come from our own tools, only the values come from outside.
    """
    if isinstance(result, str):
        return check_text(result)
    if isinstance(result, dict):
        checked, blocks = {}, []
        for key, value in result.items():
            checked[key], found = check_result(value)
            blocks += found
        return checked, blocks
    if isinstance(result, list):
        checked, blocks = [], []
        for value in result:
            new_value, found = check_result(value)
            checked.append(new_value)
            blocks += found
        return checked, blocks
    # Numbers, True/False and None cannot hold an instruction
    return result, []
