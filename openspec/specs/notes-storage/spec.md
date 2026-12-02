# notes-storage Specification

## Purpose

Określa, gdzie serwer MCP trwale przechowuje notatki z narzędzi `add_note` i `list_notes` oraz jak chroni je przed utratą, gdy kilka zapisów dzieje się jednocześnie.

## Requirements

### Requirement: Notatki w Azure Blob Storage
Gdy serwer ma skonfigurowane konto Azure Storage, MUST trzymać wszystkie notatki w jednym blobie `notes.json` w kontenerze `notes`, jako listę JSON obiektów `{"id": <liczba>, "text": <tekst>}`.

#### Scenario: Zapis notatki trafia do bloba
- **GIVEN** serwer działa z kontem Azure Storage
- **WHEN** wywołam `add_note` z tekstem `jutro oddać zadanie`
- **THEN** blob `notes/notes.json` zawiera notatkę z tym tekstem i kolejnym numerem

#### Scenario: Notatki przetrwają restart
- **GIVEN** w blobie są zapisane notatki
- **WHEN** aplikacja zostanie zrestartowana lub wdrożona ponownie, a potem wywołam `list_notes`
- **THEN** dostaję te same notatki co przed restartem

#### Scenario: Pierwsza notatka tworzy blob
- **GIVEN** blob `notes.json` jeszcze nie istnieje
- **WHEN** wywołam `list_notes`
- **THEN** dostaję `Brak notatek.`, a pierwsze `add_note` tworzy blob z notatką nr 1

### Requirement: Notatki w pliku lokalnym
Gdy serwer nie ma skonfigurowanego konta Azure Storage, MUST zapisywać notatki w pliku JSON wskazanym przez `NOTES_FILE`, tak jak przed tą zmianą.

#### Scenario: Uruchomienie lokalne bez Azure
- **GIVEN** serwer działa w Dockerze bez ustawień Azure Storage
- **WHEN** wywołam `add_note`
- **THEN** notatka trafia do pliku `/data/notes.json`

### Requirement: Brak utraty notatek przy równoczesnych zapisach
Gdy dwa zapisy notatek nastąpią jednocześnie, serwer MUST zachować obie notatki z różnymi numerami albo zwrócić błąd dla zapisu, którego nie udało się wykonać. Nie może po cichu nadpisać cudzej notatki.

#### Scenario: Dwa równoczesne add_note
- **GIVEN** w blobie jest N notatek
- **WHEN** dwa wywołania `add_note` nastąpią w tym samym momencie
- **THEN** po ich zakończeniu blob zawiera N+2 notatki o różnych numerach albo jedno wywołanie zwraca czytelny błąd, a blob zawiera N+1 notatek

### Requirement: Czytelny błąd przy braku dostępu do magazynu
Gdy magazyn notatek jest niedostępny, narzędzia `add_note` i `list_notes` MUST zwrócić czytelny błąd i nie mogą zgłaszać, że zapis się udał.

#### Scenario: Brak uprawnień do Storage
- **GIVEN** aplikacja nie ma uprawnień do kontenera `notes`
- **WHEN** wywołam `add_note`
- **THEN** narzędzie zwraca błąd, a model nie dostaje komunikatu `Zapisano notatkę`
