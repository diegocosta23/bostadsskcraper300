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
6. Under **Hyresvärdar** lägger du till organisationer manuellt. Ange kontaktkällan där du verifierade företagsuppgifterna; webbplatsen hämtas inte automatiskt.
7. Från en annons kan du välja **Förbered ansökan** för att skapa ett utkast med sparade annonsuppgifter. Under **Ansökningar** granskar och redigerar du det. Godkännande gäller endast den exakta mottagaren och texten som visas. Godkännandeknappen skickar inget. Om du skickar det själv kan du därefter markera det som skickat och schemalägga en uppföljning.
8. **Händelselogg** visar faktiska körningsresultat och notiser. En källpost utan installerad källspecifik adapter ger ingen annonsträff.
9. I **Inställningar → Notiser** väljer du vilka händelsetyper som ska läggas i den lokala notisinkorgen. Inskickade ansökningar kan få ett uppföljningsdatum i **Ansökningar**. När datumet passerat visas en deduplicerad notis efter nästa bevakningskörning; appen skickar inga meddelanden.

## Granska möjligheter

Under **Nya möjligheter** hålls verifierade, ogranskade och uteslutna annonser i separata flikar. Klassificeringen bygger på sparade kriteriebevis. Saknad information är ogranskad, aldrig automatiskt godkänd. Off-market-tips visas på en egen flik och räknas inte som offentliga annonser. Dubbelklicka på en annons för detaljer, sparade källhänvisningar, kriteriebedömningar och en förklaring av varje poängfaktor.

Markera en annons under **Alla annonser** och välj **Granska markerad annons**. Fyll i fakta från annonsen och välj Okänt, Godkänt eller Underkänt för varje kriterium. Godkänt och Underkänt kräver en kort evidensnotering eller käll-URL. Kontrollera särskilt total månadskostnad inklusive obligatoriska avgifter. Saknad eller overifierad kostnad kan aldrig godkännas mot budget. Anställnings-, inkomst- och kreditkrav sparas för din bedömning men avgör inte matchklassificeringen.

En annons kan bara bli verifierad om dess tilldelningsmetod är en direkt ansökan, intresseanmälan utan köpoäng, först till kvarn, lotteri eller individuell hyresvärdsurval. Köpoäng eller kötidskrav är uteslutna och kan inte godkännas.

## Källor och integritet

Automatiserad hämtning är avstängd om inte källans åtkomstmetod, aktuella villkor, robots-resultat och uttryckliga godkännande har registrerats. Inga verkliga källor är förkonfigurerade. Blocket/Qasa är inte aktiverade som automatiska källor.

Kontaktuppgifter, inklistrad källtext och anteckningar ligger lokalt i appdatabasen. Endast applicant-profile ciphertext som skickas till krypterings-API:t skyddas med Windows DPAPI. Ta bort data som inte längre behövs och hantera äldre säkerhetskopior enligt din egen lagringspolicy.

## Säkerhetskopiering och felsökning

Databasen säkerhetskopieras före schemauppgraderingar. Säkerhetskopior ligger i `%APPDATA%\HousingHunter\backups`. Avsluta appen innan du flyttar datamappen mellan datorer. DPAPI-skyddad profilinformation kan bara dekrypteras av samma Windows-användare på samma dator.

Om en databasuppgradering misslyckas, behåll felmeddelandet och återställ den senaste verifierade säkerhetskopian innan du försöker igen. Lägg inte manuellt in lösenord, BankID-uppgifter eller annan autentiseringshemlighet i appen.
