# mcp-server-deployment Specification

## Purpose

Określa, jak kod serwera MCP z repozytorium na GitHubie trafia na Azure App Service i jak sprawdzić, że wdrożenie się udało.

## Requirements

### Requirement: Automatyczne wdrożenie po pushu
Push do gałęzi `main`, który zmienia pliki w `mcp-server/` lub plik pipeline'u, MUST uruchomić pipeline GitHub Actions, który wdraża serwer na Azure App Service.

#### Scenario: Zmiana w kodzie serwera
- **WHEN** wypchnę do `main` commit zmieniający `mcp-server/server.py`
- **THEN** w zakładce Actions uruchamia się pipeline wdrożenia, a po jego sukcesie aplikacja na Azure działa na nowej wersji kodu

#### Scenario: Zmiana tylko w dokumentacji
- **WHEN** wypchnę do `main` commit zmieniający tylko `README.md`
- **THEN** pipeline wdrożenia się nie uruchamia

### Requirement: Ręczne uruchomienie wdrożenia
Pipeline MUST dać się uruchomić ręcznie z zakładki Actions, bez nowego commita.

#### Scenario: Ponowne wdrożenie
- **WHEN** kliknę **Run workflow** w pipelinie wdrożenia
- **THEN** aktualny kod z `main` zostaje wdrożony na App Service

### Requirement: Weryfikacja po wdrożeniu
Pipeline MUST po wdrożeniu sprawdzić, że `/health` odpowiada `200`, a `/mcp` bez tokenu odpowiada `401`. Jeśli któryś warunek nie jest spełniony, pipeline MUST zakończyć się błędem.

#### Scenario: Aplikacja nie wstaje
- **GIVEN** wdrożony kod nie uruchamia się poprawnie
- **WHEN** pipeline sprawdza `/health`
- **THEN** pipeline kończy się błędem widocznym w zakładce Actions

### Requirement: Logowanie do Azure bez zapisanych haseł
Pipeline MUST logować się do Azure przez OIDC, bez haseł, kluczy ani profili publikacji zapisanych w sekretach GitHuba. Uprawnienia pipeline'u MUST ograniczać się do wdrożenia tej jednej aplikacji.

#### Scenario: Wdrożenie z gałęzi main
- **WHEN** pipeline uruchamia się dla `main`
- **THEN** loguje się do Azure i wdraża aplikację

#### Scenario: Próba wdrożenia z innej gałęzi
- **WHEN** ktoś uruchomi pipeline z gałęzi innej niż `main`
- **THEN** Azure odrzuca logowanie i nic nie zostaje wdrożone
