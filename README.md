<p align="center"><img src="custom_components/amc_cloud/brand/icon.png" width="96" alt=""></p>

# AMC Cloud per Home Assistant

[![Aggiungi a Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration)

*[Read in English](README.en.md)*

Gestisci le centrali d'allarme AMC Elettronica da Home Assistant attraverso il
cloud AMC, lo stesso servizio usato dall'app **AMC Plus**. È il cloud a inviare le
variazioni, quindi Home Assistant le riceve subito, senza interrogare la centrale
a intervalli.

> [!IMPORTANT]
> È un progetto non ufficiale, senza alcun legame con AMC Elettronica né
> approvazione da parte sua; marchi e loghi appartengono ai rispettivi titolari.
> Si basa su un protocollo cloud non documentato che può cambiare in qualsiasi
> momento. Provalo bene prima di affidargli la sicurezza della tua casa.

## Centrali compatibili

L'integrazione parla con il cloud AMC come l'app AMC Plus, quindi può gestire
solo le centrali che AMC collega all'app, tramite modulo IP o GPRS. Tra queste
conta la **versione di protocollo** che la centrale dichiara al cloud: questa
integrazione implementa la **versione 1**. AMC non pubblica quali modelli e
firmware usino ciascuna versione; durante la configurazione la versione viene
letta e, se non è supportata, la procedura si ferma con un messaggio chiaro
senza creare nulla.

| Serie | Modelli | Documentazione AMC | Supporto |
|---|---|---|---|
| X | X412 | gestione remota via app con modulo IP o GPRS [1] | ✅ Provata (firmware 3.73, protocollo 1) |
| X | X824, X864 | stesso manuale e stessa piattaforma della X412 [1] | 🟡 Plausibilmente funzionante, non provata |
| K | K4, K8, K8 plus | stesso manuale della serie X, gestione remota via app [1] | 🟡 Plausibilmente funzionante, non provata |
| X64, XR800 | X64, XR800 | compatibili con l'app AMC Plus [2] | ❔ Da verificare |
| X V, XR800 V | X824V, X864V, XR800 V | app AMC Plus+ con videoverifica, generazione successiva [3] | ❔ Da verificare: potrebbe usare un'altra versione di protocollo |
| C GSM/plus | C24 GSM/plus, C64 GSM/plus | il catalogo non prevede la gestione via app [2] | ❌ Probabilmente non collegabile al cloud AMC |

Fonti, documenti di AMC Elettronica:

1. [Manuale di installazione Serie X – Serie K](https://ctstecnologie.it/wp-content/uploads/2019/10/Manuale-di-installazione-X412.pdf)
   (K-X series IT v1.72), tabella delle caratteristiche: «gestione remota IP-GPRS:
   Software o Apps (Apple – Android)».
2. [Catalogo 2019](https://ctstecnologie.it/wp-content/uploads/2019/10/Catalogo-AMC.pdf),
   pagina dell'app AMC PLUS: «Funziona con le centrali d'allarme AMC Serie X, X64,
   XR800».
3. [Catalogo antintrusione 2021](https://ctstecnologie.it/wp-content/uploads/2021/11/CTStecnologie_AMC-Catalogo_Antintrusione.pdf):
   Serie X V e XR800 V con app AMCPlus+ e modulo IP-1 W.

Hai provato la tua centrale?
[Segnalacelo](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
qualunque sia il risultato: è il modo per spostare un modello da 🟡 o ❔ a ✅.

## Cosa ottieni

| Entità | Cosa mostra o fa |
|---|---|
| Pannello d'allarme della centrale | Inserimento fuori casa, in casa e notte, ognuno associato ai gruppi o alle aree che scegli; disinserimento |
| Pannello per ogni gruppo e area | Inserisce e disinserisce ogni partizione da sola |
| Zona (un dispositivo per zona) | Aperta o in movimento, allarme, esclusa |
| Diagnostica della centrale | Alimentazione di rete, manomissione centrale e linea, linea telefonica, periferiche, connessioni, wireless, batteria e segnale GSM |
| Connessione cloud | Attiva finché la centrale è raggiungibile dal cloud; utile per gli avvisi |

Il sensore principale di ogni zona è di tipo *apertura*: per i rilevatori di
movimento puoi cambiarlo in *movimento* dalle impostazioni dell'entità
(«Mostra come»).

## Installazione

Serve Home Assistant 2026.11 o successivo.

1. Premi il pulsante qui sopra, oppure in Home Assistant apri
   **Impostazioni → Marketplace**, scegli **Repository personalizzati** e
   aggiungi `https://github.com/fuzziness/ha-amc-cloud` come integrazione.
2. Installa **AMC Cloud** e riavvia Home Assistant.
3. Vai in **Impostazioni → Dispositivi e servizi → Aggiungi integrazione** e
   cerca **AMC Cloud**.

## Configurazione

Ti servono i dati che hai inserito nell'app AMC Plus:

1. **Account cloud AMC**: email e password.
2. **Centrale**: l'ID di 32 caratteri della centrale, e utente e password di un
   utente della centrale abilitato all'uso dell'app.

### Opzioni

| Opzione | Effetto |
|---|---|
| Codice | Se impostato, Home Assistant lo chiede prima di disinserire. Lascia vuoto per non usare codici. |
| Chiedi il codice anche per inserire | Se disattivato, il codice serve solo per disinserire. |
| Fuori casa / In casa / Notte inserisce | Quali gruppi o aree inserisce ciascuna modalità del pannello della centrale. Di default "fuori casa" inserisce il primo gruppo; le modalità vuote sono nascoste. |

Il pannello della centrale risulta *inserito fuori casa*, *in casa* o *notte*
quando sono inseriti tutti i gruppi o le aree di quella modalità, e *inserito
con esclusioni* quando ne sono inseriti alcuni in un'altra combinazione.
Disinserirlo disinserisce tutti i gruppi e le aree inseriti.

## Come funziona

L'integrazione tiene aperta verso il cloud AMC una connessione WebSocket per
centrale, accede con il tuo account e riceve ogni variazione appena avviene.
Ogni 10 minuti ricarica comunque lo stato completo, per sicurezza. Se la
connessione cade si ricollega con attese crescenti; se il cloud rifiuta le
credenziali ti chiede di accedere di nuovo. I dettagli del protocollo sono in
[docs/protocol.md](docs/protocol.md) (in inglese).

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
