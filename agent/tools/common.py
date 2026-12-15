"""Helpers shared by the tools: checking what the model sends and fetching from the data service."""
import re
from datetime import datetime

import httpx

# The data service knows cities only by their short form, e.g. "muenchen"
UMLAUTS = str.maketrans({"ä": "ae", "ö": "oe", "ü": "ue", "ß": "ss"})
ENGLISH_NAMES = {"munich": "muenchen"}


def clean_date(date: str) -> str | None:
    """Return the date as YYYY-MM-DD, or None if it is not a valid date."""
    # The model chooses the date, so check it before building a URL from it.
    # isoformat also adds missing zeros: "2026-11-2" would otherwise give a wrong 404.
    try:
        return datetime.strptime(date, "%Y-%m-%d").date().isoformat()
    except (ValueError, TypeError):
        return None


def clean_city(city: str) -> str | None:
    """Turn a city name into the short form used in the URLs ("München" -> "muenchen"), or None if invalid."""
    if not isinstance(city, str):
        return None
    name = city.strip().lower().translate(UMLAUTS).replace(" ", "-")
    # Only letters and hyphens may go into the URL, no "/" or ".."
    if not re.fullmatch(r"[a-z-]+", name):
        return None
    return ENGLISH_NAMES.get(name, name)


def clean_time(time: str) -> str | None:
    """Return the time as HH:MM, or None if it is not a valid time."""
    try:
        return datetime.strptime(time, "%H:%M").strftime("%H:%M")
    except (ValueError, TypeError):
        return None


def invalid_date(date: str) -> dict:
    return {"ok": False, "error": f"Invalid date '{date}'. Use the format YYYY-MM-DD."}


def invalid_city(city: str) -> dict:
    return {"ok": False, "error": f"Invalid city '{city}'. Use only the name of the city, e.g. Ulm."}


def fetch_json(url: str, service: str) -> dict:
    """GET one file of the data service. Never raises: problems come back as a result.

    Three outcomes: {"ok": False, "error": ...}, {"ok": True, "data": None} for a 404 (no data exists),
    or {"ok": True, "data": ...} with the content of the file.
    """
    try:
        response = httpx.get(url, timeout=10)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        return {"ok": False, "error": f"{service} not reachable: {error}"}

    # 404 is not a failure: it means there is no data
    if response.status_code == 404:
        return {"ok": True, "data": None}
    if response.status_code != 200:
        return {"ok": False, "error": f"{service} answered with HTTP {response.status_code}."}

    try:
        return {"ok": True, "data": response.json()}
    except ValueError:
        return unexpected_format(service)


def fetch_text(url: str, service: str) -> dict:
    """GET one text file (e.g. a note in Markdown). Same three outcomes as fetch_json, with the text as data."""
    try:
        response = httpx.get(url, timeout=10)
    except (httpx.HTTPError, httpx.InvalidURL) as error:
        return {"ok": False, "error": f"{service} not reachable: {error}"}

    if response.status_code == 404:
        return {"ok": True, "data": None}
    if response.status_code != 200:
        return {"ok": False, "error": f"{service} answered with HTTP {response.status_code}."}

    # Always read as UTF-8: the notes are German, and a wrong guess would garble ä, ö, ü
    try:
        return {"ok": True, "data": response.content.decode("utf-8")}
    except UnicodeDecodeError:
        return unexpected_format(service)


def unexpected_format(service: str) -> dict:
    return {"ok": False, "error": f"{service} sent data in an unexpected format."}
