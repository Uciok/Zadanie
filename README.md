# Lokalny czat AI z własnymi narzędziami MCP

Lokalny model z Ollamy dostępny w OpenWebUI przez LiteLLM, z własnym serwerem FastMCP.

```
Przeglądarka
    │
    ▼
OpenWebUI :3000  (Docker)
    │  modele: /v1    narzędzia: /mcp
    ▼
LiteLLM :4000  (Docker)
    ├──► Ollama :11434      (bezpośrednio na komputerze)
    └──► FastMCP :8000/mcp  (Docker, bez portu na zewnątrz)
```

OpenWebUI łączy się wyłącznie z LiteLLM. Ollama działa poza Dockerem, bo kontenery na macOS nie mają dostępu do GPU.

## Narzędzia MCP

| Narzędzie | Działanie |
|---|---|
| `current_time` | Zwraca datę i godzinę (domyślnie `Europe/Warsaw`) |
| `add_note` | Zapisuje notatkę |
| `list_notes` | Zwraca zapisane notatki |

## Wymagania

- macOS (sprawdzone na Apple M1, 16 GB RAM)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) z Compose
- [Ollama](https://ollama.com/download)
- ok. 15 GB wolnego miejsca (szacunek: model i obrazy)
- wolne porty 3000 i 4000

Sprawdzone wersje: Ollama 0.40.19, LiteLLM 1.111.1, OpenWebUI 0.13.5, FastMCP 4.2.6.

## Uruchomienie

Wszystkie polecenia wykonuj w folderze projektu. Docker i Ollama muszą być włączone.

### 1. Model

```bash
ollama pull qwen2.5:7b
```

### 2. Klucze

Utwórz `.env` (polecenie nie nadpisze istniejącego pliku):

```bash
[ -f .env ] || (umask 077; printf 'LITELLM_MASTER_KEY=sk-%s\nWEBUI_SECRET_KEY=%s\nMCP_AUTH_TOKEN=%s\n' "$(openssl rand -hex 24)" "$(openssl rand -hex 32)" "$(openssl rand -hex 32)" > .env)
```

Jeśli masz `.env` z wcześniejszej wersji projektu, dopisz tylko brakujący token:

```bash
grep -q '^MCP_AUTH_TOKEN=' .env || printf 'MCP_AUTH_TOKEN=%s\n' "$(openssl rand -hex 32)" >> .env
```

Możesz też skopiować `.env.example` do `.env` i uzupełnić wszystkie wartości ręcznie.

Nie publikuj pliku `.env`. W repozytorium pomija go `.gitignore`.

### 3. Kontenery

```bash
docker compose up -d --build
```

```bash
docker compose ps
```

Poczekaj, aż `mcp-server`, `litellm` i `open-webui` będą `healthy`. Pierwszy start może potrwać kilka minut.

### 4. Sprawdzenie LiteLLM

Lista modeli, powinien być `qwen2.5`:

```bash
source .env && curl http://localhost:4000/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

Lista narzędzi, powinny być trzy:

```bash
source .env && curl http://localhost:4000/mcp-rest/tools/list -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

## Konfiguracja OpenWebUI

Te ustawienia są zapisane w wolumenie Dockera, a nie w plikach projektu. Trzeba je wykonać raz, po pierwszym uruchomieniu. Nazwy pól pochodzą z wersji 0.13.5.

1. Otwórz <http://localhost:3000> i utwórz konto. Pierwsze konto zostaje administratorem.

2. Skopiuj klucz LiteLLM do schowka:

   ```bash
   grep '^LITELLM_MASTER_KEY=' .env | cut -d= -f2 | tr -d '\n' | pbcopy
   ```

3. W **Admin Settings → Integrations → Tool Servers** kliknij **Add Connection**:

   | Pole | Wartość |
   |---|---|
   | Type | **MCP (Streamable HTTP)**, nie OpenAPI |
   | Connection ID | `mcp` |
   | Name | `Moje narzędzia` |
   | URL | `http://litellm:4000/mcp` |
   | Auth | **Bearer** i klucz ze schowka |

   Kliknij **Verify Connection**, potem **Save**.

4. W **Admin Settings → Models → qwen2.5**:
   - w **Tools** zaznacz `Moje narzędzia`,
   - wyłącz wbudowane narzędzia (**Builtin Tools**), co najmniej czas i notatki, bo model może użyć ich zamiast własnych,
   - zostaw **Function Calling** na **Default** lub **Native**.

5. Odśwież stronę (**Cmd + Shift + R**) i rozpocznij nowy czat.

## Test

W czacie z modelem `qwen2.5` sprawdź pod **+**, czy `Moje narzędzia` są włączone, i wpisz:

| Wiadomość | Oczekiwane narzędzie |
|---|---|
| `Która jest teraz godzina?` | `current_time` |
| `Zapisz notatkę: jutro oddać zadanie` | `add_note` |
| `Pokaż moje notatki` | `list_notes` |

W czacie narzędzia mają prefiksy, np. `mcp_moje_narzedzia-current_time`.

Model może napisać, że zapisał notatkę, choć nie wywołał narzędzia, dlatego sprawdź plik (powstaje przy pierwszej notatce):

```bash
docker exec mcp-server cat /data/notes.json
```

oraz ruch do serwera MCP:

```bash
docker logs --since 5m mcp-server 2>&1 | grep POST
```

## Zatrzymanie i ponowne uruchomienie

```bash
docker compose stop
```

```bash
docker compose up -d
```

> `docker compose down -v` trwale usuwa konto, czaty, ustawienia OpenWebUI i notatki.

Po zmianach w plikach:

| Zmiana | Polecenie |
|---|---|
| `mcp-server/server.py` | `docker compose up -d --build mcp-server` |
| `litellm/config.yaml` | `docker compose restart litellm` |

## Rozwiązywanie problemów

| Objaw | Rozwiązanie |
|---|---|
| `curl: (52) Empty reply from server` | LiteLLM jeszcze startuje, poczekaj na `healthy` |
| `401` z LiteLLM | Wczytaj klucz (`source .env`) lub wykonaj `docker compose up -d --force-recreate` |
| Błąd połączenia z Ollamą | Sprawdź, czy Ollama działa: `curl http://localhost:11434/api/tags` |
| Brak modelu w OpenWebUI | Sprawdź adres i klucz w **Connections**; po pierwszym starcie są zapisane w bazie i zmiana w Compose może ich nie zaktualizować |
| Model zmyśla godzinę | Sprawdź, czy połączenie ma typ MCP, a narzędzia są włączone w czacie |
| `Tool server data not found for mcp` w logach OpenWebUI | Czat używa starego ID narzędzia: odśwież stronę, zacznij nowy czat i włącz narzędzia ponownie |
| Pusta lista narzędzi | Sprawdź `docker compose logs mcp-server`, potem `docker compose restart litellm` |

## Serwer MCP: ustawienia i testy

Ten sam `server.py` działa lokalnie i na Azure. Tryb wybierają zmienne środowiskowe:

| Zmienna | Znaczenie | Gdy nie jest ustawiona |
|---|---|---|
| `AZURE_STORAGE_ACCOUNT_URL` | Adres konta Storage, np. `https://<konto>.blob.core.windows.net`. Notatki trafiają do bloba `notes/notes.json`, a serwer loguje się do Azure tożsamością zarządzaną | sprawdzana jest kolejna zmienna |
| `AZURE_STORAGE_CONNECTION_STRING` | Wariant awaryjny: blob z kluczem konta zamiast tożsamości | notatki trafiają do pliku |
| `NOTES_FILE` | Plik z notatkami | `notes.json` w bieżącym folderze |
| `MCP_AUTH_TOKEN` | Token wymagany w nagłówku `Authorization: Bearer ...` | brak tokenu; na Azure serwer wtedy nie wystartuje |
| `PORT` | Port serwera | `8000` |

Przy starcie serwer wypisuje w logu wybrany tryb, np. `Dostęp: wymagany token` i `Notatki: blob <konto>/notes/notes.json`.

Adres `GET /health` odpowiada `{"status":"ok"}` bez tokenu, a `/mcp` bez poprawnego tokenu odpowiada `401`.

Testy (zapis notatek, równoczesne zapisy, błędy magazynu, token) uruchamia się w folderze `mcp-server` w środowisku z bibliotekami z `requirements.txt`:

```bash
cd mcp-server && python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python -m unittest -v
```

## Struktura projektu

```
.
├── .env                   # klucze (nie publikować)
├── .env.example           # wzór pliku .env
├── .gitignore
├── docker-compose.yml     # OpenWebUI, LiteLLM, serwer MCP
├── litellm/
│   └── config.yaml        # model i serwer MCP
├── mcp-server/
│   ├── Dockerfile
│   ├── requirements.txt   # biblioteki (Docker i Azure)
│   ├── server.py          # narzędzia FastMCP
│   └── test_notes.py      # testy
└── openspec/              # specyfikacje i plan zmian (OpenSpec)
```

Obrazy LiteLLM (`main-stable`) i OpenWebUI (`main`) nie mają przypiętej wersji, więc po aktualizacji nazwy pól lub zachowanie mogą się zmienić.
