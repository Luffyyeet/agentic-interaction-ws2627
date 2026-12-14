"""Tool create_appointment: the only tool that writes. It adds appointments to var/calendar.jsonl."""
import json
from datetime import datetime
from pathlib import Path

from agent.config import Config
from agent.tools.common import clean_date, clean_time, invalid_date

# Appointments created by the agent. var/ is in .gitignore, the mock data are never changed.
# This file is in agent/tools/, so the repository root is three levels up.
NEW_APPOINTMENTS_FILE = Path(__file__).resolve().parent.parent.parent / "var" / "calendar.jsonl"


def create_appointment(date: str, start: str, end: str, title: str, location: str = "") -> dict:
    """Add one appointment as a JSON line to var/calendar.jsonl. Never raises: problems come back as a result."""
    day = clean_date(date)
    if day is None:
        return invalid_date(date)
    begin, finish = clean_time(start), clean_time(end)
    if begin is None or finish is None:
        return {"ok": False, "error": f"Invalid time '{start if begin is None else end}'. Use the format HH:MM."}
    # "HH:MM" strings compare like times, so this catches an end before the start
    if finish <= begin:
        return {"ok": False, "error": f"The end {finish} must be after the start {begin}."}
    if not isinstance(title, str) or not title.strip():
        return {"ok": False, "error": "The appointment needs a title."}

    # Same fields as the appointments in the mock data
    appointment = {
        "id": f"local-{datetime.now().strftime('%Y%m%d%H%M%S%f')}",
        "date": day,
        "start": begin,
        "end": finish,
        "all_day": False,
        "title": title.strip(),
        "location": location.strip() if isinstance(location, str) else "",
    }
    try:
        NEW_APPOINTMENTS_FILE.parent.mkdir(exist_ok=True)
        # "a" = append: one line per appointment, earlier ones stay
        with NEW_APPOINTMENTS_FILE.open("a", encoding="utf-8") as file:
            file.write(json.dumps(appointment, ensure_ascii=False) + "\n")
    except OSError as error:
        return {"ok": False, "error": f"The appointment could not be saved: {error}"}
    return {"ok": True, "created": appointment}


def run(args: dict, config: Config) -> dict:
    """Called by the agent loop with the arguments the model wrote."""
    return create_appointment(args.get("date", ""), args.get("start", ""), args.get("end", ""),
                              args.get("title", ""), args.get("location", ""))


# Description for the model (see calendar_day.py)
DESCRIPTION = {
    "type": "function",
    "function": {
        "name": "create_appointment",
        "description": (
            "Creates a new appointment in the user's calendar with date, start and end time, title and location. "
            "Use it when the user asks to add, schedule, block or reserve time on a date. "
            "Times are given in 24-hour format, e.g. 17:00."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "date": {
                    "type": "string",
                    "description": "The day of the appointment, in the format YYYY-MM-DD, e.g. 2026-10-29.",
                },
                "start": {"type": "string", "description": "Start time in the format HH:MM, e.g. 17:00."},
                "end": {"type": "string", "description": "End time in the format HH:MM, e.g. 18:00."},
                "title": {"type": "string", "description": "Short title of the appointment, e.g. Buffer."},
                "location": {
                    "type": "string",
                    "description": "Where it takes place, e.g. online. Leave it out if the user names no place.",
                },
            },
            "required": ["date", "start", "end", "title"],
        },
    },
}
