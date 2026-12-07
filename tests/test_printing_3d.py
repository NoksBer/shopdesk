"""Shop type "3D printing": Queue stages and starter service types, applied at creation; existing presets unchanged."""
import unittest

from harness import Client, TestServer
from shopdesk.app import App
from shopdesk.profiles import DEFAULT_STATUSES, PROFILES

KEY = "printing_3d"
STAGES = [("Quote", 0), ("Approved", 0), ("Queued", 0), ("Printing", 0), ("Post-processing", 0), ("Ready", 0), ("Delivered", 1)]
SERVICES = ["Custom print", "Replacement part", "Design / CAD work", "Bulk run", "Marketplace sale"]


class Printing3D(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ts = TestServer()
        cls.shop = Client(cls.ts)
        assert cls.shop.register("Layer Shop", "layer-owner@example.com", shop_type=KEY).status == 200

    @classmethod
    def tearDownClass(cls):
        cls.ts.close()

    def test_option_is_on_the_create_shop_form(self):
        types = Client(self.ts).get("/api/bootstrap").json["shop_types"]
        self.assertEqual({t["key"]: t["label"] for t in types}[KEY], "3D printing")
        self.assertEqual(types[-1]["key"], "custom")                                  # "Other / custom" stays last
        self.assertEqual([t["key"] for t in types], list(PROFILES))

    def test_preset_sets_the_queue_stages(self):
        sts = self.shop.get("/api/statuses").json["statuses"]
        self.assertEqual([(s["name"], s["is_closed"]) for s in sts], STAGES)
        board = self.shop.get("/api/board").json
        self.assertEqual([s["name"] for s in board["statuses"]], [n for n, _ in STAGES])    # the Queue columns
        cust = self.shop.post("/api/customers", {"name": "Maker"}).json["id"]
        t = self.shop.post("/api/tickets", {"customer_id": cust, "title": "Bracket"}).json
        self.assertEqual(t["status_name"], "Quote")                                    # new tickets start at the first stage

    def test_preset_sets_the_service_types_with_no_prices(self):
        svcs = self.shop.get("/api/services?include_inactive=1").json["services"]
        self.assertEqual(sorted(s["name"] for s in svcs), sorted(SERVICES))
        self.assertEqual({s["price_cents"] for s in svcs}, {0})

    def test_print_pricing_is_available_to_this_shop(self):
        self.assertEqual(self.shop.get("/api/print/printers").status, 200)
        self.assertEqual(self.shop.get("/api/me").json["ticket_options"], {})           # no ticket changes for this type

    def test_nothing_is_added_twice_on_restart(self):
        before = (self.shop.get("/api/statuses").json["statuses"], self.shop.get("/api/services?include_inactive=1").json["services"])
        App(self.ts.config)
        self.assertEqual((self.shop.get("/api/statuses").json["statuses"], self.shop.get("/api/services?include_inactive=1").json["services"]), before)

    def test_existing_presets_produce_the_same_result_as_before(self):
        for key, expected in (("computer", [n for n, _l, _c in DEFAULT_STATUSES]), ("bicycle", [n for n, _l, _c in DEFAULT_STATUSES])):
            c = Client(self.ts)
            self.assertEqual(c.register("Old %s" % key, "old-%s@example.com" % key, shop_type=key).status, 200)
            self.assertEqual([s["name"] for s in c.get("/api/statuses").json["statuses"]], expected, key)
            self.assertEqual(c.get("/api/services?include_inactive=1").json["services"], [], key)
            self.assertEqual([f["key"] for f in c.get("/api/equipment/fields").json["fields"]], [f["key"] for f in PROFILES[key]["equipment_fields"]], key)
        bike = PROFILES["bicycle"]
        self.assertEqual([f["key"] for f in bike["equipment_fields"]],
                         ["bike_type", "brand", "model", "frame_number", "wheel_size", "components", "requested_service"])
        self.assertEqual(bike["terminology"], {"item": "Bike", "items": "Bikes"})
        self.assertNotIn("statuses", bike)
        self.assertNotIn("starter_services", bike)
        self.assertEqual([n for n, _l, _c in PROFILES["auto_tint"]["statuses"]][:3], ["Quote Requested", "Scheduled", "Checked In"])   # the tinting preset is untouched

    def test_other_shops_do_not_see_these_stages_or_services(self):
        other = Client(self.ts)
        self.assertEqual(other.register("Plain Shop", "plain-3d@example.com", shop_type="general").status, 200)
        names = [s["name"] for s in other.get("/api/statuses").json["statuses"]]
        self.assertNotIn("Printing", names)
        self.assertEqual(other.get("/api/services?include_inactive=1").json["services"], [])
        self.assertEqual(len(self.shop.get("/api/services").json["services"]), 5)


if __name__ == "__main__":
    unittest.main()
