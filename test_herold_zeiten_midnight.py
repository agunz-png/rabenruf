import unittest
from herold_zeiten import extract, extract_text_hours, time_slot

EVENT = {"name":"MPS Luhmühlen","start":"2027-09-04","end":"2027-09-05"}

class MidnightHoursTest(unittest.TestCase):
    def parse(self, text):
        return extract_text_hours(EVENT, "<p>Samstag: "+text+" Uhr</p>")

    def test_luhmuehlen_weekend(self):
        html = "<table><tr><td>Samstag:</td><td>11:00 - 24:00 Uhr</td></tr><tr><td>Sonntag:</td><td>11:00 - 19:00 Uhr</td></tr></table>"
        self.assertEqual(extract_text_hours(EVENT,html), [
            {"date":"2027-09-04","open":"11:00","close":"24:00"},
            {"date":"2027-09-05","open":"11:00","close":"19:00"}])

    def test_following_day(self):
        self.assertEqual(self.parse("16:00–01:00"), [
            {"date":"2027-09-04","open":"16:00","close":"01:00","closeNextDay":True}])
        self.assertEqual(self.parse("12:00–00:00"), [
            {"date":"2027-09-04","open":"12:00","close":"24:00"}])

    def test_invalid(self):
        for value in ["24:00–02:00","11:00–24:01","11:00–25:00","11:00–11:00","12:77–24:00","55:00–24:00"]:
            with self.subTest(value=value):
                self.assertEqual(self.parse(value), [])

    def test_conflicting_and_outside_dates(self):
        self.assertEqual(extract_text_hours(EVENT,"<p>Samstag: 11:00–18:00</p><p>Samstag: 11:00–19:00</p>"), [])
        self.assertEqual(extract_text_hours(EVENT,"<p>Freitag: 11:00–19:00</p>"), [])

    def test_no_inferred_overnight_jsonld(self):
        self.assertIsNone(time_slot("2027-09-04","16:00","01:00"))
        html = '<script type="application/ld+json">{"@type":"Event","name":"MPS Luhmühlen","startDate":"2027-09-04T11:00:00+02:00","endDate":"2027-09-05T19:00:00+02:00"}</script>'
        self.assertEqual(extract(EVENT,html,"https://example.org"), [])
