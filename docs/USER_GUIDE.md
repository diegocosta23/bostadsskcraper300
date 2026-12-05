# Housing Hunter — användarguide

## Installation och start

På en Windows 10/11-dator installerar du `Housing-Hunter-Setup-0.1.0-x64.exe` och startar Housing Hunter via Start-menyn. Appen skapar sin SQLite-databas och inställningar under `%APPDATA%\HousingHunter`, separat från programmappen. Avinstallationen lämnar avsiktligt kvar dina data.

Utvecklingsstart från projektet: installera Python 3.12 och `uv`, kör `uv sync` och därefter `uv run housing-hunter`. `uv run housing-hunter --data-dir <mapp>` väljer en isolerad datamapp.

## Första användningen

1. Öppna **Inställningar** och ställ in sökområden, kostnadsgräns, rum, avtalsform och bevakningsintervall.
2. Under **Upptäcktsmotor** klistrar du själv in en käll-URL eller annonstext. Appen öppnar inte URL:en.
3. Välj en kandidat och välj **Tolka inklistrad text som ogranskad annons**. Granska sedan annonsens uppgifter och evidens i **Alla annonser**.
4. Okända fakta fortsätter att vara okända. Bas-hyra bevisar inte total månadskostnad; inkomst-, anställnings- och kreditvillkor diskvalificerar inte automatiskt.
5. Under **Nätverk** hanterar du kontakter, hänvisningar, uppföljningar och separata off-market-tips. Meddelandemallar är utkast.
6. Under **Ansökningar** skapar du och redigerar ett svenskt utkast. Godkännande gäller endast den exakta mottagaren och texten som visas. Godkännandeknappen skickar inget.
7. **Händelselogg** visar faktiska körningsresultat och notiser. En källpost utan installerad källspecifik adapter ger ingen annonsträff.

## Källor och integritet

Automatiserad hämtning är avstängd om inte källans åtkomstmetod, aktuella villkor, robots-resultat och uttryckliga godkännande har registrerats. Inga verkliga källor är förkonfigurerade. Blocket/Qasa är inte aktiverade som automatiska källor.

Kontaktuppgifter, inklistrad källtext och anteckningar ligger lokalt i appdatabasen. Endast applicant-profile ciphertext som skickas till krypterings-API:t skyddas med Windows DPAPI. Ta bort data som inte längre behövs och hantera äldre säkerhetskopior enligt din egen lagringspolicy.

## Säkerhetskopiering och felsökning

Databasen säkerhetskopieras före schemauppgraderingar. Säkerhetskopior ligger i `%APPDATA%\HousingHunter\backups`. Avsluta appen innan du flyttar datamappen mellan datorer. DPAPI-skyddad profilinformation kan bara dekrypteras av samma Windows-användare på samma dator.

Om en databasuppgradering misslyckas, behåll felmeddelandet och återställ den senaste verifierade säkerhetskopian innan du försöker igen. Lägg inte manuellt in lösenord, BankID-uppgifter eller annan autentiseringshemlighet i appen.
