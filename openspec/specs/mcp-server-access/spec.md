# mcp-server-access Specification

## Purpose

Określa, kto może korzystać z narzędzi serwera MCP wystawionego w internecie i co jest dostępne bez uwierzytelnienia.

## Requirements

### Requirement: Token wymagany do narzędzi MCP
Gdy serwer ma skonfigurowany token dostępu, każde żądanie do `/mcp` MUST zawierać nagłówek `Authorization: Bearer <token>` z tym tokenem. Inne żądania do `/mcp` MUST zostać odrzucone kodem `401`, bez wykonania narzędzia.

#### Scenario: Żądanie bez tokenu
- **WHEN** wyślę żądanie do `https://<aplikacja>/mcp` bez nagłówka `Authorization`
- **THEN** serwer odpowiada `401` i nie zwraca listy narzędzi ani notatek

#### Scenario: Żądanie ze złym tokenem
- **WHEN** wyślę żądanie z nagłówkiem `Authorization: Bearer zly-token`
- **THEN** serwer odpowiada `401`

#### Scenario: Żądanie z poprawnym tokenem
- **WHEN** LiteLLM łączy się z serwerem z poprawnym tokenem
- **THEN** widzi narzędzia `current_time`, `add_note` i `list_notes` i może je wywołać

### Requirement: Serwer na Azure nie działa bez tokenu
Wdrożona na Azure aplikacja MUST mieć skonfigurowany token dostępu. Serwer bez tokenu jest dozwolony tylko lokalnie, w sieci Dockera.

#### Scenario: Wdrożenie na Azure
- **GIVEN** aplikacja została wdrożona na App Service
- **WHEN** sprawdzę żądaniem bez tokenu adres `/mcp`
- **THEN** dostaję `401`

### Requirement: Publiczny adres kontrolny
Serwer MUST odpowiadać na `GET /health` kodem `200` bez tokenu. Odpowiedź nie może zawierać notatek, tokenów ani danych konfiguracji.

#### Scenario: Sprawdzenie stanu
- **WHEN** wyślę `GET https://<aplikacja>/health` bez tokenu
- **THEN** dostaję `200` i krótką odpowiedź potwierdzającą, że serwer działa

### Requirement: Token poza repozytorium
Token dostępu MUST być przechowywany tylko w ustawieniach aplikacji w Azure i w lokalnym pliku `.env`. Nie może trafić do repozytorium ani do logów pipeline'u.

#### Scenario: Przegląd repozytorium
- **WHEN** przeszukam pliki w repozytorium i logi GitHub Actions
- **THEN** nie ma w nich wartości tokenu
