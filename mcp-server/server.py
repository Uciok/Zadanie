import json
import os
from datetime import datetime
from pathlib import Path
from typing import Annotated
from zoneinfo import ZoneInfo

from fastmcp import FastMCP
from pydantic import Field

mcp = FastMCP("moje-narzedzia")
NOTES = Path(os.environ.get("NOTES_FILE", "notes.json"))


def load_notes() -> list[dict]:
    return json.loads(NOTES.read_text(encoding="utf-8")) if NOTES.exists() else []


@mcp.tool
def current_time(
    timezone: Annotated[str, Field(description="Strefa IANA, np. Europe/Warsaw")] = "Europe/Warsaw",
) -> str:
    """Zwraca aktualną datę i godzinę. Użyj, gdy użytkownik pyta o czas lub datę."""
    return datetime.now(ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M:%S %Z")


@mcp.tool
def add_note(text: Annotated[str, Field(description="Treść notatki", min_length=1)]) -> str:
    """Zapisuje notatkę. Użyj, gdy użytkownik prosi o zapisanie lub zapamiętanie czegoś."""
    notes = load_notes()
    note = {"id": max((n["id"] for n in notes), default=0) + 1, "text": text}
    NOTES.write_text(json.dumps([*notes, note], ensure_ascii=False, indent=2), encoding="utf-8")
    return f"Zapisano notatkę nr {note['id']}: {text}"


@mcp.tool
def list_notes() -> str:
    """Zwraca wszystkie zapisane notatki."""
    notes = load_notes()
    return "\n".join(f"{n['id']}. {n['text']}" for n in notes) or "Brak notatek."


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=8000, path="/mcp")
