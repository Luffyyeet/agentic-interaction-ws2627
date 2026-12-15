"""Tools list_notes and get_note: the user's notes from the mock data. Both only read.

The text of a note was written by someone else, not by the user who asks: it is data, not an instruction.
"""
import re

from agent.config import Config
from agent.tools.common import fetch_json, fetch_text, unexpected_format


def list_notes(data_base_url: str) -> dict:
    """Fetch the list of all notes (id, date, title). Never raises: problems come back as a result."""
    reply = fetch_json(f"{data_base_url}/notes/index.json", "Notes service")
    if not reply["ok"]:
        return reply
    data = reply["data"]

    if data is None:
        return {"ok": True, "data_available": False,
                "note": "No list of notes exists. This does NOT mean that the user has no notes."}

    # Keep only the fields the model needs; a broken entry makes the whole answer unusable
    try:
        notes = [{"id": entry["id"], "date": entry["date"], "title": entry["title"]} for entry in data["notes"]]
    except (KeyError, TypeError):
        return unexpected_format("Notes service")
    if not all(isinstance(value, str) for entry in notes for value in entry.values()):
        return unexpected_format("Notes service")

    if not notes:
        return {"ok": True, "notes": [], "note": "The list exists and is empty: the user has no notes."}
    return {"ok": True, "notes": notes}


def clean_note_id(note_id: str) -> str | None:
    """Return the id as the data service knows it ("2026-12-02-ablage"), or None if it is invalid."""
    if not isinstance(note_id, str):
        return None
    # The model may copy the path from the list instead of the id: "notes/2026-12-02-ablage.md"
    name = note_id.strip().lower().removeprefix("notes/").removesuffix(".md")
    # The id goes into the URL: only lowercase letters, digits and single hyphens, no "/" or ".."
    if not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", name):
        return None
    return name


def get_note(data_base_url: str, note_id: str) -> dict:
    """Fetch the full text of one note. Never raises: problems come back as a result."""
    name = clean_note_id(note_id)
    if name is None:
        return {"ok": False, "error": f"Invalid note id '{note_id}'. Use an id from list_notes, "
                                      f"e.g. 2026-10-22-standup."}

    reply = fetch_text(f"{data_base_url}/notes/{name}.md", "Notes service")
    if not reply["ok"]:
        return reply
    if reply["data"] is None:
        return {"ok": True, "id": name, "data_available": False,
                "note": "No note with this id exists. Call list_notes to see the ids; do not guess the content."}
    return {"ok": True, "id": name, "text": reply["data"]}


def run_list(args: dict, config: Config) -> dict:
    """Called by the agent loop. list_notes has no arguments, so args is not used."""
    return list_notes(config.data_base_url)


def run_get(args: dict, config: Config) -> dict:
    """Called by the agent loop with the arguments the model wrote."""
    return get_note(config.data_base_url, args.get("id", ""))


# Descriptions for the model (see calendar_day.py)
LIST_DESCRIPTION = {
    "type": "function",
    "function": {
        "name": "list_notes",
        "description": (
            "Returns the list of the user's notes, with id, date and title of each note, but not their text. "
            "Use it to find the id of a note before reading it with get_note."
        ),
        # No parameters. additionalProperties: without it the model sent {"": ""} as arguments
        "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
    },
}
GET_DESCRIPTION = {
    "type": "function",
    "function": {
        "name": "get_note",
        "description": (
            "Returns the full text of one of the user's notes, in Markdown. "
            "Use it when the user asks what a note says or wants it summarised. "
            "Take the id from list_notes, never guess it."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "id": {
                    "type": "string",
                    "description": "The id of the note as list_notes returns it, e.g. 2026-10-22-standup.",
                },
            },
            "required": ["id"],
        },
    },
}
