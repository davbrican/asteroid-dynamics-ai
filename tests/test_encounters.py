import unittest
from asteroid_dynamics.encounters import select_events


class EncounterSelectionTests(unittest.TestCase):
    def payload(self):
        return {"signature":{"version":"1.5","source":"NASA/JPL SBDB Close Approach Data API"},
                "fields":["des","jd","dist","orbit_id","cd"],"count":10,
                "data":[["123", "2460740.5","0.008","1","2025-Mar-06 00:00"],
                        ["400", "2460741.5","0.007","1","2025-Mar-07 00:00"],
                        ["400", "2460742.5","0.006","1","2025-Mar-08 00:00"],
                        ["401", "2460740.5","0.002","1","2025-Mar-06 00:00"],
                        ["402", "2460740.5","0.003","1","2025-Mar-06 00:00"],
                        ["403", "2460740.5","0.004","1","2025-Mar-06 00:00"],
                        ["404", "2460740.5","0.005","1","2025-Mar-06 00:00"],
                        ["405", "2460740.5","0.009","1","2025-Mar-06 00:00"],
                        ["406", "2460740.5","0.010","1","2025-Mar-06 00:00"],
                        ["2025 AB", "2460740.5","0.001","1","2025-Mar-06 00:00"]]}

    def test_distance_order_unique_excluded_and_windows(self):
        events = select_events(self.payload(),{"123"})
        self.assertEqual([x["target"] for x in events],["401","402","403","404","400","405"])
        self.assertEqual(events[0]["start"],"2025-02-27")
        self.assertEqual(events[0]["end"],"2025-03-13")
        self.assertAlmostEqual(events[0]["cad_nominal_distance_km"],299195.7414)

    def test_invalid_response(self):
        p = self.payload()
        p["count"]=11
        with self.assertRaisesRegex(ValueError,"Incomplete"):
            select_events(p,set())
        p=self.payload()
        p["signature"]["version"]="9.0"
        with self.assertRaisesRegex(ValueError,"signature"):
            select_events(p,set())
