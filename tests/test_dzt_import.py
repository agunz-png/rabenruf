import copy
import json
import os
import tempfile
import unittest
from datetime import date
from pathlib import Path
from unittest.mock import patch

from dzt_import import (to_candidates,schedule_periods,merge_queue,reviewed_target,
                        candidate_id,license_info,Client,DztError,main,collect,PROVIDER)
from herold_weitere_quellen import same_event

TODAY=date(2026,12,30)
SCHEMA="https://schema.org/"
def node(**kwargs):
    return {SCHEMA+k:v for k,v in kwargs.items()}
def event(**kwargs):
    item={"@id":"https://example.org/event/1","@type":[SCHEMA+"Event"],
      **node(name=[{"@language":"en","@value":"Medieval market"},{"@language":"de","@value":"Mittelaltermarkt Burg Test"}],
        sdLicense={"@id":"https://creativecommons.org/licenses/by/4.0/"},sdPublisher="Tourismus Test",
        location=node(name="Burg Test",address=node(addressLocality="Teststadt",postalCode="12345",
        streetAddress="Burgstrasse 1",addressCountry="DE"),geo=node(latitude=50.1,longitude=8.1)),
        eventSchedule=[node(startDate="2027-05-15",endDate="2027-05-15",startTime="10:00:00",endTime="18:00:00"),
            node(startDate="2027-05-16",endDate="2027-05-16",startTime="11:00:00",endTime="19:00:00")])}
    item.update(node(**kwargs))
    return item
class Fake:
    def __init__(self,objects=None):self.objects=objects or {};self.requests=0
    def get(self,uri):return self.objects.get(uri,{})
class Tests(unittest.TestCase):
    def test_data_quality(self):
        item=to_candidates(event(),Fake(),TODAY)[0]
        self.assertEqual((item["start"],item["end"]),("2027-05-15","2027-05-16"))
        self.assertEqual(item["source_provider"],PROVIDER)
        self.assertEqual(item["name"],"Mittelaltermarkt Burg Test")
        self.assertEqual(item["pin_status"],"approximate")
        self.assertEqual(item["source_license"],"https://creativecommons.org/licenses/by/4.0/")
        self.assertIn("Tourismus Test",item["source_attribution"])
        self.assertEqual(len(item["hoursReview"]["dailyHours"]),2)
        self.assertNotIn("dailyHours",item)
        self.assertNotIn("flyer",item)
    def test_date_groups(self):
        row=event(eventSchedule=[node(startDate="2027-09-11",endDate="2027-09-13",byDay=["https://schema.org/Saturday","https://schema.org/Sunday"],repeatFrequency="P1W"),
        node(startDate="2027-09-18",endDate="2027-09-20",byDay=["https://schema.org/Saturday","https://schema.org/Sunday"],repeatFrequency="P1W")])
        items=to_candidates(row,Fake(),TODAY)
        self.assertEqual([(x["start"],x["end"]) for x in items],[("2027-09-11","2027-09-12"),("2027-09-18","2027-09-19")])
        self.assertNotEqual(items[0]["id"],items[1]["id"])
        self.assertFalse(same_event(items[0],items[1]))
    def test_ongoing_id_preserved(self):
        row=event()
        self.assertEqual(to_candidates(row,Fake(),TODAY)[0]["id"],to_candidates(row,Fake(),date(2027,5,16))[0]["id"])
        self.assertEqual(to_candidates(row,Fake(),date(2027,5,17)),[])
    def test_midnight_boundary_and_invalid_times(self):
        row=event(eventSchedule=[node(startDate="2027-07-30T17:00:00+02:00",endDate="2027-07-30T00:00:00+02:00"),
        node(startDate="2027-07-31T11:00:00+02:00",endDate="2027-08-01T00:00:00+02:00")])
        item=to_candidates(row,Fake(),TODAY)[0]
        self.assertEqual((item["start"],item["end"]),("2027-07-30","2027-07-31"))
        self.assertEqual(item["hoursReview"]["dailyHours"],[{"date":"2027-07-31","open":"11:00","close":"24:00"}])
    def test_legacy_parent(self):
        row=event(startDate="2021-08-10",eventSchedule=[node(startDate="2027-08-09",endDate="2027-08-10")])
        self.assertEqual(to_candidates(row,Fake(),TODAY),[])
    def test_reject_unlicensed_cancelled_or_tour(self):
        for kw in ({"sdLicense":"https://creativecommons.org/publicdomain/mark/1.0/"},
                   {"sdLicense":"https://cms.thuecat.org/datenquelle-thuecat"},
                   {"sdLicense":None}, {"eventStatus":"https://schema.org/EventCancelled"},
                   {"name":"Mittelalter Markt Führung"},{"name":"Käse Wochenmarkt"},
                   {"name":"Ritterfest Workshop"}):
            self.assertEqual(to_candidates(event(**kw),Fake(),TODAY),[],kw)
    def test_linked_license_and_venue(self):
        addr="http://onlim.com/entity/address"; geo="http://onlim.com/entity/geo"; lic="http://onlim.com/entity/license"
        row=event(sdLicense={"@id":lic},location=node(name="Burg",address={"@id":addr},geo={"@id":geo}))
        client=Fake({addr:node(addressLocality="Teststadt",postalCode="12345",addressCountry="Deutschland",streetAddress="Burgstrasse"),
            geo:node(latitude=50.1,longitude=8.1),lic:node(license="https://creativecommons.org/licenses/by-sa/4.0/legalcode.de")})
        item=to_candidates(row,client,TODAY)[0]
        self.assertEqual(item["source_license"],"https://creativecommons.org/licenses/by-sa/4.0/")
        self.assertEqual(item["lat"],50.1)
    def test_wrong_country_and_ambiguous_venue(self):
        for country in ["AT","Frankreich"]:
            self.assertEqual(to_candidates(event(location=node(name="Burg",address=node(addressLocality="Test",postalCode="12345",addressCountry=country))),Fake(),TODAY),[])
        self.assertEqual(to_candidates(event(location=[node(name="Burg A",address=node(addressLocality="Test",postalCode="12345",addressCountry="DE")),
            node(name="Burg B",address=node(addressLocality="Test",postalCode="12345",addressCountry="DE"))]),Fake(),TODAY),[])
    def test_merge_preserves_other_sources_and_cache(self):
        row=to_candidates(event(),Fake(),TODAY)[0];manual={"id":"manual-a","source_provider":"manual"}
        other={"id":"other","source_provider":"Mirimor"}
        fresh=dict(row,source_creator="Updated")
        self.assertEqual(merge_queue([manual,other,row],[fresh]),[manual,other,fresh])
        self.assertEqual(merge_queue([manual,other,row],[]),[manual,other,row])
    def test_no_dzt_dedup_on_partial_range(self):
        row=to_candidates(event(),Fake(),TODAY)[0]
        self.assertFalse(same_event(row,dict(row,end="2027-05-17")))
        self.assertFalse(same_event(row,dict(row,country="Österreich")))
        self.assertTrue(same_event(row,dict(row,id="other")))
    def test_exact_reviewed_mapping(self):
        row={"source_provider":PROVIDER,"source":"https://mein.toubiz.de/api/v1/event/fd345b3a-fb94-47f1-8b23-06162976ad53",
             "start":"2027-07-30","end":"2027-08-01","city":"Pfullendorf","country":"Deutschland"}
        approved=[("eu-source-9530ed572fd226d6",dict(row))]
        self.assertEqual(reviewed_target(row,approved),"eu-source-9530ed572fd226d6")
        self.assertIsNone(reviewed_target(dict(row,end="2027-08-02"),approved))
        self.assertIsNone(reviewed_target(row,[]))
        self.assertIsNone(reviewed_target(row,[(approved[0][0],dict(row,city="Anderer Ort"))]))
    def test_autumn_source_separate_and_sunday_not_guessed(self):
        row=event(eventSchedule=[node(startDate="2027-09-11",endDate="2027-09-12"),node(startDate="2027-09-18",endDate="2027-09-19")])
        row["@id"]="https://data.rlp-tourismus.de/api/v4/universal/6884e5e2-dac5-487d-b70b-e5faad2ac686"
        items=to_candidates(row,Fake(),TODAY)
        self.assertEqual(len(items),2)
        for item in items:
            self.assertEqual(item["hoursReview"]["dailyHours"],[{"date":item["start"],"open":"12:00","close":"20:00"}])
            self.assertIn("Schliesszeit wird noch geprüft",item["info"])
    def test_auth_failure_stops_queries(self):
        class Auth(Fake):
            def request(self,*args):
                self.requests+=1
                raise DztError("DZT HTTP 403")
        client=Auth()
        rows,stats=collect(client,TODAY)
        self.assertEqual(rows,[])
        self.assertEqual(client.requests,1)
        self.assertTrue(stats["partial"])
    def test_missing_secret_and_no_write(self):
        with patch.dict(os.environ,{"DZT_API_KEY":""}):
            self.assertEqual(main(),1)
    def test_bounded_request_only_provider(self):
        with self.assertRaises(DztError):
            Client("test").request("https://evil.invalid")
    def test_hop_and_name_relevance(self):
        self.assertEqual(to_candidates(event(name="Ritterburg Führung"),Fake(),TODAY),[])
        self.assertEqual(to_candidates(event(name="Buhurt Cup"),Fake(),TODAY)[0]["type"],"Buhurt")

if __name__=="__main__":unittest.main()
