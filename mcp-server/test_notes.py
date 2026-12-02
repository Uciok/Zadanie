"""Testy zapisu notatek. Uruchomienie w folderze mcp-server: python -m unittest -v"""

import json
import tempfile
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from azure.core.exceptions import HttpResponseError, ResourceExistsError, ResourceModifiedError, ResourceNotFoundError
from fastmcp import Client

import server

WRITERS = 10


class FakeBlob:
    """Blob w pamięci, który sprawdza ETag tak jak Azure Storage."""

    account_name, container_name, blob_name = "test", "notes", "notes.json"

    def __init__(self):
        self.data: bytes | None = None
        self.version = 0
        self.uploads = 0
        self.lock = threading.Lock()

    def download_blob(self):
        with self.lock:
            if self.data is None:
                raise ResourceNotFoundError("brak bloba")
            data, etag = self.data, f'"{self.version}"'
        time.sleep(0.01)  # okno, w którym inny wątek może zapisać pierwszy
        return SimpleNamespace(readall=lambda: data, properties=SimpleNamespace(etag=etag))

    def upload_blob(self, data, overwrite=False, etag=None, match_condition=None, **kwargs):
        with self.lock:
            self.uploads += 1
            if not overwrite and self.data is not None:
                raise ResourceExistsError("blob już istnieje")
            if etag is not None and etag != f'"{self.version}"':
                raise ResourceModifiedError("blob się zmienił")
            self.data, self.version = data, self.version + 1


def add_concurrently(store) -> list[int]:
    with ThreadPoolExecutor(WRITERS) as pool:
        notes = list(pool.map(lambda i: server.append_note(store, f"notatka {i}"), range(WRITERS)))
    return [n["id"] for n in notes]


class FileStoreTest(unittest.TestCase):
    def test_rownoczesne_zapisy_nie_gubia_notatek(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "notes.json"
            store = server.FileStore(str(path))

            ids = add_concurrently(store)

            saved = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(len(saved), WRITERS)
            self.assertEqual(sorted(n["id"] for n in saved), list(range(1, WRITERS + 1)))
            self.assertEqual(sorted(ids), list(range(1, WRITERS + 1)))


class BlobStoreTest(unittest.TestCase):
    def test_pusty_blob_to_brak_notatek(self):
        self.assertEqual(server.BlobStore(FakeBlob()).load(), [])

    def test_rownoczesne_zapisy_nie_gubia_notatek(self):
        blob = FakeBlob()
        store = server.BlobStore(blob)

        with mock.patch.object(server.random, "uniform", return_value=0):  # bez czekania między próbami
            ids = add_concurrently(store)

        saved = json.loads(blob.data)
        self.assertEqual(len(saved), WRITERS)
        self.assertEqual(sorted(n["id"] for n in saved), list(range(1, WRITERS + 1)))
        self.assertEqual(sorted(ids), list(range(1, WRITERS + 1)))
        self.assertGreater(blob.uploads, WRITERS, "test nie wywołał żadnego konfliktu zapisu")

    def test_ciagle_konflikty_koncza_sie_bledem(self):
        blob = FakeBlob()
        blob.upload_blob = mock.Mock(side_effect=ResourceModifiedError("blob się zmienił"))

        with mock.patch.object(server.random, "uniform", return_value=0), self.assertRaises(server.NotesConflictError):
            server.append_note(server.BlobStore(blob), "notatka")
        self.assertEqual(blob.upload_blob.call_count, server.MAX_ATTEMPTS)


class StorageErrorTest(unittest.IsolatedAsyncioTestCase):
    """Co widzi model (klient MCP), gdy magazyn notatek nie działa."""

    async def call(self, store, tool: str, args: dict) -> tuple[bool, str]:
        with mock.patch.object(server, "store", store), self.assertLogs("notatki"):
            async with Client(server.mcp) as client:
                result = await client.call_tool(tool, args, raise_on_error=False)
        return result.is_error, result.content[0].text

    def no_access_blob(self) -> server.BlobStore:
        blob = FakeBlob()
        blob.download_blob = mock.Mock(side_effect=HttpResponseError("403 AuthorizationPermissionMismatch https://test.blob.core.windows.net"))
        return server.BlobStore(blob)

    async def test_brak_uprawnien_do_bloba_przy_zapisie(self):
        is_error, text = await self.call(self.no_access_blob(), "add_note", {"text": "mleko"})
        self.assertTrue(is_error)
        self.assertIn("magazyn notatek jest niedostępny", text)
        self.assertNotIn("Zapisano", text)
        self.assertNotIn("blob.core.windows.net", text)

    async def test_brak_uprawnien_do_bloba_przy_odczycie(self):
        is_error, text = await self.call(self.no_access_blob(), "list_notes", {})
        self.assertTrue(is_error)
        self.assertIn("Nie udało się odczytać notatek", text)

    async def test_niedostepny_plik(self):
        store = server.FileStore("/nie/ma/takiego/folderu/notes.json")
        is_error, text = await self.call(store, "add_note", {"text": "mleko"})
        self.assertTrue(is_error)
        self.assertNotIn("Zapisano", text)
        self.assertNotIn("/nie/ma", text)

    async def test_ciagle_konflikty(self):
        blob = FakeBlob()
        blob.upload_blob = mock.Mock(side_effect=ResourceModifiedError("blob się zmienił"))
        with mock.patch.object(server.random, "uniform", return_value=0):
            is_error, text = await self.call(server.BlobStore(blob), "add_note", {"text": "mleko"})
        self.assertTrue(is_error)
        self.assertIn("Spróbuj ponownie", text)


class AccessTest(unittest.IsolatedAsyncioTestCase):
    async def test_poprawny_token(self):
        verifier = server.SharedTokenVerifier("tajny-token")
        self.assertIsNotNone(await verifier.verify_token("tajny-token"))

    async def test_zly_lub_pusty_token(self):
        verifier = server.SharedTokenVerifier("tajny-token")
        for token in ("zly-token", "tajny-toke", "", "tajny-token "):
            self.assertIsNone(await verifier.verify_token(token), token)

    def test_na_azure_bez_tokenu_serwer_nie_startuje(self):
        with mock.patch.dict(server.os.environ, {"WEBSITE_SITE_NAME": "aplikacja"}, clear=True):
            with self.assertRaises(SystemExit):
                server.make_auth()

    def test_lokalnie_bez_tokenu_serwer_startuje(self):
        with mock.patch.dict(server.os.environ, {}, clear=True):
            self.assertIsNone(server.make_auth())


if __name__ == "__main__":
    unittest.main()
