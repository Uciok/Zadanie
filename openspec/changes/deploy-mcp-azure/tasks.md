# Zadania

## 1. Przygotowanie Azure CLI i uprawnień

- [x] 1.1 Zainstalować Azure CLI (`brew install azure-cli`) i sprawdzić, że `az version` pokazuje wersję
- [x] 1.2 Zalogować się (`az login`), wybrać subskrypcję i sprawdzić, że `az account show` pokazuje stan `Enabled`
- [x] 1.3 Sprawdzić, czy konto ma rolę Owner lub User Access Administrator w subskrypcji (`az role assignment list --assignee <ja> --all`); wynik decyduje o wariancie podstawowym lub awaryjnym (design.md, decyzje 5 i 7)
- [x] 1.4 Zarejestrować dostawców `Microsoft.Web`, `Microsoft.Storage`, `Microsoft.ManagedIdentity` i sprawdzić, że mają stan `Registered`

## 2. Kod serwera MCP

- [x] 2.1 Utworzyć `mcp-server/requirements.txt` z przypiętymi wersjami `fastmcp`, `tzdata`, `azure-storage-blob`, `azure-identity` i przestawić `Dockerfile` na ten plik; sprawdzić, że `docker compose build mcp-server` przechodzi
- [x] 2.2 Wydzielić w `server.py` odczyt i zapis notatek z trzema trybami (blob z Managed Identity, blob z connection string, plik) wybieranymi zmiennymi środowiskowymi; sprawdzić lokalnie, że bez zmiennych Azure notatki dalej trafiają do `/data/notes.json`
- [x] 2.3 Dodać zapis bloba z kontrolą ETag i ponowieniami (maks. 10) oraz blokadę dla pliku; sprawdzić testem `mcp-server/test_notes.py`, że 10 równoczesnych `add_note` daje 10 notatek o różnych numerach
- [x] 2.4 Sprawić, by błąd magazynu dawał błąd narzędzia zamiast komunikatu „Zapisano”; sprawdzić testem z niedostępnym magazynem
- [x] 2.5 Dodać token (`MCP_AUTH_TOKEN`, weryfikator tokenu), trasę `GET /health` i port ze zmiennej `PORT`; sprawdzić lokalnie `curl`em: `/health` → 200, `/mcp` bez tokenu → 401, z tokenem lista 3 narzędzi
- [x] 2.6 Dodać `MCP_AUTH_TOKEN` do `.env.example` i opisać w README zmienne środowiskowe serwera; sprawdzić, że `git grep` nie znajduje wartości tokenu

## 3. Zasoby w Azure

- [x] 3.1 Utworzyć grupę zasobów `rg-zadanie-mcp` w `polandcentral` (lub `westeurope`); sprawdzić `az group show`
- [x] 3.2 Utworzyć Storage Account (StorageV2, Standard_LRS, bez publicznego dostępu do blobów, TLS 1.2) i kontener `notes`; sprawdzić `az storage container-rm show`
- [x] 3.3 Utworzyć App Service Plan (Linux, F1) i Web App z Pythonem 3.12, HTTPS only; sprawdzić, że adres `https://<aplikacja>.azurewebsites.net` odpowiada
- [x] 3.4 Ustawić polecenie startowe `python server.py` i ustawienia aplikacji (`WEBSITES_PORT`, `SCM_DO_BUILD_DURING_DEPLOYMENT`, `AZURE_STORAGE_ACCOUNT_URL`, `MCP_AUTH_TOKEN`) oraz Health check na `/health`; sprawdzić `az webapp config appsettings list` (bez wypisywania wartości tokenu)
- [x] 3.5 Włączyć tożsamość systemową Web App i nadać jej rolę Storage Blob Data Contributor na kontenerze `notes` (albo w wariancie awaryjnym ustawić connection string); sprawdzić `az role assignment list --scope <kontener>`
- [x] 3.6 Zapisać użyte polecenia `az` w README w sekcji o Azure; sprawdzić, że da się je wykonać po kolei z podstawionymi nazwami

## 4. Pipeline GitHub Actions

- [x] 4.1 Utworzyć tożsamość `id-zadanie-github` z poświadczeniem federacyjnym dla `repo:Uciok@84734904/Zadanie@1479213950:ref:refs/heads/main` i rolą Website Contributor na Web App (albo w wariancie awaryjnym publish profile w sekrecie); sprawdzić `az identity federated-credential list`
- [x] 4.2 Ustawić zmienne repozytorium `AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`, `AZURE_WEBAPP_NAME` (`gh variable set`); sprawdzić `gh variable list`
- [x] 4.3 Napisać `.github/workflows/deploy-mcp.yml` (wyzwalacze, test importu, logowanie OIDC, wdrożenie, sprawdzenie `/health` i 401, `concurrency`); sprawdzić składnię i opisać pipeline w README
- [x] 4.4 Wypchnąć zmiany na `main` i sprawdzić, że pipeline kończy się sukcesem (`gh run watch`), a `/health` na Azure zwraca 200
- [ ] 4.5 Sprawdzić, że commit zmieniający tylko `README.md` nie uruchamia wdrożenia, a **Run workflow** uruchamia je ręcznie

## 5. Notatki na Azure

- [ ] 5.1 Wywołać `add_note` i `list_notes` na serwerze w Azure (z tokenem) i sprawdzić, że blob `notes/notes.json` zawiera notatkę (`az storage blob download --auth-mode login`)
- [ ] 5.2 Zrestartować Web App i sprawdzić, że `list_notes` zwraca te same notatki
- [ ] 5.3 Wysłać kilka równoczesnych `add_note` do serwera w Azure i sprawdzić, że w blobie są wszystkie notatki z różnymi numerami

## 6. LiteLLM i OpenWebUI

- [ ] 6.1 Sprawdzić w dokumentacji LiteLLM nazwy pól tokenu w `mcp_servers` i ustawić w `litellm/config.yaml` adres serwera na Azure z tokenem z `.env`; sprawdzić, że `/mcp-rest/tools/list` w LiteLLM zwraca 3 narzędzia
- [ ] 6.2 Przenieść lokalną usługę `mcp-server` do profilu `local` i usunąć zależność LiteLLM od niej; sprawdzić, że `docker compose up -d` uruchamia tylko LiteLLM i OpenWebUI
- [ ] 6.3 Przetestować w OpenWebUI pytania o godzinę, zapis i odczyt notatek; sprawdzić, że nowa notatka jest w blobie na Azure, a w logach App Service są żądania `POST /mcp`
- [ ] 6.4 Zaktualizować README (schemat architektury, uruchomienie, rozwiązywanie problemów, usuwanie zasobów Azure) i sprawdzić, że opisane polecenia działają

## Workflow follow-up

- Po akceptacji wyników zarchiwizować zmianę (`openspec archive deploy-mcp-azure`), żeby specyfikacje trafiły do `openspec/specs/`.
- Sprawdzić `openspec validate --strict` po archiwizacji.
