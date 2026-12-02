# Czat AI z lokalnym modelem i własnymi narzędziami MCP na Azure

Lokalny model z Ollamy dostępny w OpenWebUI przez LiteLLM. Narzędzia daje własny serwer FastMCP, który działa w Azure App Service i zapisuje notatki w Azure Blob Storage.

```
Przeglądarka
    │
    ▼
OpenWebUI :3000  (Docker)
    │  modele: /v1    narzędzia: /mcp
    ▼
LiteLLM :4000  (Docker)
    ├──► Ollama :11434  (bezpośrednio na komputerze)
    └──► https://<aplikacja>.azurewebsites.net/mcp  (Azure App Service, token Bearer)
              │  tożsamość zarządzana
              ▼
         Azure Blob Storage: notes/notes.json
```

OpenWebUI łączy się wyłącznie z LiteLLM. Ollama działa poza Dockerem, bo kontenery na macOS nie mają dostępu do GPU. Kod serwera MCP trafia na Azure przez pipeline GitHub Actions po każdej zmianie w `mcp-server/`.

## Narzędzia MCP

| Narzędzie | Działanie |
|---|---|
| `current_time` | Zwraca datę i godzinę (domyślnie `Europe/Warsaw`) |
| `add_note` | Zapisuje notatkę w blobie na Azure |
| `list_notes` | Zwraca zapisane notatki |

## Wymagania

- macOS (sprawdzone na Apple M1, 16 GB RAM)
- [Docker Desktop](https://www.docker.com/products/docker-desktop/) z Compose
- [Ollama](https://ollama.com/download)
- ok. 15 GB wolnego miejsca (szacunek: model i obrazy)
- wolne porty 3000 i 4000
- dostęp do internetu i działający serwer MCP na Azure (zasoby tworzy sekcja [Azure: zasoby dla serwera MCP](#azure-zasoby-dla-serwera-mcp))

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

`MCP_AUTH_TOKEN` musi mieć tę samą wartość co ustawienie aplikacji na Azure (sekcja Azure, krok 3). Gdy zmienisz go w jednym miejscu, zmień też w drugim.

Nie publikuj pliku `.env`. W repozytorium pomija go `.gitignore`.

### 3. Adres serwera MCP

W [`litellm/config.yaml`](litellm/config.yaml) pole `url` wskazuje aplikację na Azure. Przy własnych zasobach wpisz tam adres swojej aplikacji (`https://<aplikacja>.azurewebsites.net/mcp`). Token LiteLLM bierze z `.env` przez `auth_value: os.environ/MCP_AUTH_TOKEN`.

### 4. Kontenery

```bash
docker compose up -d
```

```bash
docker compose ps
```

Poczekaj, aż `litellm` i `open-webui` będą `healthy`. Pierwszy start może potrwać kilka minut. Bez `MCP_AUTH_TOKEN` w `.env` Compose zatrzyma się z komunikatem `Brak MCP_AUTH_TOKEN w .env`.

### 5. Sprawdzenie LiteLLM

Lista modeli, powinien być `qwen2.5`:

```bash
source .env && curl http://localhost:4000/v1/models -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

Lista narzędzi, powinny być trzy, a `server_outcomes` powinno mieć status `ok`:

```bash
source .env && curl http://localhost:4000/mcp-rest/tools/list -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

Darmowy plan F1 usypia aplikację po ok. 20 minutach bez ruchu, więc pierwsze żądanie po przerwie może trwać kilkadziesiąt sekund.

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

   Kliknij **Verify Connection**, potem **Save**. OpenWebUI łączy się z LiteLLM, a nie bezpośrednio z Azure, więc nie potrzebuje tokenu MCP.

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

Model może napisać, że zapisał notatkę, choć nie wywołał narzędzia, dlatego sprawdź blob na Azure. Odczyt wymaga roli do danych (sekcja Azure, krok 5) i nazwy konta Storage (`az storage account list -g rg-zadanie-mcp --query '[].name' -o tsv`):

```bash
az storage blob download --account-name <konto> -c notes -n notes.json --auth-mode login
```

oraz ruch do serwera MCP. Polecenie pokazuje logi aplikacji na żywo, zatrzymasz je **Ctrl + C**. Szukaj linii `"POST /mcp HTTP/1.1" 200 OK`:

```bash
az webapp log tail -n <aplikacja> -g rg-zadanie-mcp
```

## Zatrzymanie i ponowne uruchomienie

```bash
docker compose stop
```

```bash
docker compose up -d
```

> `docker compose down -v` trwale usuwa konto, czaty i ustawienia OpenWebUI. Notatki na Azure zostają.

Po zmianach w plikach:

| Zmiana | Co zrobić |
|---|---|
| `mcp-server/` | commit i push do `main`, pipeline wdroży serwer na Azure (zakładka **Actions**) |
| `litellm/config.yaml` | `docker compose restart litellm` |
| `MCP_AUTH_TOKEN` w `.env` | ustaw tę samą wartość na Azure (sekcja Azure, krok 3), potem `docker compose up -d --force-recreate litellm` |

## Lokalny serwer MCP zamiast Azure

Do testów bez internetu serwer MCP może działać w Dockerze, z notatkami w wolumenie `mcp-data`. Jest w profilu `local`, więc zwykłe `docker compose up -d` go pomija.

1. W `litellm/config.yaml` zmień `url` na `http://mcp-server:8000/mcp`. Lokalny serwer nie wymaga tokenu, więc pola `auth_type` i `auth_value` mogą zostać.
2. Uruchom serwer i zrestartuj LiteLLM:

   ```bash
   docker compose --profile local up -d --build mcp-server
   ```

   ```bash
   docker compose restart litellm
   ```

3. Notatki lokalne:

   ```bash
   docker exec mcp-server cat /data/notes.json
   ```

Powrót do Azure: przywróć adres aplikacji w `config.yaml`, zrestartuj LiteLLM i zatrzymaj serwer poleceniem `docker compose --profile local stop mcp-server`.

## Rozwiązywanie problemów

| Objaw | Rozwiązanie |
|---|---|
| `curl: (52) Empty reply from server` | LiteLLM jeszcze startuje, poczekaj na `healthy` |
| `401` z LiteLLM | Wczytaj klucz (`source .env`) lub wykonaj `docker compose up -d --force-recreate` |
| Błąd połączenia z Ollamą | Sprawdź, czy Ollama działa: `curl http://localhost:11434/api/tags` |
| Brak modelu w OpenWebUI | Sprawdź adres i klucz w **Connections**; po pierwszym starcie są zapisane w bazie i zmiana w Compose może ich nie zaktualizować |
| Model zmyśla godzinę | Sprawdź, czy połączenie ma typ MCP, a narzędzia są włączone w czacie |
| `Tool server data not found for mcp` w logach OpenWebUI | Czat używa starego ID narzędzia: odśwież stronę, zacznij nowy czat i włącz narzędzia ponownie |
| Pusta lista narzędzi lub błąd w `server_outcomes` | Sprawdź, czy serwer żyje: `curl https://<aplikacja>.azurewebsites.net/health` (powinno być `{"status":"ok"}`), potem `docker compose restart litellm` |
| `401` od serwera MCP w `docker compose logs litellm` | `MCP_AUTH_TOKEN` w `.env` różni się od ustawienia na Azure: ustaw tę samą wartość w obu miejscach |
| Pierwsza odpowiedź z narzędziem trwa długo | Aplikacja na F1 była uśpiona; kolejne odpowiedzi są szybkie |
| `403` i strona „Site Disabled” | Wyczerpany dzienny limit 60 minut procesora na F1; aplikacja wróci następnego dnia |
| Serwer na Azure nie wstaje | Logi startu: `az webapp log tail -n <aplikacja> -g rg-zadanie-mcp`; bez `MCP_AUTH_TOKEN` w ustawieniach aplikacji serwer celowo się nie uruchamia |
| `Brak MCP_AUTH_TOKEN w .env` przy `docker compose up` | Dopisz token do `.env` (Uruchomienie, krok 2) |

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

## Azure: zasoby dla serwera MCP

Serwer MCP działa w Azure App Service, a notatki są w Azure Storage. Polecenia poniżej tworzą wszystkie zasoby od zera. Potrzebujesz [Azure CLI](https://learn.microsoft.com/cli/azure/install-azure-cli) (`brew install azure-cli`), roli Owner w subskrypcji i pliku `.env` z `MCP_AUTH_TOKEN`.

```bash
az login
```

### 1. Nazwy

Nazwy konta Storage i aplikacji muszą być unikalne w całym Azure, dlatego mają losową końcówkę. Wykonaj ten blok i wszystkie kolejne w tym samym oknie terminala:

```bash
SUFFIX=$(openssl rand -hex 3)
RG=rg-zadanie-mcp
LOCATION=polandcentral
APP_LOCATION=swedencentral
STORAGE=stzadaniemcp$SUFFIX
PLAN=asp-zadanie-mcp
APP=zadanie-mcp-$SUFFIX
```

Plan i aplikacja są w `swedencentral`, bo subskrypcja Free Trial nie może tworzyć darmowych planów F1 w `polandcentral`, `northeurope` ani `germanywestcentral`. Jeśli w innym oknie potrzebujesz nazw istniejących zasobów, wypisz je poleceniem `az resource list -g rg-zadanie-mcp -o table`.

### 2. Grupa zasobów i Storage

```bash
az group create -n $RG -l $LOCATION --tags projekt=zadanie-mcp
```

```bash
az storage account create -n $STORAGE -g $RG -l $LOCATION --kind StorageV2 --sku Standard_LRS --access-tier Hot --https-only true --min-tls-version TLS1_2 --allow-blob-public-access false --allow-shared-key-access false
```

```bash
az storage container-rm create --storage-account $STORAGE -g $RG -n notes --public-access off
```

Dostęp kluczem konta jest wyłączony: do notatek można się dostać tylko tożsamością z nadaną rolą.

### 3. Aplikacja

```bash
az appservice plan create -n $PLAN -g $RG -l $APP_LOCATION --is-linux --sku F1
```

```bash
az webapp create -n $APP -g $RG -p $PLAN --runtime "PYTHON:3.12" --https-only true
```

```bash
az webapp config set -n $APP -g $RG --ftps-state Disabled --min-tls-version 1.2 --startup-file "python server.py" --generic-configurations '{"healthCheckPath":"/health"}'
```

Ustawienia aplikacji z tokenem z `.env` (`-o none` sprawia, że token nie pojawia się w terminalu):

```bash
az webapp config appsettings set -n $APP -g $RG -o none --settings WEBSITES_PORT=8000 SCM_DO_BUILD_DURING_DEPLOYMENT=true AZURE_STORAGE_ACCOUNT_URL=https://$STORAGE.blob.core.windows.net "MCP_AUTH_TOKEN=$(grep '^MCP_AUTH_TOKEN=' .env | cut -d= -f2-)"
```

### 4. Dostęp aplikacji do notatek

Aplikacja dostaje własną tożsamość i prawo zapisu tylko w kontenerze `notes`:

```bash
PRINCIPAL_ID=$(az webapp identity assign -n $APP -g $RG --query principalId -o tsv)
```

```bash
az role assignment create --assignee-object-id $PRINCIPAL_ID --assignee-principal-type ServicePrincipal --role "Storage Blob Data Contributor" --scope "$(az storage account show -n $STORAGE -g $RG --query id -o tsv)/blobServices/default/containers/notes"
```

### 5. Sprawdzenie

Ustawienia aplikacji, z ukrytą wartością tokenu:

```bash
az webapp config appsettings list -n $APP -g $RG --query "[].{nazwa:name, wartosc: (name=='MCP_AUTH_TOKEN' && '***') || value}" -o table
```

Żeby samemu czytać notatki z terminala, nadaj swojemu kontu rolę tylko do odczytu na kontenerze `notes` (rola Owner nie daje dostępu do danych w blobach):

```bash
az role assignment create --assignee-object-id "$(az ad signed-in-user show --query id -o tsv)" --assignee-principal-type User --role "Storage Blob Data Reader" --scope "$(az storage account show -n $STORAGE -g $RG --query id -o tsv)/blobServices/default/containers/notes"
```

Uprawnienia do kontenera `notes`:

```bash
az role assignment list --scope "$(az storage account show -n $STORAGE -g $RG --query id -o tsv)/blobServices/default/containers/notes" -o table
```

Adres aplikacji to `https://$APP.azurewebsites.net`. Kod trafia tam przez pipeline GitHub Actions (następna sekcja). Plan F1 usypia aplikację po ok. 20 minutach bez ruchu, więc pierwsze żądanie po przerwie może trwać kilkadziesiąt sekund.

### 6. Pipeline GitHub Actions

Plik [`.github/workflows/deploy-mcp.yml`](.github/workflows/deploy-mcp.yml) wdraża serwer na App Service:

- uruchamia się po pushu do `main`, który zmienia `mcp-server/` lub sam plik pipeline'u, albo ręcznie przyciskiem **Run workflow** w zakładce **Actions**,
- uruchamia testy serwera, a gdy nie przejdą, niczego nie wdraża,
- loguje się do Azure przez OIDC, więc w GitHubie nie ma żadnego hasła do Azure,
- wysyła na Azure `server.py` i `requirements.txt`, a Azure sam instaluje biblioteki,
- sprawdza, że `/health` odpowiada `200`, a `/mcp` bez tokenu `401`. Inaczej kończy się błędem.

Pipeline loguje się jako tożsamość, której Azure ufa tylko dla gałęzi `main` tego repozytorium i która może tylko wdrażać tę jedną aplikację:

```bash
GH_ID=$(az identity create -n id-zadanie-github -g $RG -l $LOCATION --tags projekt=zadanie-mcp --query principalId -o tsv)
```

GitHub opisuje repozytorium w tokenie stałymi numerami konta i repozytorium (np. `repo:Uciok@84734904/Zadanie@1479213950`), więc zmiana nazwy repozytorium nie przenosi zaufania na inne. Odczytaj ten opis dla swojego repozytorium (zamień `Uciok/Zadanie`):

```bash
SUBJECT_PREFIX=$(gh api repos/Uciok/Zadanie/actions/oidc/customization/sub -q .sub_claim_prefix)
```

```bash
az identity federated-credential create --identity-name id-zadanie-github -g $RG -n github-main --issuer https://token.actions.githubusercontent.com --subject "${SUBJECT_PREFIX}:ref:refs/heads/main" --audiences api://AzureADTokenExchange
```

```bash
az role assignment create --assignee-object-id $GH_ID --assignee-principal-type ServicePrincipal --role "Website Contributor" --scope "$(az webapp show -n $APP -g $RG --query id -o tsv)"
```

W repozytorium we własnym GitHubie zamień `Uciok/Zadanie` na swoje. Identyfikatory zapisz jako zmienne repozytorium. To nie są sekrety: bez zaufania ustawionego wyżej nic nie pozwalają zrobić.

```bash
gh variable set AZURE_CLIENT_ID --body "$(az identity show -n id-zadanie-github -g $RG --query clientId -o tsv)"
```

```bash
gh variable set AZURE_TENANT_ID --body "$(az account show --query tenantId -o tsv)"
```

```bash
gh variable set AZURE_SUBSCRIPTION_ID --body "$(az account show --query id -o tsv)"
```

```bash
gh variable set AZURE_WEBAPP_NAME --body "$APP"
```

Przebieg ostatniego uruchomienia:

```bash
gh run watch
```

### Usunięcie wszystkiego

```bash
az group delete --name rg-zadanie-mcp
```

Usuwa wszystkie zasoby razem z notatkami, nieodwracalnie: Storage, aplikację, plan, tożsamość GitHuba i nadane role. Polecenie pyta o potwierdzenie i trwa kilka minut. Sprawdzenie, że grupa zniknęła (wynik `false`):

```bash
az group exists --name rg-zadanie-mcp
```

Zmienne w GitHubie zostają. Pipeline nie zaloguje się już do Azure, a zmienne usuniesz poleceniem `gh variable delete <NAZWA>` albo w **Settings → Secrets and variables → Actions**. Po usunięciu zasobów przełącz LiteLLM na [lokalny serwer MCP](#lokalny-serwer-mcp-zamiast-azure).

## Struktura projektu

```
.
├── .env                   # klucze (nie publikować)
├── .env.example           # wzór pliku .env
├── .github/workflows/
│   └── deploy-mcp.yml     # pipeline wdrożenia na Azure
├── .gitignore
├── docker-compose.yml     # OpenWebUI, LiteLLM, lokalny serwer MCP (profil local)
├── litellm/
│   └── config.yaml        # model i adres serwera MCP na Azure
├── mcp-server/
│   ├── Dockerfile         # tylko do uruchomienia lokalnego
│   ├── requirements.txt   # biblioteki (Docker i Azure)
│   ├── server.py          # narzędzia FastMCP
│   └── test_notes.py      # testy
└── openspec/              # specyfikacje i plan zmian (OpenSpec)
```

Obrazy LiteLLM (`main-stable`) i OpenWebUI (`main`) nie mają przypiętej wersji, więc po aktualizacji nazwy pól lub zachowanie mogą się zmienić.
