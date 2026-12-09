<p align="center"><img src="docs/assets/icon.svg" width="96" alt=""></p>

# AMC Cloud per Home Assistant

[![Aggiungi a Home Assistant](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=fuzziness&repository=ha-amc-cloud&category=integration)

*[Read in English](README.md)*

Gestisci le centrali d'allarme AMC Elettronica da Home Assistant attraverso il
cloud AMC, lo stesso servizio usato dall'app **AMC Plus**. È il cloud a inviare le
variazioni, quindi Home Assistant le riceve subito, senza interrogare la centrale
a intervalli.

> [!IMPORTANT]
> È un progetto non ufficiale, senza alcun legame con AMC Elettronica né
> approvazione da parte sua. Si basa su un protocollo cloud non documentato che
> può cambiare in qualsiasi momento. Provalo bene prima di affidargli la
> sicurezza della tua casa.

## Centrali supportate

Conta la **versione di protocollo** che la centrale dichiara al cloud, non il
modello: questa integrazione implementa la **versione 1**. Durante la
configurazione la versione viene letta e, se non è supportata, la procedura si
ferma con un messaggio chiaro senza creare nulla.

| Centrale | Firmware | Protocollo | Supporto |
|---|---|---|---|
| X412 | 3.73 | 1 | ✅ Provata |
| X824, X864 (anche versioni P e M) | 3.x | 1 | 🟡 Dovrebbe funzionare, non provata: stessa serie e stesso firmware della X412; la X824 con 3.73 risulta con protocollo 1 |
| X824V, X864V, X64V | 4.x | 2 | ❌ Non ancora: il protocollo 2 richiede il PIN di un utente della centrale ([contribuisci](CONTRIBUTING.md#adding-a-protocol-version)) |
| X864 | 4.10 | probabilmente 2 | ❌ Probabilmente non ancora: stesso firmware dei modelli V |
| K4, K8 | 1.77 | sconosciuto | ❔ Da verificare: te lo dice la configurazione |
| KV, XV, CX (C24PLUS, C64) | | sconosciuto | ❔ Da verificare: te lo dice la configurazione |

Versioni di protocollo e firmware vengono dalle segnalazioni raccolte da
[vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm). Hai provato la tua
centrale? [Segnalacelo](https://github.com/fuzziness/ha-amc-cloud/issues/new?template=central_report.yml),
qualunque sia il risultato.

## Cosa ottieni

| Entità | Cosa mostra o fa |
|---|---|
| Pannello d'allarme della centrale | Inserimento fuori casa, in casa e notte, ognuno associato ai gruppi o alle aree che scegli; disinserimento |
| Pannello per ogni gruppo e area | Inserisce e disinserisce ogni partizione da sola |
| Zona (un dispositivo per zona) | Aperta, allarme, anomalia, esclusa |
| Diagnostica della centrale | Alimentazione di rete, manomissione centrale e linea, linea telefonica, periferiche, connessioni, wireless, batteria e segnale GSM |
| Connessione cloud | Attiva finché la centrale è raggiungibile dal cloud; utile per gli avvisi |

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
centrale, accede con il tuo account e riceve ogni variazione come patch dello
stato della centrale. Ogni 10 minuti ricarica comunque lo stato completo, nel
caso una patch sia andata persa. Se la connessione cade si ricollega con attese
crescenti; se il cloud rifiuta le credenziali ti chiede di accedere di nuovo.

## Problemi e rimozione

Vedi [docs/troubleshooting.md](docs/troubleshooting.md) (in inglese). Per
rimuovere l'integrazione eliminala da **Impostazioni → Dispositivi e servizi**,
poi disinstallala dal Marketplace.

## Contribuire

Segnalazioni di problemi, di compatibilità e pull request sono benvenute: vedi
[CONTRIBUTING.md](CONTRIBUTING.md), dove è spiegato passo per passo anche come
aggiungere il supporto a un'altra versione di protocollo. Il funzionamento del
protocollo è descritto in [docs/protocol.md](docs/protocol.md).

## Ringraziamenti

- [vermut/ha_amc_alarm](https://github.com/vermut/ha_amc_alarm) e chi vi ha
  contribuito: la loro esperienza sul campo con il cloud AMC (limiti agli
  accessi, errori transitori, formato delle patch, segnalazioni di
  compatibilità) ha dato forma al client.

## Licenza

[MIT](LICENSE)
