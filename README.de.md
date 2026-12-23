[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | **Deutsch** | [日本語](README.ja.md) | [License](LICENSE)

# Optischer Tisch

Ein kostenloses Blender-Add-on: Bauen Sie Ihren optischen Aufbau auf einem virtuellen Tisch auf und sehen Sie, wohin das Licht geht, bevor Sie den echten anfassen. Laser, Linsen, Spiegel, Gitter, Interferenz und Beugung, in echten Maßen, live in 3D und in 12 Sprachen.

![Optischer Tisch](docs/images/cover.jpg)

> **Testversion.** Vor der ersten vollständigen Version suchen wir Menschen, die mit Optik arbeiten und das Add-on ausprobieren. Bitte machen Sie den [10-Minuten-Test](docs/TRIAL.md) (auf Englisch) und [melden Sie das Ergebnis](https://github.com/n2elixai/optical-table/issues/new/choose), auch wenn alles funktioniert. Am meisten helfen Rückmeldungen von Windows und Linux und Vergleiche mit einem echten Aufbau.

| | |
|---|---|
| ![Interferenz](docs/images/interferometer.png) Interferenz | ![Beugung](docs/images/diffraction.png) Beugung |
| ![Kamera und Leistungsmessgerät](docs/images/spectrometer.png) Kamera und Leistungsmessgerät | ![Druckbarer Aufbauplan](docs/images/layout-plan.png) Druckbarer Aufbauplan |

**Getestet mit:** Blender 4.2 LTS und 5.3 unter macOS. Unter Windows und Linux liefen bisher nur automatische Tests; dort hat noch niemand das Fenster angesehen. Die Ergebnisse wurden mit Lehrbuchformeln und [24 Systemen aus der Literatur](literature/COMPARISON.md) verglichen (auf Englisch). Ein Vergleich mit einem gemessenen Aufbau fehlt noch.

## Installation

1. Laden Sie `optical_table-0.12.0.zip` von der [Release-Seite](https://github.com/n2elixai/optical-table/releases) herunter. Nicht entpacken.
2. In Blender: Edit > Preferences > Get Extensions > Pfeil oben rechts > **Install from Disk** und die Datei auswählen.
3. Drücken Sie **N** in der 3D-Ansicht und öffnen Sie den Reiter **Optics**. Die Sprache wählen Sie oben in der Liste mit dem Globus.

## Erste Schritte

1. Klicken Sie auf **Neuer optischer Tisch** und wählen Sie einen leeren Tisch oder ein Beispiel wie **Spiegel + Linse**.
2. Fügen Sie ein Bauteil hinzu: Es kommt auf das Loch, das dem 3D-Cursor am nächsten liegt.
3. Verschieben Sie es mit **G** und drehen Sie es mit **R Z**; die Strahlen folgen live. **An Löchern ausrichten** richtet es am 25-mm-Raster aus.
4. Geben Sie die Maße aus dem Datenblatt ein. Verwenden Sie nicht die Skalierung (S).
5. Unter **Ergebnisse** stehen Position, Fleckgröße, Leistung und Weg auf dem Schirm.

Vollständige Anleitung: [English](README.md) · [Türkçe](README.tr.md)

## Nicht enthalten

- Beugung an den Rändern von Linsen und Spiegeln; nur die Blende beugt.
- Sehr große Beugungswinkel: Die Rechnung ist paraxial.
- Interferenzstreifen durch Abbildungsfehler von Linsen.
- Absorption im Glas.

Diese Übersetzung wurde noch nicht von Muttersprachlern geprüft. [Korrektur vorschlagen](https://github.com/n2elixai/optical-table/issues/new/choose).

## Lizenz

GPL-3.0-or-later, siehe [LICENSE](LICENSE). Die mitgelieferten Glasdaten stehen unter CC0 (refractiveindex.info). Das Add-on steht in keiner Verbindung zu Blender oder einem Bauteilhersteller.
