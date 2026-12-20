<!-- ha-marketplace:exclude-start -->
# <img src="custom_components/amc_cloud/brand/icon.png" width="32" alt=""> AMC Cloud per Home Assistant
<!-- ha-marketplace:exclude-end -->

<p>
  <a href="docs/images/alarm-panel-it.png"><img src="docs/images/alarm-panel-it.png" width="360" align="top" alt="Allarme casa disattivato e cloud connesso. Lo storico mostra l’inserimento in modalità notte e il successivo disinserimento."></a>
  <a href="docs/images/zones-it.png"><img src="docs/images/zones-it.png" width="360" align="top" alt="Zone e diagnostica della centrale. Nello storico la porta d’ingresso si apre e si richiude, poi si apre la finestra dello studio."></a>
</p>

<!-- ha-marketplace:exclude-start -->
[![Aggiungi a Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration) · *[Read in English](README.en.md)*
<!-- ha-marketplace:exclude-end -->

Gestisci le centrali d'allarme AMC Elettronica da Home Assistant attraverso il
cloud AMC, lo stesso servizio usato dall'app **AMC Plus**. È il cloud a inviare le
variazioni, quindi Home Assistant le riceve subito, senza interrogare la centrale
a intervalli.

Nella dashboard di esempio, l’allarme è stato inserito in modalità notte e
disinserito al mattino. Poco dopo, la porta d’ingresso si è aperta e richiusa,
poi si è aperta la finestra dello studio. [Come aggiungere lo storico alla dashboard](#storico-degli-eventi).

> **Importante:** è un progetto non ufficiale, senza alcun legame con AMC
> Elettronica né approvazione da parte sua; marchi e loghi appartengono ai
> rispettivi titolari. Si basa su un protocollo cloud non documentato che può
> cambiare in qualsiasi momento. Provalo bene prima di affidargli la sicurezza
> della tua casa.

## Centrali compatibili

L'integrazione parla con il cloud AMC come l'app AMC Plus, quindi può gestire
solo le centrali che AMC collega al cloud, tramite modulo IP o GPRS. Tra queste
conta la **versione di protocollo** che la centrale dichiara al cloud: questa
integrazione implementa la **versione 1**. AMC non pubblica quali modelli e
firmware usino ciascuna versione; durante la configurazione la versione viene
letta e, se non è supportata, la procedura si ferma con un messaggio chiaro
senza creare nulla.

| Serie | Modelli | Firmware | Documentazione AMC | Supporto |
|---|---|---|---|---|
| X | X412 | 3.73 | telegestione via cloud con modulo IP o GPRS e app [1] [2] | ✅ Provata (protocollo 1) |
| X | X412, X824, X864 | 3.72, 3.73 | stessa serie e stessi firmware della X412 provata [1] [3] | 🟡 Plausibilmente funzionante, non provata |
| K | K4, K8, K8 plus | 1.77 | stesso manuale e stesso account cloud della serie X [2] [6]; non compare nei cataloghi di AMC Plus [4] | 🟡 Plausibilmente funzionante, non provata |
| K V | serie K V | 2.0, 2.1, 2.30, 2.40 | generazione V della serie K: IP-1 W dalla 2.1, modulo IP-1V solo sulla 2.40 [6] | ❔ Da verificare: potrebbe usare un'altra versione di protocollo |
| X64, XR800 | X64-2E8, X64-3E8, XR800 | | compatibili con l'app AMC Plus [4] | ❔ Da verificare |
| X V | X412V, X824V, X864V | 4.0, 4.10, 4.30, 4.40 | generazione successiva: app AMC Plus+ con videoverifica, moduli IP-1 e IP-1 W dalla versione 6.03 [1] [3] [5] [6] | ❔ Da verificare: potrebbe usare un'altra versione di protocollo |
| XR800 V | XR800 V | | app AMC Plus+ [5] | ❔ Da verificare |
| C GSM/plus | C24 GSM/plus, C64 GSM/plus | | i cataloghi non prevedono la gestione via app [4] | ❌ Probabilmente non collegabile al cloud AMC |

Fonti, documenti di AMC Elettronica:

1. *Compatibilità accessori centrali Serie X* (23/01/2020 e 03/11/2020): Serie X
   con firmware v3.72 e v3.73, Serie X V con v4.0 e v4.1.
2. Manuale di installazione Serie X – Serie K (v1.72, sezione Download della
   [scheda AMC X 824 V](https://www.amcelettronica.com/it/prodotti/dettaglio/centrale-allarme_x-824-v)):
   moduli IP1 e XGPRS per il cloud AMC, menu *Account Cloud* (User Name,
   Password, Codice UID), gestione via app. È disponibile anche il
   [manuale utente delle serie K e X](https://www.amcelettronica.com/it/prodotti/download/centrale-allarme_x-412-v/SerieKX-Utente-v1.1-IT.pdf).
3. *Listino prezzi settembre 2019* e scheda *Serie X – Serie X V* (2020):
   centrali «telegestibili via Cloud tramite IP e GPRS/3G + APP», le V «con
   videoverifica».
4. Cataloghi 2019 e 2020, pagina dell'app AMC PLUS: «Funziona con le centrali
   d'allarme AMC Serie X, X64, XR800». Vedi anche le schede AMC per
   [X64](https://www.amcelettronica.com/en/products/detail/x64-x64-v_hybrid-control-panel),
   [XR800](https://www.amcelettronica.com/it/prodotti/dettaglio/xr800-xr800-v)
   e il [software per C24 e C64 GSM/plus](https://www.amcelettronica.com/it/prodotti/dettaglio/soft-v140build254).
5. Catalogo antintrusione 2021: Serie X V e XR800 V con app AMCPlus+ e
   modulo IP-1 W. Vedi anche la [scheda tecnica della serie X V](https://www.amcelettronica.com/it/prodotti/download/centrale-allarme_x-412-v/2501-SerieX-IT.pdf).
6. Matrici di compatibilità dell'area tecnica AMC (in inglese): *Serie X_VITA*
   (aggiornata al 1/4/2025), con la Serie X V ai firmware 4.0, 4.10, 4.30 e
   4.40; *K Series* (aggiornata al 1/12/2024), con la Serie K al firmware 1.77 e
   la Serie K V a 2.0, 2.1, 2.30 e 2.40. La Serie X con firmware 3.x non
   compare più: la 3.73 è l'ultima versione documentata.

Hai provato la tua centrale?
[Segnalacelo](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
qualunque sia il risultato: è il modo per spostare un modello da 🟡 o ❔ a ✅.

## Cosa ottieni

| Entità | Cosa mostra o fa |
|---|---|
| Pannello d'allarme della centrale | Le modalità di inserimento di Home Assistant (fuori casa, in casa, notte), ognuna collegata ai gruppi e alle aree della tua centrale che scegli tu; disinserimento |
| Pannello per ogni gruppo e area | Inserisce e disinserisce ogni partizione da sola |
| Zona (un dispositivo per zona) | Aperta o in movimento, allarme, esclusa |
| Diagnostica della centrale | Alimentazione di rete, manomissione centrale e linea, linea telefonica, periferiche, connessioni, wireless, batteria e segnale GSM |
| Connessione cloud | Attiva finché la centrale è raggiungibile dal cloud; utile per gli avvisi |

Il sensore principale di ogni zona è di tipo *apertura*: per i rilevatori di
movimento puoi cambiarlo in *movimento* dalle impostazioni dell'entità
(«Mostra come»).

## Installazione

Serve Home Assistant 2026.11 o successivo.

1. In Home Assistant apri **Impostazioni → Marketplace** e cerca **AMC Cloud**.
2. Installa **AMC Cloud** e riavvia Home Assistant.
3. Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e
   cerca **AMC Cloud**.

## Configurazione

Ti servono due gruppi di dati, gli stessi usati dall'app AMC Plus:

1. **Account cloud AMC**: email e password con cui accedi all'app.
2. **Account Cloud della centrale**: **Codice UID**, **User Name** e
   **Password**. Li trovi in tastiera nel menu *Utente → Parametri di rete →
   Account Cloud* (sono gli stessi inseriti nell'app aggiungendo la centrale).

Sulla centrale devono essere attivi il modulo IP o GPRS e il parametro
*Abilita servizio Cloud*. Secondo il manuale, con *Telegestione* impostata a 2
(programmazione remota) l'app risulta inattiva: con ogni probabilità vale anche
per questa integrazione, che usa lo stesso canale.

### Aggiornare le zone dopo una modifica in centrale

Lo stato dei sensori già presenti si aggiorna automaticamente. Se aggiungi
una zona in centrale, vai in **Impostazioni → Dispositivi e servizi → AMC Cloud**,
apri il menu **⋮** accanto alla tua centrale e scegli **Ricarica**.
L’integrazione usa le credenziali salvate, rilegge l’elenco delle zone e crea
le entità nuove. Le entità che hai disabilitato in Home Assistant restano
disabilitate.

### Opzioni

| Opzione | Effetto |
|---|---|
| Codice | Se impostato, Home Assistant lo chiede prima di disinserire. Lascia vuoto per non usare codici. |
| Chiedi il codice anche per inserire | Se disattivato, il codice serve solo per disinserire. |
| Gruppi e aree per «Fuori casa», «In casa», «Notte» | Quali gruppi e aree della tua centrale inserisce ciascuna modalità del pannello della centrale: vedi sotto. |
| Tolleranza alle disconnessioni | Per quanti secondi mostrare l'ultimo stato noto durante la riconnessione. Il valore predefinito è 12, regolabile da 0 a 300. Con 0 le entità diventano subito non disponibili. |

#### Le modalità del pannello della centrale

Gruppi e aree sono quelli programmati nella tua centrale, con i nomi e le zone
che ha deciso chi l'ha installata: ogni impianto ha i suoi. Home Assistant,
invece, prevede per un pannello d'allarme tre modalità di inserimento standard:
*fuori casa*, *in casa* e *notte*. Nelle opzioni scegli quali dei tuoi gruppi e
aree inserisce ciascuna modalità; per esempio, «Fuori casa» può inserire il
gruppo che copre tutto l'impianto e «Notte» quello che lascia libere le zone
dove ci si muove di notte. Una modalità senza gruppi né aree non compare.
Finché non scegli nulla, «Fuori casa» inserisce il primo gruppo programmato
nella centrale e le altre due modalità non compaiono.

Lo stato del pannello segue la stessa scelta: risulta inserito in una modalità
quando sono inseriti tutti i gruppi e le aree che le hai associato, e *inserito
con esclusioni* quando è inserita un'altra combinazione. Disinserirlo
disinserisce tutti i gruppi e le aree inseriti. Ogni gruppo e ogni area hanno
comunque anche un pannello proprio, per inserirli uno alla volta.

### Storico degli eventi

Dopo la configurazione, lo storico mostra i cambi di stato del pannello e delle
zone registrati da **Recorder** in Home Assistant. Per riprodurre le viste
delle immagini, modifica la dashboard e aggiungi due schede **Attività**.

- In **Attività allarme** seleziona il pannello della centrale. Per vedere
  l’inserimento in modalità *notte* come nell’esempio, associa prima la modalità
  ai gruppi o alle aree nelle opzioni di AMC Cloud.
- In **Attività zone** seleziona i sensori di apertura o movimento delle zone
  che vuoi seguire. Nell’esempio sono la porta d’ingresso, la finestra dello
  studio e il corridoio.

Imposta entrambe le schede sulle ultime **24 ore**. Le voci più recenti
appaiono in alto. [Guida alla scheda Attività](https://www.home-assistant.io/dashboards/logbook/).

## Sicurezza

Con questa integrazione può inserire e disinserire l'allarme chiunque, o
qualunque cosa, comandi il tuo Home Assistant: utenti, automazioni, token di
accesso, assistenti vocali.

- Imposta un **codice** nelle opzioni: Home Assistant lo chiede a ogni
  disinserimento.
- Non esporre i pannelli d'allarme ad Assist e agli agenti conversazionali se
  non ti serve davvero.
- Valuta una notifica a ogni disinserimento.
- Il codice e le credenziali restano nella configurazione di Home Assistant e
  nei suoi backup: proteggi entrambi.

## Come funziona

L'integrazione tiene aperta verso il cloud AMC una connessione WebSocket per
centrale, accede con il tuo account e riceve ogni variazione appena avviene.
Ogni 10 minuti ricarica comunque lo stato completo, per sicurezza. Se la
connessione cade prova subito a ricollegarsi, poi attende sempre più a lungo
tra i tentativi. Se il cloud rifiuta le credenziali ti chiede di accedere di nuovo.

Il sensore **Connessione cloud** segnala subito la caduta. Per impostazione
predefinita i pannelli e gli altri sensori mostrano l'ultimo stato noto per
un massimo di 12 secondi dalla prima interruzione, poi diventano non disponibili.
Se il cloud segnala che la centrale è fuori linea o lo stato ricevuto non è
valido, diventano non disponibili subito. I dati tornano aggiornati e i comandi
sono di nuovo possibili solo dopo aver ricevuto lo stato completo. I comandi
richiesti durante la disconnessione non vengono messi in coda.

I dettagli del protocollo sono in [docs/protocol.md](docs/protocol.md) (in inglese).

## Problemi e rimozione

Vedi [docs/troubleshooting.md](docs/troubleshooting.md) (in inglese). Per
rimuovere l'integrazione eliminala da **Impostazioni → Dispositivi e servizi**,
poi disinstallala dal Marketplace.

## Contribuire

Segnalazioni di problemi, di compatibilità e pull request sono benvenute: vedi
[CONTRIBUTING.md](CONTRIBUTING.md) (in inglese), dove è spiegato passo per passo
anche come aggiungere il supporto a un'altra versione di protocollo.

## Ringraziamenti

[vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm), un'altra
integrazione per lo stesso cloud: i problemi raccontati dai suoi utenti (limiti
agli accessi, errori transitori) hanno guidato la robustezza del client.

## Licenza

[MIT](LICENSE)

Questo progetto è indipendente e **non è affiliato, collegato, sponsorizzato né
approvato in alcun modo da AMC Elettronica**. AMC, AMC Plus e i relativi loghi
sono marchi dei rispettivi titolari e sono usati solo per indicare con quali
prodotti funziona l'integrazione.
