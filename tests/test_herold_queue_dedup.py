import unittest
from unittest.mock import patch

import datatourisme_import
from herold_weitere_quellen import deduplicate_events, same_event


class HeroldQueueDedupTests(unittest.TestCase):
    def test_both_bueckeburg_weekends_but_not_the_alias(self):
        first = dict(id="b1", name="MPS Bückeburg 1", city="Bückeburg",
                     start="2027-07-24", end="2027-07-25",
                     website="https://www.spectaculum.de/termine/bueckeburg_1/")
        second = dict(first, id="b2", name="MPS Bückeburg 2",
                      start="2027-07-31", end="2027-08-01",
                      website="https://www.spectaculum.de/termine/bueckeburg_2/")
        alias = dict(first, id="b1-alias", start="2027-07-25",
                     source="https://fyndling.de/maerkte.html")
        kept, removed = deduplicate_events([alias, second, first])
        self.assertEqual({e["id"] for e in kept}, {"b1", "b2"})
        self.assertEqual(removed, 1)

    def test_manual_bayeux_id_and_organiser_link_survive(self):
        original = dict(id="manual-fr-bayeux-2027", source_provider="manual",
                        source="https://lesmedievales.bayeux.fr/programme2/",
                        name="Médiévales de Bayeux", city="Bayeux",
                        start="2027-07-02", end="2027-07-04")
        enriched = dict(original, id="dt-bayeux", source_provider="DATAtourisme",
                        source="https://www.datatourisme.fr/", postcode="14400", info="Test")
        self.assertEqual(deduplicate_events([enriched, original]), ([original], 1))
        another_weekend = dict(enriched, id="dt-later", start="2027-07-16", end="2027-07-18")
        self.assertFalse(same_event(enriched, another_weekend))

    def test_separate_manual_ids_are_not_dropped_by_the_import(self):
        a = dict(id="manual-a", name="Médiévales", city="Bayeux",
                 start="2027-07-02", end="2027-07-04")
        b = dict(a, id="manual-b")
        self.assertEqual(deduplicate_events([a, b]), ([a, b], 0))

    @patch.dict("os.environ", {"DATATOURISME_API_KEY": "test-placeholder"})
    @patch.object(datatourisme_import, "fetch_candidates", side_effect=RuntimeError("fixture failure"))
    @patch("builtins.open")
    def test_unavailable_optional_source_does_not_touch_the_queue(self, open_queue, fetch):
        self.assertEqual(datatourisme_import.main(), 0)
        open_queue.assert_not_called()
        fetch.assert_called_once()


if __name__ == "__main__":
    unittest.main()
