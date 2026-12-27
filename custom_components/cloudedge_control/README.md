# CloudEdge Control

Eigene Home-Assistant-Integration für CloudEdge-/Meari-Kameras, gebaut für **Akkukameras** und **volle Kontrolle**.

## Grundsatz

**Die Integration weckt eine Kamera nie von selbst.** Sie weckt nur, wenn du einen Knopf drückst, einen Dienst aufrufst oder eine Regel einschaltest. Alles andere kommt aus der Cloud und kostet keinen Akku:

| Was | Woher | Weckt die Kamera? |
|---|---|---|
| Bewegung, Person, Tier, Geräusch | Cloud-Ereignisliste (alle 15 s) + Push (MQTT) | nein |
| Alarmbild bei Bewegung | lädt die Kamera beim Alarm selbst hoch | nein |
| Akku, Laden, WLAN, Status | gespeicherte Cloud-Kopie | nein |
| Aktuelles Bild | „Bild holen“ / Dienst / Regel | **ja, kurz** |
| Live-Bild | „Live starten“ / Dienst / Regel | **ja, für die Live-Dauer** |

Jeder Weckvorgang hat ein festes Zeitlimit. Es gibt keine Endlos-Wiederholung.

## Entitäten pro Kamera

**Anzeige**
- Kamera: zeigt immer das letzte Bild (Alarmbild, Weckbild oder Standbild aus Live). Gestreamt wird nur während einer Live-Sitzung.
- Bewegung, Person, Geräusch, Wach, Lädt
- Ereignis **Alarm** (bewegung / person / tier / paket / geraeusch / klingel), gut für Automationen
- Akku, Status (Wach/Schläft/Offline), WLAN-Signal
- Weckvorgänge heute (inkl. davon automatisch), Wachzeit heute, Letzter Weckvorgang (mit Grund), Letztes Bild (mit Quelle), Letztes Ereignis
- **Automatisches Wecken**: zeigt live, ob eine Automatik jetzt wecken dürfte, und wenn nicht, warum
- **Akkuverbrauch** in %/Tag und **Geschätzte Restlaufzeit** in Tagen
- Automatik pausiert (nach Fehlversuchen)

**Knöpfe**
- Bild holen, Live starten, Live beenden, Pause aufheben

**Regeln** (alle als Entitäten, also auch per Automation umschaltbar)

| Einstellung | Standard | Bedeutung |
|---|---|---|
| Automatisches Wecken erlaubt | aus | Hauptschalter für alles Automatische |
| Bei Bewegung Bild holen | aus | Bei Alarm zusätzlich ein Live-Bild (die Kamera ist dann ohnehin wach) |
| Live-Ansicht weckt Kamera | aus | Öffnen der Live-Ansicht startet Live |
| Ruhezeit aktiv / Beginn / Ende | aus, 22–6 Uhr | In diesem Fenster kein automatisches Wecken |
| Max. automatische Weckvorgänge pro Tag | 20 | Tagesbudget |
| Mindestabstand zwischen Weckvorgängen | 10 min | |
| Akku-Grenze für Automatik | 30 % | Darunter nur noch manuell |
| Akku-Untergrenze absolut | 10 % | Darunter gar nicht mehr (außer beim Laden oder mit „Akku ignorieren“) |
| Live-Dauer | 60 s | |
| Wartezeit auf Bild | 30 s | Danach Abbruch, die Kamera schläft wieder |
| Bewegung anzeigen für | 60 s | |
| Pause nach Fehlversuchen | 2 | Danach weckt die Automatik nicht mehr, bis du „Pause aufheben“ drückst. 0 = aus |

Manuelle Knöpfe beachten nur die absolute Akku-Untergrenze.

## Dienste

- `cloudedge_control.take_snapshot`: Bild holen
- `cloudedge_control.start_live`: Live starten (optional `duration`)
- `cloudedge_control.stop_live`: Live beenden

Ohne `force` gelten **alle Regeln wie bei der Automatik**. Mit `force: true` werden Automatik-Schalter, Ruhezeit, Limit, Abstand und Fehlversuch-Pause ignoriert. `ignore_battery: true` ignoriert zusätzlich die Akku-Grenzen.

## Kontoweite Optionen (Integration → Konfigurieren)

Ereignis-Abfrageintervall, Akku-/Status-Intervall, Push (MQTT) an/aus, Bilder im Medienordner speichern (Medien › cloudedge › Kamera) mit Aufbewahrungsdauer, Videopasswörter für E2EE.

**Push-Dienst:** Pro Konto ist nur eine Push-Verbindung erlaubt. Die Integration baut deshalb pro Konto genau eine auf. Für Home Assistant ein eigenes Konto zu nutzen, mit dem die Kameras geteilt sind, bleibt sinnvoll, damit HA und die Handy-App sich nicht stören. Fällt Push aus, kommen die Meldungen über die Ereignisliste, nur bis zu 15 s später.

## Alarmarten

Ob Mensch, Tier oder Paket, entscheidet **die Kamera** mit ihrer eingebauten Erkennung. Sie schickt die Art als Nummer mit dem Alarm in die Cloud, die Integration übersetzt sie nur. Was die Kamera meldet, hängt von den Erkennungs-Einstellungen in der CloudEdge-App ab.

| Nummer | Kamera meldet | Ereignis in HA | Zustand |
|---|---|---|---|
| 1, 2 | PIR / Bewegung | bewegung | Bewegung |
| 8, 11, 12, 20 | Gesicht / Mensch / Person | person | Bewegung + Person |
| 17, 18 | Katze / Tier | tier | Bewegung |
| 19 | Paket | paket | Bewegung |
| 14, 41 | Hundebellen / Miauen | tier | Geräusch |
| 6, 7 | Geräusch / Babyweinen | geraeusch | Geräusch |
| 3 | Besucher (Klingel) | klingel | – |
| 10 | Manipulation | manipulation | Manipulation (5 min) |
| 39 | Feuer | feuer | – |
| 21 | SD-Karte entfernt | sd_karte_entfernt | – |

## Erkennung einstellen – zwei Ebenen

**1. In der Kamera** (Schalter und Regler „Kamera: …“): Bewegungserkennung, PIR-Sensor, Personenerkennung (KI), Gesichtserkennung, Bellen-, Geräusch- und Babyweinen-Erkennung sowie die Empfindlichkeiten für Bewegung, PIR, Person und Geräusch. Die Werte gehen in die Cloud-Kopie der Kamera-Einstellungen. Das **weckt die Kamera nicht**, sie übernimmt sie beim nächsten Aufwachen. Angelegt werden nur Einstellungen, die die jeweilige Kamera kennt. Wirkung: Die Kamera erkennt weniger oder mehr, löst seltener aus und spart dadurch Akku.

**2. In Home Assistant** (Schalter „Meldung: …“ pro Alarmart): Abgeschaltete Arten werden komplett ignoriert, also kein Ereignis, kein Bewegungs-Zustand, kein Bild, kein Wecken. Die Kamera selbst bleibt unverändert. Für Tier- und Paketerkennung gibt es keine eigene Kamera-Einstellung, dafür ist dieser Filter da.

## Beispiel-Automationen

```yaml
# Nur wenn niemand zu Hause ist, bei Bewegung ein frisches Bild holen
- alias: Kamera Innenhof – Automatik nach Anwesenheit
  triggers:
    - trigger: state
      entity_id: zone.home
  actions:
    - action: "switch.turn_{{ 'on' if states('zone.home') | int == 0 else 'off' }}"
      target:
        entity_id: switch.kamera_innenhof_bei_bewegung_bild_holen
```

```yaml
# Person erkannt -> Push mit Alarmbild
- alias: Kamera Innenhof – Person
  triggers:
    - trigger: state
      entity_id: event.kamera_innenhof_alarm
      attribute: event_type
      to: person
  actions:
    - action: notify.mobile_app_dein_handy
      data:
        title: Person im Innenhof
        message: "{{ now().strftime('%H:%M') }} Uhr"
        data:
          image: /api/camera_proxy/camera.kamera_innenhof
```

## Herkunft

Die Protokoll-Schicht (Cloud-Login, P2P/KCP/TURN, Video-Codecs, MPEG-TS-Muxer, Ereignis-Listener) stammt unverändert aus [ajeanney/Ha-CloudEdge-Meari](https://github.com/ajeanney/Ha-CloudEdge-Meari) (MIT-Lizenz, siehe `meari/LICENSE-upstream`, Stand und eigene kleine Änderungen in `meari/UPSTREAM_VERSION`). Neu sind Steuerung, Regeln, Entitäten und Ablauf. Die Hintergrund-Schleifen der Vorlage (Standbild-Abruf, Dauer-Stream) sind nicht enthalten.

## Stand

Version 0.2.0, **noch nicht mit echter Kamera getestet**. Offline getestet: Regeln, Einrichtung, Optionen, Entitäten, Ereignisse, Fehlversuch-Pause, Speichern der Einstellungen, Bild- und Live-Sitzung mit echtem H.264-/H.265-Datenstrom (simulierte Kamera).
