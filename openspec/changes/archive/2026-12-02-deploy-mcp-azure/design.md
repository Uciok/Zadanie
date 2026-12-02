# Projekt techniczny

## Kontekst

Motywacja: patrz `proposal.md`. Wymagania: patrz `specs/`.

Stan obecny:
- `mcp-server/server.py` (FastMCP 4.2.6) zapisuje notatki w pliku `NOTES_FILE` funkcjami `load_notes()` i `NOTES.write_text(...)`. Nie ma blokady przy równoczesnych zapisach.
- Serwer słucha na porcie 8000 pod ścieżką `/mcp`, bez uwierzytelnienia. Działa w sieci Dockera i nie ma portu wystawionego na zewnątrz.
- `litellm/config.yaml` łączy się z `http://mcp-server:8000/mcp`, a `docker-compose.yml` uruchamia LiteLLM dopiero, gdy kontener `mcp-server` jest `healthy`.
- Na Macu nie ma Azure CLI. GitHub CLI jest zalogowany na konto `Uciok`, repo `Uciok/Zadanie` jest publiczne.

## Cele i to, czego nie robimy

**Cele:**
- Jedna wersja `server.py`, która działa lokalnie (plik, bez tokenu) i na Azure (blob, z tokenem). Tryb wybierają zmienne środowiskowe.
- Zero haseł w repozytorium i w sekretach GitHuba w wariancie podstawowym.
- Najtańsza konfiguracja, która spełnia wytyczne.

**Nie robimy:**
- Nie przenosimy na Azure LiteLLM, OpenWebUI ani Ollamy.
- Nie budujemy infrastruktury jako kodu (Bicep, Terraform). Zasoby tworzymy poleceniami `az`, które zapisujemy w README.
- Nie dodajemy logowania użytkowników (OAuth). Wystarcza jeden wspólny token dla LiteLLM.
- Nie migrujemy notatek z lokalnego wolumenu do bloba (jest jedna testowa notatka).

## Decyzje

### 1. Wdrożenie kodu Pythona zamiast kontenera
App Service uruchamia kod na wbudowanym środowisku Python 3.12. Pipeline wysyła zawartość `mcp-server/`, a App Service instaluje zależności z `requirements.txt` podczas wdrożenia (ustawienie `SCM_DO_BUILD_DURING_DEPLOYMENT=true`). Polecenie startowe: `python server.py`.

- Alternatywa: obraz Dockera w Azure Container Registry. Odrzucona, bo dochodzi rejestr (płatny), logowanie do niego i budowanie obrazu w pipelinie. Dla jednego pliku Pythona to za dużo.
- `Dockerfile` zostaje do uruchomienia lokalnego i przechodzi na ten sam `requirements.txt`, żeby wersje bibliotek były jedne.

### 2. Port i adres
Serwer czyta port ze zmiennej `PORT`, domyślnie 8000. Na App Service ustawiamy `WEBSITES_PORT=8000`, żeby Azure wiedział, gdzie przekazywać ruch. Ścieżka `/mcp` się nie zmienia.

### 3. Plan App Service: tylko Free (F1)
Projekt ma działać na darmowym planie. F1 ma limit 60 minut procesora dziennie i usypia aplikację po ok. 20 minutach bezczynności, więc pierwsze żądanie po przerwie może trwać kilkadziesiąt sekund. Akceptujemy to dłuższe czekanie. Notatki są w blobie, więc uśpienie ich nie kasuje.

- Alternatywa: Basic (B1) z opcją Always On, ok. 13 USD miesięcznie. Odrzucona, bo jest płatna.
- Jeśli F1 nie jest dostępny w regionie, zmieniamy region, a nie plan. Tak się stało: subskrypcja Free Trial ma limit 0 planów F1 w `polandcentral`, `northeurope` i `germanywestcentral`, a `westeurope` jest dla niej zablokowany. Plan App Service i Web App działają w `swedencentral`, a grupa zasobów i Storage zostają w `polandcentral`. Oba regiony są w UE; opóźnienie między nimi (kilkadziesiąt ms na odczyt lub zapis notatki) i opłata za przesył kilku KB są pomijalne.

### 4. Magazyn notatek: jeden blob JSON z kontrolą ETag
Storage Account `StorageV2`, `Standard_LRS`, kontener `notes` bez publicznego dostępu, blob `notes.json`. Format danych taki sam jak dziś, więc kod narzędzi się nie zmienia, zmienia się tylko odczyt i zapis.

Zapis notatki:
1. Pobierz blob razem z jego **ETagiem** (znacznikiem wersji). Jeśli blobu nie ma, zacznij od pustej listy.
2. Dopisz notatkę z kolejnym numerem.
3. Zapisz blob z warunkiem „tylko jeśli ETag się nie zmienił” (`if_match`), a dla nowego blobu „tylko jeśli nie istnieje”.
4. Jeśli Azure odpowie `412` lub `409` (ktoś zapisał w międzyczasie), odczekaj losowy, rosnący czas i wróć do kroku 1. Maksymalnie 10 prób, potem błąd. Losowe czekanie sprawia, że kilku spóźnionych nie zderzy się znowu w tej samej chwili; 10 prób wystarcza, by 10 jednoczesnych zapisów zawsze się udało (w każdej rundzie wygrywa co najmniej jeden).

- Alternatywa: osobny blob na każdą notatkę. Odrzucona, bo wytyczne mówią o pliku z notatką, który się aktualizuje, a numeracja i tak wymaga wspólnego stanu.
- Alternatywa: Azure Table Storage lub baza danych. Odrzucona z tego samego powodu.
- Lokalny plik dostaje blokadę wątków (`threading.Lock`) obejmującą odczyt, zmianę i zapis, bo FastMCP uruchamia zwykłe funkcje narzędzi równolegle w wątkach. Plik zapisujemy najpierw jako `.tmp`, a potem podmieniamy, żeby przerwany zapis nie zostawił uszkodzonego JSON-a.

Wybór trybu: jeśli ustawione jest `AZURE_STORAGE_ACCOUNT_URL`, używamy bloba z Managed Identity. Jeśli ustawione jest `AZURE_STORAGE_CONNECTION_STRING`, używamy bloba z kluczem (wariant awaryjny). W przeciwnym razie używamy pliku `NOTES_FILE`.

Błędy magazynu: narzędzia zamieniają błędy Azure, dysku i uszkodzonego JSON-a na `ToolError` z krótkim polskim komunikatem, a pełne szczegóły trafiają tylko do logu serwera. Serwer ma `mask_error_details=True`, więc inne, nieprzewidziane błędy też nie pokazują modelowi adresów ani ścieżek. Klient Storage ponawia błędy tylko 2 razy z krótkimi przerwami (1 s, 3 s) zamiast domyślnych przerw od 15 s, żeby odpowiedź z błędem przyszła w kilka sekund, a nie po ok. 90 s.

### 5. Dostęp aplikacji do bloba: Managed Identity
Web App dostaje tożsamość systemową (*system-assigned managed identity*) i rolę **Storage Blob Data Contributor** tylko na kontenerze `notes`. Kod łączy się przez `DefaultAzureCredential` z biblioteki `azure-identity`. Żaden klucz Storage nie trafia do ustawień aplikacji.

- Alternatywa: connection string z kluczem konta w ustawieniach aplikacji. Prostsza, ale klucz daje pełny dostęp do całego konta Storage. Zostaje jako wariant awaryjny, gdy nie możesz nadawać ról.
- Ponieważ masz rolę Owner, wariant awaryjny nie jest potrzebny, więc na koncie Storage wyłączamy dostęp kluczem (`allowSharedKeyAccess=false`). Wtedy nawet wyciek klucza konta nic nie daje: do danych da się dostać tylko tożsamością z rolą. Kontener tworzymy przez API zarządzania (`az storage container-rm`), które nie wymaga klucza ani roli do danych.

### 6. Token dla serwera MCP: własny mały weryfikator na bazie `TokenVerifier` z FastMCP
FastMCP 4.2.6 ma gotowy `StaticTokenVerifier`, ale jego dokumentacja opisuje go jako narzędzie do testów, a token porównuje zwykłym wyszukaniem w słowniku. Dlatego `SharedTokenVerifier` dziedziczy po `TokenVerifier` i porównuje token z `MCP_AUTH_TOKEN` funkcją `hmac.compare_digest` (w stałym czasie). Weryfikator trafia do `FastMCP(auth=...)`. Bez zmiennej serwer działa bez uwierzytelnienia, ale tylko lokalnie: gdy jest ustawiona zmienna `WEBSITE_SITE_NAME` (ustawia ją Azure App Service), a tokenu brak, serwer kończy działanie z błędem zamiast startować bez zabezpieczenia.

`GET /health` dodajemy przez `@mcp.custom_route`. Trasy własne nie są objęte uwierzytelnieniem MCP, a odpowiedź zawiera tylko `{"status": "ok"}`. Ten sam adres ustawiamy jako *Health check* w App Service.

- Alternatywa: ograniczenie dostępu po IP w App Service. Odrzucona jako jedyne zabezpieczenie, bo domowe IP się zmienia.
- Token: 32 losowe bajty (`openssl rand -hex 32`), zapisany w ustawieniach aplikacji w Azure i w lokalnym `.env` jako `MCP_AUTH_TOKEN`.

### 7. Logowanie GitHuba do Azure: tożsamość użytkownika z OIDC
Tworzymy **user-assigned managed identity** `id-zadanie-github` z poświadczeniem federacyjnym dla `repo:Uciok@84734904/Zadanie@1479213950:ref:refs/heads/main` (GitHub podaje w tokenie stałe numery konta i repozytorium; opis bez numerów, `repo:Uciok/Zadanie:...`, Azure odrzucił błędem AADSTS700213). Dostaje ona rolę **Website Contributor** tylko na tej jednej Web App. Pipeline loguje się akcją `azure/login@v2` przez OIDC (`permissions: id-token: write`).

Identyfikatory (`AZURE_CLIENT_ID`, `AZURE_TENANT_ID`, `AZURE_SUBSCRIPTION_ID`) zapisujemy jako **zmienne** repozytorium, a nie sekrety, bo nie są tajne. Bez poświadczenia federacyjnego nic nie pozwalają zrobić.

- Alternatywa: rejestracja aplikacji w Entra ID (`az ad app create`). Odrzucona, bo na kontach studenckich i firmowych często nie ma do tego uprawnień. Tożsamość zarządzana wymaga tylko uprawnień w subskrypcji.
- Alternatywa awaryjna: *publish profile* (profil publikacji) w sekrecie GitHuba. Wymaga włączenia uwierzytelnienia Basic dla SCM w aplikacji. Używamy tylko, gdy nie da się nadać roli.

### 8. Pipeline
Plik `.github/workflows/deploy-mcp.yml`:
- uruchamia się na `push` do `main` ze zmianą w `mcp-server/**` lub w samym pliku pipeline'u oraz na `workflow_dispatch`,
- instaluje zależności i uruchamia testy z `test_notes.py` (zamiast samego testu importu; trwają ok. sekundy), a na Azure wysyła tylko `server.py` i `requirements.txt`,
- loguje się do Azure (OIDC) i wdraża folder `mcp-server/` akcją `azure/webapps-deploy@v3`,
- sprawdza `curl`em, że `/health` zwraca `200` (z ponowieniami, bo start trwa), a `/mcp` bez tokenu zwraca `401`,
- ma `concurrency`, żeby dwa wdrożenia nie szły jednocześnie.

### 9. LiteLLM i Docker Compose lokalnie
`litellm/config.yaml` wskazuje `https://<aplikacja>.azurewebsites.net/mcp` z tokenem z `.env` (`MCP_AUTH_TOKEN`). Dokładne nazwy pól uwierzytelnienia w `mcp_servers` sprawdzimy w dokumentacji LiteLLM w wersji z obrazu, przy realizacji.

Usługa `mcp-server` w `docker-compose.yml` zostaje do testów lokalnych, ale w profilu `local` (uruchamia się tylko z `--profile local`). LiteLLM przestaje od niej zależeć.

## Ryzyka i kompromisy

- [Brak uprawnień do nadawania ról w subskrypcji] → wariant awaryjny: connection string dla Storage i publish profile dla GitHuba. Sprawdzamy uprawnienia na początku, zanim cokolwiek utworzymy.
- [F1 usypia aplikację, pierwsze żądanie trwa długo] → akceptujemy dłuższe czekanie. Pipeline ma ponowienia przy sprawdzaniu `/health`. Jeśli LiteLLM lub OpenWebUI przerwą połączenie przed wybudzeniem, wydłużamy ich limit czasu albo wysyłamy wcześniej żądanie do `/health`, żeby obudzić aplikację.
- [Limit 60 minut procesora dziennie na F1] → przy kilku testach dziennie nie powinien zostać przekroczony. Gdy zostanie, aplikacja zwraca `403` do końca dnia.
- [Region niedostępny dla subskrypcji Free Trial] → sprawdzamy kolejne regiony europejskie; App Service wylądował w `swedencentral`.
- [Token wycieknie] → zmieniamy wartość w ustawieniach aplikacji i w `.env`, restartujemy aplikację i LiteLLM.
- [Konflikt zapisów przy dużym ruchu] → po 10 nieudanych próbach narzędzie zwraca błąd. Przy jednym użytkowniku to praktycznie nie wystąpi.
- [Obraz LiteLLM bez przypiętej wersji zmieni format konfiguracji MCP] → sprawdzamy listę narzędzi po każdej aktualizacji obrazu (już opisane w README).
- [Publiczne repo, a nazwa aplikacji w `config.yaml`] → adres aplikacji nie jest tajny, bez tokenu nic nie da się z nim zrobić.

## Plan wdrożenia i wycofania

1. Utworzyć zasoby Azure i role.
2. Zmienić kod i przetestować lokalnie w obu trybach (plik i blob).
3. Dodać pipeline, ustawić zmienne w GitHubie, wypchnąć i sprawdzić wdrożenie.
4. Przełączyć LiteLLM na Azure i przetestować z OpenWebUI.

Wycofanie: przywrócić w `litellm/config.yaml` adres `http://mcp-server:8000/mcp` i uruchomić lokalny serwer (`docker compose --profile local up -d`). Zasoby Azure można usunąć jednym poleceniem: `az group delete --name rg-zadanie-mcp`.

## Otwarte pytania

- Nazwy pól tokenu w `mcp_servers` w LiteLLM 1.111.1 (sprawdzone w kodzie z obrazu): `auth_type: bearer_token` i `auth_value: os.environ/MCP_AUTH_TOKEN`; LiteLLM zamienia `os.environ/...` na wartość zmiennej przy wczytywaniu konfiguracji.
- Czy LiteLLM lub OpenWebUI nie przekroczą czasu oczekiwania przy wybudzaniu aplikacji na F1: do sprawdzenia w teście końcowym, ewentualnie wydłużymy limit czasu.
