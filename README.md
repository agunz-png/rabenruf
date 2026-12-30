# rabenruf
### Open Data Germany (DZT)

Der tägliche Herold-Suchlauf nutzt Open Data Germany als ergänzende Quelle.
Die REST v2 API wird ausschliesslich lesend über den bereits hinterlegten
GitHub Actions Secret-Namen `DZT_TEST_API_KEY` angesprochen; er muss nicht in
die App oder den Browser gelangen. Suchbegriffe, Seiten/Anfragen und
Einzeltermin-Details sind begrenzt. Ausfälle oder Teilprüfungen bewahren
bestehende Funde und werden gemeldet.

Nur relevante, kommende Veranstaltungen mit eindeutiger Ortsangabe und
konkreter CC BY 4.0-, CC BY-SA 4.0- oder CC0-Quellenlizenz werden vorgeschlagen.
Keine Fotos, fremden Beschreibungen oder Kontaktdaten werden übernommen.
Quellenangabe, Anbieter und Lizenz bleiben im Herold und bei Freigabe erhalten.
DZT-Koordinaten sind zunächst Näherungen, bis eine genaue Ortsabfrage gelingt.
Mehrere Wochenende eines Festivals bleiben getrennte Termine; bereits
bestätigte Editionen werden vor der Anzeige abgeglichen. Datumsabweichungen,
unbestätigte Tageszeiten und uneindeutige Treffer werden nicht automatisch
in den Kalender übernommen.

API-Dokumentation: https://changelog-dzt-kg.readme.io/docs/how-to-access-the-data
