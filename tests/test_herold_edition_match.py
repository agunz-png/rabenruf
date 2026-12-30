import unittest
from herold_edition_match import edition_evidence, exact_approved_target


def event(name,city,**kw):
    return dict(name=name,city=city,country="Deutschland",start="2027-05-06",end="2027-05-09",**kw)


class EditionMatchTests(unittest.TestCase):
    def test_mps_acronym_same_city_and_dates(self):
        a=event("MPS Rastede","Rastede")
        b=event("Mittelalterliches Phantasie Spectaculum","Rastede")
        self.assertEqual(edition_evidence(a,b),2)

    def test_name_variation_and_wrong_city_are_review_only(self):
        self.assertEqual(edition_evidence(event("Mittelalterspektakel Sandizell","Hilgertshausen-Tandern"),event("Mittelalter Spektakel Sandizell","Schrobenhausen")),1)
        self.assertEqual(edition_evidence(event("Ritterfest am Kloster","Jericho"),event("6. Ritterfest am Kloster Jerichow","Jerichow")),1)
        self.assertEqual(edition_evidence(event("Ritterfest am Kloster Jerichow","Jericho"),event("6. Ritterfest am Kloster Jerichow","Jerichow")),1)
        self.assertEqual(edition_evidence(event("Oster-Ritterfest Zitadelle Spandau","Berlin"),event("20. Osterspectaculum auf der Zitadelle Spandau","Berlin Spandau")),1)

    def test_same_event_specific_name_and_city(self):
        a=event("Burgfrühling mit Mittelalterfest","Wertheim")
        b=event("Mittelalterfest Burgfrühling","Wertheim")
        self.assertEqual(edition_evidence(a,b),2)
        self.assertEqual(exact_approved_target(a,[("one",b)]),"one")
        self.assertIsNone(exact_approved_target(a,[("one",b),("two",b)]))

    def test_generic_venue_or_directory_does_not_auto_merge(self):
        a=event("Mittelaltermarkt","Berlin",website="https://mytholon.com/5vents/index.php",venue="Schloss A")
        b=event("Mittelaltermarkt","Berlin",website="https://mytholon.com/5vents/index.php",venue="Schloss B")
        self.assertLess(edition_evidence(a,b),2)
        self.assertEqual(edition_evidence(event("Ritterfest","Berlin",venue="Burg Nordberg"),event("Mittelaltermarkt","Berlin",venue="Schloss Südpark")),0)
        self.assertIsNone(exact_approved_target(a,[("one",b)]))

    def test_separate_weekends_and_countries(self):
        a=event("MPS Bückeburg","Bückeburg")
        b=dict(a,start="2027-05-13",end="2027-05-16")
        self.assertEqual(edition_evidence(a,b),0)
        self.assertEqual(edition_evidence(a,dict(a,country="Schweiz")),0)

    def test_overlap_only_review_even_same_venue(self):
        a=event("Historischer Martinsmarkt","Saarlouis",venue="Ravelingelände")
        b=dict(a,start="2027-03-26",end="2027-11-14")
        self.assertEqual(edition_evidence(a,b),1)
        self.assertIsNone(exact_approved_target(a,[("one",b)]))

    def test_specific_venue_with_different_city(self):
        a=event("Turnierspiele","Schloss Weissenstein",venue="Schloss Weissenstein")
        b=event("Turnierspiele","Pommersfelden",venue="Schloss Weissenstein")
        self.assertEqual(edition_evidence(a,b),2)

if __name__=="__main__":
    unittest.main()
