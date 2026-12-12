import unittest

from datatourisme_import import to_events


class DatatourismeImportTests(unittest.TestCase):
    def sample(self):
        return {
            "uuid": "f03a61e9-7722-4e50-b3a9-000000000001",
            "uri": "https://www.datatourisme.fr/resource/f03a61e9",
            "label": {"@fr": "Fête médiévale de Provins"},
            "isLocatedAt": [{
                "address": {
                    "addressLocality": "Provins",
                    "postalCode": "77160",
                    "hasAddressCity": {
                        "label": "Provins",
                        "isPartOfCountry": {"label": "France"}
                    }
                },
                "geo": {"latitude": 48.56, "longitude": 3.30}
            }],
            "takesPlaceAt": [{
                "startDate": "2027-06-12T00:00:00",
                "endDate": "2027-06-13T00:00:00",
                "startTime": "2027-06-12T10:00:00",
                "endTime": "2027-06-12T18:00:00"
            }],
            "hasBeenCreatedBy": [{"label": "Office de tourisme de Provins"}],
            "lastUpdate": "2026-12-01T12:00:00"
        }

    def test_maps_future_event_and_attribution(self):
        event = to_events(self.sample())[0]
        self.assertEqual(event["name"], "Fête médiévale de Provins")
        self.assertEqual(event["country"], "Frankreich")
        self.assertEqual(event["city"], "Provins")
        self.assertEqual(event["start"], "2027-06-12")
        self.assertEqual(event["end"], "2027-06-13")
        self.assertEqual(event["hours"], "10:00–18:00")
        self.assertEqual(event["source_provider"], "DATAtourisme")
        self.assertEqual(event["source_creator"], "Office de tourisme de Provins")
        self.assertIn("Datenstand: 2026-12-01", event["info"])
        self.assertEqual(event["lat"], 48.56)

    def test_skips_event_without_city_or_dates(self):
        event = self.sample()
        event["isLocatedAt"][0]["address"]["addressLocality"] = ""
        event["isLocatedAt"][0]["address"]["hasAddressCity"] = {}
        self.assertEqual(to_events(event), [])

    def test_multiple_future_occurrences_get_stable_distinct_ids(self):
        event = self.sample()
        event["takesPlaceAt"].append({
            "startDate": "2027-08-01",
            "endDate": "2027-08-01"
        })
        results = to_events(event)
        self.assertEqual(len(results), 2)
        self.assertNotEqual(results[0]["id"], results[1]["id"])


if __name__ == "__main__":
    unittest.main()
