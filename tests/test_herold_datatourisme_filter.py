import unittest

from herold_datatourisme_filter import curate, decision, matching_primary


def proposal(name, city="Sagonne", start="2027-07-17", end=None, series="s", **kw):
    return dict(id=f"datatourisme-{series}-{start}", source_provider="DATAtourisme",
                name=name, city=city, country="Frankreich", start=start, end=end or start, **kw)


class DatatourismeQualityTests(unittest.TestCase):
    def test_recurring_market_tour_and_cancelled_festival_do_not_pass(self):
        names = ["Marché traditionnel de Monflanquin", "Visite guidée : les médiévales de Sagonne",
                 "[ANNULÉE] Fête médiévale", "24 Heures Motos", "Château médiéval"]
        kept, _, _, _ = curate([proposal(n, series=str(i)) for i, n in enumerate(names)])
        self.assertEqual(kept, [])

    def test_sagonne_days_join_but_another_weekend_stays_separate(self):
        name = "Médiévales de Sagonne 2027"
        a, b, c = [proposal(name, start=d) for d in ("2027-07-17", "2027-07-18", "2027-07-24")]
        kept, _, _, merged = curate([b, c, a])
        self.assertEqual([(r["id"], r["end"]) for r in kept], [(a["id"], b["end"]), (c["id"], c["end"])])
        self.assertEqual(merged, [(b["id"], a["id"])])

    def test_domfront_programme_is_not_a_second_festival(self):
        a = proposal("Les Médiévales de Domfront", "Domfront en Poiraie", "2027-08-06", "2027-08-08")
        b = proposal("Les Médiévales de Domfront, animations au Château",
                     "Domfront en Poiraie", "2027-08-06", "2027-08-08", "sub")
        kept, review, counts, _ = curate([b, a])
        self.assertEqual(kept, [a])
        self.assertEqual(review, [])
        self.assertEqual(counts["programme-in-fest"], 1)
        self.assertTrue(matching_primary(a, dict(a, id="confirmed", city="Domfront")))
        self.assertFalse(matching_primary(a, dict(a, id="confirmed", city="Domfront", end="2027-08-07")))

    def test_existing_manual_row_is_not_rewritten(self):
        event = proposal("Fête Médiévale", "Guérande")
        manual = dict(event, id="manual-fr-guerande-2027", source_provider="manual",
                      name="Fête médiévale de Guérande", website="https://example.org/organiser")
        other = dict(event, id="other-feed-1", source_provider="other")
        self.assertEqual(curate([event, manual, other])[0], [manual, other])

    def test_buhurt_and_named_edition_are_kept(self):
        a = proposal("Tournois de Béhourd")
        b = proposal("29ème Médiévale de Crozant", series="other")
        kept, _, _, _ = curate([a, b])
        self.assertEqual(kept[0]["type"], "Buhurt")
        self.assertEqual(kept[1], b)

    def test_ambiguous_festival_is_kept_outside_queue(self):
        a = proposal("Brancion fête Pâques", info="Dans le cadre de la fête médiévale, rendez-vous au château.")
        self.assertEqual(decision(a)[0], "review")
        kept, review, _, _ = curate([a])
        self.assertEqual(kept, [])
        self.assertEqual(review[0]["id"], a["id"])


if __name__ == "__main__":
    unittest.main()
