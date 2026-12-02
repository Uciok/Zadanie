import hmac
import json
import logging
import os
import random
import sys
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Annotated, TypeVar
from zoneinfo import ZoneInfo

from azure.core import MatchConditions
from azure.core.exceptions import AzureError, ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
from azure.storage.blob import BlobClient, BlobServiceClient, ContentSettings, ExponentialRetry
from fastmcp import FastMCP
from fastmcp.exceptions import ToolError
from fastmcp.server.auth import AccessToken, TokenVerifier
from pydantic import Field
from starlette.requests import Request
from starlette.responses import JSONResponse

log = logging.getLogger("notatki")

NOTES_CONTAINER = "notes"
NOTES_BLOB = "notes.json"
MAX_ATTEMPTS = 10

T = TypeVar("T")
Change = Callable[[list[dict]], tuple[list[dict], T]]


class NotesConflictError(Exception):
    """Nie udało się zapisać notatek, bo ktoś inny ciągle zapisywał w tym samym czasie."""


def to_json(notes: list[dict]) -> bytes:
    return json.dumps(notes, ensure_ascii=False, indent=2).encode("utf-8")


class FileStore:
    """Notatki w pliku JSON na dysku (uruchomienie lokalne)."""

    def __init__(self, path: str):
        self.path = Path(path)
        self.lock = threading.Lock()

    def describe(self) -> str:
        return f"plik {self.path}"

    def load(self) -> list[dict]:
        return json.loads(self.path.read_text(encoding="utf-8")) if self.path.exists() else []

    def update(self, change: Change[T]) -> T:
        # Jeden proces: blokada sprawia, że odczyt, zmiana i zapis dzieją się po kolei.
        with self.lock:
            notes, result = change(self.load())
            tmp = self.path.with_name(self.path.name + ".tmp")
            tmp.write_bytes(to_json(notes))
            tmp.replace(self.path)
            return result


class BlobStore:
    """Notatki w jednym blobie JSON w Azure Storage."""

    def __init__(self, blob: BlobClient):
        self.blob = blob

    def describe(self) -> str:
        return f"blob {self.blob.account_name}/{self.blob.container_name}/{self.blob.blob_name}"

    def _download(self) -> tuple[list[dict], str | None]:
        try:
            download = self.blob.download_blob()
        except ResourceNotFoundError:
            return [], None
        return json.loads(download.readall()), download.properties.etag

    def load(self) -> list[dict]:
        return self._download()[0]

    def update(self, change: Change[T]) -> T:
        # Wiele procesów lub serwerów: zapis udaje się tylko wtedy, gdy blob się nie zmienił
        # od naszego odczytu (ETag). Jeśli ktoś nas uprzedził, czytamy jeszcze raz.
        for attempt in range(MAX_ATTEMPTS):
            notes, etag = self._download()
            notes, result = change(notes)
            settings = ContentSettings(content_type="application/json")
            try:
                if etag is None:
                    self.blob.upload_blob(to_json(notes), overwrite=False, content_settings=settings)
                else:
                    self.blob.upload_blob(
                        to_json(notes),
                        overwrite=True,
                        etag=etag,
                        match_condition=MatchConditions.IfNotModified,
                        content_settings=settings,
                    )
                return result
            except (ResourceExistsError, ResourceModifiedError):
                time.sleep(random.uniform(0.05, 0.2) * (attempt + 1))
        raise NotesConflictError(f"blob zmieniał się przy {MAX_ATTEMPTS} kolejnych próbach zapisu")


def make_store() -> FileStore | BlobStore:
    """Wybiera magazyn notatek na podstawie zmiennych środowiskowych."""
    # Domyślnie biblioteka ponawia błędy z przerwami od 15 s (ok. 90 s do odpowiedzi);
    # 2 szybkie ponowienia dają odpowiedź w kilka sekund, zanim klient MCP straci cierpliwość.
    retry = ExponentialRetry(initial_backoff=1, increment_base=2, retry_total=2)
    if account_url := os.environ.get("AZURE_STORAGE_ACCOUNT_URL"):
        from azure.identity import DefaultAzureCredential

        service = BlobServiceClient(account_url, credential=DefaultAzureCredential(), retry_policy=retry)
    elif connection_string := os.environ.get("AZURE_STORAGE_CONNECTION_STRING"):
        service = BlobServiceClient.from_connection_string(connection_string, retry_policy=retry)
    else:
        return FileStore(os.environ.get("NOTES_FILE", "notes.json"))
    return BlobStore(service.get_blob_client(NOTES_CONTAINER, NOTES_BLOB))


def append_note(store: FileStore | BlobStore, text: str) -> dict:
    """Dopisuje notatkę z kolejnym numerem i zwraca ją."""

    def change(notes: list[dict]) -> tuple[list[dict], dict]:
        note = {"id": max((n["id"] for n in notes), default=0) + 1, "text": text}
        return [*notes, note], note

    return store.update(change)


@contextmanager
def storage_errors(action: str) -> Iterator[None]:
    """Zamienia błąd magazynu na czytelny błąd narzędzia, a szczegóły zapisuje tylko w logu serwera."""
    try:
        yield
    except NotesConflictError as error:
        log.warning("Konflikt zapisu notatek: %s", error)
        raise ToolError(f"Nie udało się {action}: w tej samej chwili zapisywano inne notatki. Spróbuj ponownie.") from None
    except (AzureError, OSError, ValueError):
        log.exception("Błąd magazynu notatek")
        raise ToolError(f"Nie udało się {action}: magazyn notatek jest niedostępny. Spróbuj ponownie później.") from None


class SharedTokenVerifier(TokenVerifier):
    """Wpuszcza tylko żądania z nagłówkiem `Authorization: Bearer <MCP_AUTH_TOKEN>`."""

    def __init__(self, token: str):
        super().__init__()
        self.token = token.encode("utf-8")

    async def verify_token(self, token: str) -> AccessToken | None:
        # compare_digest porównuje w stałym czasie, więc czas odpowiedzi nie zdradza, ile znaków się zgadza.
        if hmac.compare_digest(token.encode("utf-8"), self.token):
            return AccessToken(token=token, client_id="litellm", scopes=[])
        return None


def make_auth() -> SharedTokenVerifier | None:
    """Token z MCP_AUTH_TOKEN; na Azure App Service serwer bez tokenu nie wystartuje."""
    if token := os.environ.get("MCP_AUTH_TOKEN"):
        print("Dostęp: wymagany token", flush=True)
        return SharedTokenVerifier(token)
    if os.environ.get("WEBSITE_SITE_NAME"):  # zmienna ustawiana przez Azure App Service
        sys.exit("Brak MCP_AUTH_TOKEN: na Azure serwer nie może działać bez tokenu.")
    print("Dostęp: bez tokenu (tylko do użytku lokalnego)", flush=True)
    return None


# mask_error_details: nieprzewidziane błędy nie pokazują szczegółów (adresów, ścieżek) modelowi.
mcp = FastMCP("moje-narzedzia", auth=make_auth(), mask_error_details=True)
store = make_store()
print(f"Notatki: {store.describe()}", flush=True)


@mcp.custom_route("/health", methods=["GET"])
async def health(request: Request) -> JSONResponse:
    """Publiczny adres kontrolny dla Azure i pipeline'u; nie zdradza żadnych danych."""
    return JSONResponse({"status": "ok"})


@mcp.tool
def current_time(
    timezone: Annotated[str, Field(description="Strefa IANA, np. Europe/Warsaw")] = "Europe/Warsaw",
) -> str:
    """Zwraca aktualną datę i godzinę. Użyj, gdy użytkownik pyta o czas lub datę."""
    return datetime.now(ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M:%S %Z")


@mcp.tool
def add_note(text: Annotated[str, Field(description="Treść notatki", min_length=1)]) -> str:
    """Zapisuje notatkę. Użyj, gdy użytkownik prosi o zapisanie lub zapamiętanie czegoś."""
    with storage_errors("zapisać notatki"):
        note = append_note(store, text)
    return f"Zapisano notatkę nr {note['id']}: {text}"


@mcp.tool
def list_notes() -> str:
    """Zwraca wszystkie zapisane notatki."""
    with storage_errors("odczytać notatek"):
        notes = store.load()
    return "\n".join(f"{n['id']}. {n['text']}" for n in notes) or "Brak notatek."


if __name__ == "__main__":
    mcp.run(transport="http", host="0.0.0.0", port=int(os.environ.get("PORT", "8000")), path="/mcp")
