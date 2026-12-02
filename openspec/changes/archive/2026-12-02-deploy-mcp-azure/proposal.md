# Propozycja: serwer MCP na Azure

## Dlaczego

Serwer narzędzi FastMCP działa dziś tylko lokalnie, w kontenerze Dockera, a notatki leżą w pliku `/data/notes.json` w wolumenie na jednym komputerze. Nowe wytyczne wymagają, żeby serwer działał w chmurze Azure, notatki były trzymane w Azure Storage, a wdrożenie odbywało się automatycznie z repozytorium na GitHubie.

## Co się zmienia

- Serwer MCP działa jako aplikacja webowa na **Azure App Service** (Linux, Python) pod adresem `https://<nazwa>.azurewebsites.net/mcp`.
- Notatki są zapisywane w **Azure Blob Storage** jako jeden plik `notes.json`, aktualizowany przy każdym `add_note`. Uruchomiony lokalnie serwer nadal może zapisywać notatki w pliku.
- Dwa równoczesne zapisy notatek nie nadpisują się nawzajem.
- Serwer na Azure jest dostępny z internetu, więc **wymaga tokenu** (nagłówek `Authorization: Bearer ...`). Bez tokenu nie da się użyć narzędzi.
- Serwer udostępnia publiczny adres kontrolny `/health`, który nie zdradza żadnych danych.
- Nowy pipeline **GitHub Actions** wdraża serwer na App Service po każdym pushu do `main`, który zmienia `mcp-server/`, oraz na żądanie z zakładki Actions.
- GitHub i aplikacja logują się do Azure bez haseł zapisanych w repozytorium (tożsamości zarządzane i OIDC).
- Lokalny LiteLLM łączy się z serwerem MCP na Azure zamiast z lokalnym kontenerem. **BREAKING** dla lokalnego uruchomienia: do działania narzędzi potrzebny jest token w `.env` i działający serwer na Azure.
- README opisuje konfigurację Azure, pipeline i zmienne środowiskowe.

## Możliwości (capabilities)

### Nowe

- `notes-storage`: gdzie i jak serwer MCP trwale przechowuje notatki (blob w Azure albo plik lokalny) i jak chroni je przed utratą przy równoczesnych zapisach.
- `mcp-server-access`: kto może korzystać z narzędzi serwera MCP (token Bearer) i co jest dostępne bez tokenu (`/health`).
- `mcp-server-deployment`: jak kod z repozytorium trafia na Azure App Service (pipeline GitHub Actions) i jak sprawdzić, że wdrożenie się udało.

### Zmienione

Brak. Projekt nie ma jeszcze żadnych specyfikacji w `openspec/specs/`.

## Wpływ

- **Kod:** `mcp-server/server.py` (zapis notatek, token, `/health`, port), nowy `mcp-server/requirements.txt`, `mcp-server/Dockerfile`.
- **Konfiguracja:** `litellm/config.yaml` (adres serwera na Azure i token), `docker-compose.yml`, `.env.example` (nowa zmienna z tokenem).
- **Nowe pliki:** `.github/workflows/deploy-mcp.yml`.
- **Zależności:** biblioteki `azure-storage-blob` i `azure-identity`.
- **Azure:** grupa zasobów, Storage Account z kontenerem, App Service Plan, Web App, tożsamość zarządzana dla GitHuba, przypisania ról. Używamy wyłącznie darmowego planu Free (F1); po bezczynności aplikacja usypia i pierwsza odpowiedź trwa dłużej, co akceptujemy. Storage kosztuje grosze miesięcznie.
- **GitHub:** zmienne repozytorium z identyfikatorami Azure (nie są tajne).
- **Dokumentacja:** `README.md`.
