# That's Not My Name — Kurzanleitung

## Was die App macht

Namen und Farben aus einer Tabelle in eine **Kopie** eines d&b R1-Projekts (`.dbpr`) und/oder Create.Control (`.dbcc`) schreiben. Die Originale bleiben unverändert.

## Tabelle

Vorlage: [`templates/TNMN-Input-Liste-Template.xlsx`](../templates/TNMN-Input-Liste-Template.xlsx)

| Spalte | Bedeutung |
|--------|-----------|
| **Input Number** | Matrix-Eingang (Pflicht) |
| **Input Name** | Anzeigename; leer → nur die dreistellige Nummer |
| **Group** | Optional: Gruppenname für Remote-/Positioning-Views |
| **Position x / y** | Optional: Meter-Positionen für Soundobjekte |
| **d&b R1 colours** | Nur Farbmuster (23 R1-Farben); Fills auf Input Name/Number setzen die Objektfarbe |

Formate: `.xlsx`, `.xlsm`, `.csv`, `.numbers`.

## R1 (`.dbpr`)

1. Spreadsheet und R1-Datei wählen, Zielordner + Dateiname setzen.
2. Optionen nach Bedarf:
   - **Name matrix inputs** — Namen in der Matrix
   - **Name existing objects on all positioning views** — bestehende Positioning-Objekte umbenennen
   - **Change object colors** — Fills → nächste R1-Farbe
   - **Build groups, remote & positioning views** — Gruppenbaum + Views aus der Spalte Group
   - **Build Soundscape Output Master EQ** — Function Groups unter *Soundscape Outputs* anhaken; Gruppe `Soudscape Output Master EQ` + Remote-View mit Matrix-Output-EQ
3. **Apply** — Ausgabe ist eine Kopie.

Wenn die Datei keinen DS100/DS100M/DS110 hat, fragt die App, welchen Prozessor die Kopie bekommen soll.

## Create.Control (`.dbcc`)

Ersetzt alle Soundobjekte durch die Tabelle. Optional Farben und Umschalten auf 128×64 Extra-large (XL).

## macOS-Hinweis

Ohne Apple-Zertifikat: beim ersten Start **Systemeinstellungen → Datenschutz & Sicherheit → Trotzdem öffnen**.

## Windows-Hinweis

SmartScreen: **Trotzdem ausführen**. Beim Setup wird WebView2 bei Bedarf mitinstalliert.
