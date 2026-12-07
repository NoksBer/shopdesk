"""Print Pricing: calculator math, API, seeds, permissions, tenant isolation and locked quotes."""
import pathlib
import sqlite3
import tempfile
import unittest
from decimal import Decimal as D

from harness import Client, TestServer
from shopdesk import printcalc
from shopdesk.db import connect, migrate

MIGRATIONS = pathlib.Path(__file__).resolve().parent.parent / "shopdesk" / "migrations" / "tenant"

SETTINGS = {"electricity_rate_kwh": 0.15, "labor_rate_design": 25, "labor_rate_setup": 20, "labor_rate_post": 20,
            "markup_pct": 40, "minimum_charge": 10, "rush_fee": 10, "tax_rate": 0, "default_deposit_pct": 50, "default_waste_pct": 8}
PETG = {"name": "PETG", "spool_price": 22, "spool_weight_g": 1000, "waste_pct": 8}
PRINTER = {"name": "Kiln", "hourly_rate": 0.45, "avg_watts": 150, "purchase_price": 300, "lifetime_hours": 5000}
# The worked example from the brief: PETG, 120 g, 6.5 h, qty 1, post-processing 20 min, setup 10 min, design 0
JOB = {"grams": 120, "hours": 6, "minutes": 30, "quantity": 1, "setup_min": 10, "post_min": 20, "design_min": 0}


class Calculator(unittest.TestCase):
    def calc(self, inp=None, settings=None, material=None, printer=PRINTER):
        return printcalc.calculate(dict(JOB, **(inp or {})), dict(SETTINGS, **(settings or {})), material or PETG, printer)

    def test_worked_example(self):
        r = self.calc()
        self.assertEqual((r["material"], r["machine"], r["labor"], r["subtotal"], r["price"]),
                         (D("2.85"), D("2.93"), D("10.00"), D("15.78"), D("22.09")))
        self.assertEqual((r["cost"], r["profit"], r["margin_pct"], r["profit_per_hour"]), (D("15.78"), D("6.31"), D("28.6"), D("0.97")))
        self.assertFalse(r["minimum_applied"])

    def test_material_cost_uses_cost_per_gram_and_waste(self):
        r = self.calc()
        self.assertEqual(r["cost_per_gram"], D("0.0220"))
        self.assertEqual(r["material"], D("2.85"))                                    # 120 x 0.022 x 1.08 = 2.8512
        self.assertEqual(self.calc(material=dict(PETG, waste_pct=0))["material"], D("2.64"))
        self.assertEqual(self.calc({"quantity": 3})["material"], D("8.55"))           # grams are per piece

    def test_machine_rate_is_computed_unless_overridden(self):
        computed = dict(PRINTER, hourly_rate=None)
        self.assertEqual(printcalc.machine_rate(computed, 0.15), D("0.0825"))        # 150 W x $0.15/kWh + $300 / 5000 h
        self.assertEqual(printcalc.machine_rate(dict(PRINTER, hourly_rate=0), 0.15), D("0.0825"))   # 0 = no override
        self.assertEqual(printcalc.machine_rate(PRINTER, 0.15), D("0.45"))           # the override wins
        self.assertEqual(printcalc.machine_rate(dict(computed, lifetime_hours=0), 0.15), D("0.0225"))   # no divide by zero
        self.assertEqual(self.calc(printer=computed)["machine"], D("0.54"))          # 6.5 h x 0.0825 = 0.53625

    def test_labor_spreads_setup_over_the_quantity(self):
        one = self.calc()
        four = self.calc({"quantity": 4})
        self.assertEqual(one["setup"], D("3.33"))
        self.assertEqual(four["setup"], D("3.33"))                                    # setup is charged once for the whole job
        self.assertEqual(four["post_processing"], D("26.67"))                         # post-processing is per piece
        self.assertEqual(four["labor"], D("30.00"))
        self.assertEqual(self.calc({"design_min": 30})["design"], D("12.50"))         # design at $25/h, once per job
        self.assertEqual(four["per_piece"]["cost"], (four["subtotal"] / 4).quantize(D("0.01")))
        self.assertLess(four["per_piece"]["cost"], one["cost"] * D("1.001"))
        # setup per piece falls as the quantity rises
        self.assertLess(self.calc({"quantity": 10, "post_min": 0})["subtotal"] / 10, self.calc({"quantity": 1, "post_min": 0})["subtotal"])

    def test_minimum_charge(self):
        r = self.calc({"grams": 1, "hours": 0, "minutes": 6, "setup_min": 0, "post_min": 0})
        self.assertTrue(r["minimum_applied"])
        self.assertEqual((r["marked_up"] < D("10"), r["price"]), (True, D("10.00")))
        self.assertEqual(self.calc(settings={"minimum_charge": 50})["price"], D("50.00"))
        self.assertEqual(self.calc(settings={"minimum_charge": 0})["price"], D("22.09"))

    def test_rush_shipping_tax_and_deposit_are_separate_lines(self):
        r = self.calc({"rush": True, "shipping": "5"}, {"tax_rate": 10})
        self.assertEqual((r["price"], r["rush_fee"], r["shipping"]), (D("22.09"), D("10.00"), D("5.00")))
        self.assertEqual(r["tax"], D("3.21"))                                         # (22.09 + 10.00) x 10%; shipping is not taxed
        self.assertEqual(r["total"], D("40.30"))
        self.assertEqual(r["deposit"], D("20.15"))
        self.assertEqual((r["profit"], r["margin_pct"]), (D("16.31"), D("50.8")))     # rush is income; tax and shipping are not
        plain = self.calc()
        self.assertEqual((plain["rush_fee"], plain["shipping"], plain["tax"], plain["total"]), (D("0.00"), D("0.00"), D("0.00"), D("22.09")))

    def test_ballpark_needs_only_material_grams_and_hours(self):
        r = self.calc({"ballpark": True, "setup_min": 99, "post_min": 99, "design_min": 99, "rush": True, "shipping": 50, "quantity": 1})
        self.assertEqual((r["labor"], r["rush_fee"], r["shipping"]), (D("0.00"), D("0.00"), D("0.00")))
        self.assertEqual(r["subtotal"], D("5.78"))                                    # material 2.85 + machine 2.93 only
        self.assertEqual(printcalc.calculate({"grams": 10, "hours": 1, "ballpark": True}, SETTINGS, PETG, None)["machine"], D("0.00"))

    def test_per_piece_figures(self):
        r = self.calc({"quantity": 5})
        self.assertEqual(r["per_piece"]["price"], (r["price"] / 5).quantize(D("0.01")))
        self.assertEqual(r["per_piece"]["profit_per_hour"], r["profit_per_hour"])


class PrintPricingApi(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ts = TestServer()
        cls.owner = Client(cls.ts)
        assert cls.owner.register("Print Shop", "print-owner@example.com").status == 200
        cls.ts.add_user(cls.owner.tenant_id, "print-tech@example.com", "technician")
        cls.tech = Client(cls.ts)
        assert cls.tech.login("print-tech@example.com").status == 200

    @classmethod
    def tearDownClass(cls):
        cls.ts.close()

    def material(self, name):
        return next(m for m in self.owner.get("/api/print/materials").json["materials"] if m["name"] == name)

    def worked_body(self, **extra):
        body = {"mode": "full", "material_id": self.material("PETG")["id"], "printer_id": self.printer_id, "grams": 120, "hours": 6, "minutes": 30,
                "quantity": 1, "setup_min": 10, "post_min": 20, "design_min": 0}
        body.update(extra)
        return body

    def setUp(self):
        self.assertEqual(self.owner.put("/api/print/settings", SETTINGS).status, 200)
        printers = self.owner.get("/api/print/printers").json["printers"]
        kiln = next(p for p in printers if p["name"] == "Kiln")
        self.printer_id = kiln["id"]
        self.assertEqual(self.owner.put("/api/print/printers/%s" % kiln["id"], dict(PRINTER, model="Elegoo Centauri 2", enclosed=False, status="active")).status, 200)

    # ---- seeds
    def test_starter_printer_materials_and_settings(self):
        db = self.ts.tenant_db(self.owner.tenant_id)
        printers = [dict(r) for r in db.execute("SELECT * FROM printers")]
        db.close()
        self.assertEqual([(p["name"], p["model"], p["enclosed"]) for p in printers], [("Kiln", "Elegoo Centauri 2", 0)])
        names = [m["name"] for m in self.owner.get("/api/print/materials").json["materials"]]
        self.assertEqual(sorted(names), sorted(["PLA", "PETG", "ABS/ASA", "TPU"]))
        self.assertEqual(self.material("PETG")["cost_per_gram"], "0.0220")           # computed, not stored
        db = self.ts.tenant_db(self.owner.tenant_id)
        cols = {r["name"] for r in db.execute("PRAGMA table_info(materials)")}
        db.close()
        self.assertEqual(cols, {"id", "name", "spool_price", "spool_weight_g", "waste_pct", "created_at", "updated_at"})
        s = self.owner.get("/api/print/settings").json
        self.assertEqual(set(SETTINGS) - set(s), set())

    def test_every_new_shop_gets_the_starter_rows_and_they_are_separate(self):
        other = Client(self.ts)
        self.assertEqual(other.register("Second Print Shop", "print-second@example.com").status, 200)
        self.assertEqual(len(other.get("/api/print/printers").json["printers"]), 1)
        self.assertEqual(len(other.get("/api/print/materials").json["materials"]), 4)
        mine = self.owner.get("/api/print/printers").json["printers"][0]["id"]
        self.assertNotEqual(mine, other.get("/api/print/printers").json["printers"][0]["id"])
        self.assertEqual(other.put("/api/print/printers/%s" % mine, dict(PRINTER)).status, 404)
        self.assertEqual(other.request("DELETE", "/api/print/printers/%s" % mine).status, 404)

    def test_migration_is_additive_on_an_existing_install(self):
        with tempfile.TemporaryDirectory() as d:
            old = pathlib.Path(d) / "old"
            old.mkdir()
            for f in MIGRATIONS.glob("*.sql"):
                if int(f.name.split("_")[0]) < 15:
                    (old / f.name).write_text(f.read_text(encoding="utf-8"), encoding="utf-8")
            conn = connect(pathlib.Path(d) / "t.db")
            migrate(conn, old)
            conn.execute("INSERT INTO business_profile(id, name, shop_type, updated_at) VALUES(1,'Old','computer','2020-01-01T00:00:00Z')")
            conn.execute("INSERT INTO customers(id, type, name, created_at, updated_at) VALUES('c1','individual','Keep Me','2020-01-01T00:00:00Z','2020-01-01T00:00:00Z')")
            migrate(conn, MIGRATIONS)
            self.assertEqual(conn.execute("SELECT name FROM customers WHERE id='c1'").fetchone()[0], "Keep Me")
            self.assertEqual(conn.execute("SELECT name FROM business_profile").fetchone()[0], "Old")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM printers").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM materials").fetchone()[0], 4)
            migrate(conn, MIGRATIONS)                                                  # running again adds nothing
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM printers").fetchone()[0], 1)
            conn.close()

    # ---- calculator over the API
    def test_worked_example_through_the_api(self):
        r = self.owner.post("/api/print/calculate", self.worked_body())
        self.assertEqual(r.status, 200, r.raw)
        res = r.json["result"]
        self.assertEqual((res["material"], res["machine"], res["labor"], res["subtotal"], res["price"]),
                         ("2.85", "2.93", "10.00", "15.78", "22.09"))
        self.assertEqual((res["profit"], res["margin_pct"], res["profit_per_hour"]), ("6.31", "28.6", "0.97"))
        self.assertEqual(res["per_piece"]["price"], "22.09")

    def test_ballpark_mode_needs_no_printer_or_labor_inputs(self):
        r = self.owner.post("/api/print/calculate", {"mode": "ballpark", "material_id": self.material("PLA")["id"], "grams": 50, "hours": 2})
        self.assertEqual(r.status, 200, r.raw)
        self.assertEqual(r.json["result"]["labor"], "0.00")
        self.assertTrue(r.json["result"]["ballpark"])
        self.assertEqual(self.owner.post("/api/print/calculate", {"mode": "full", "material_id": self.material("PLA")["id"], "grams": 50, "hours": 2}).status, 400)

    def test_input_validation(self):
        for change in ({"grams": 0}, {"grams": -5}, {"grams": "abc"}, {"hours": 0, "minutes": 0}, {"quantity": 0}, {"quantity": 10001},
                       {"setup_min": -1}, {"shipping": -1}, {"rush": "yes"}, {"mode": "other"}, {"minutes": 60}, {"grams": True}):
            self.assertEqual(self.owner.post("/api/print/calculate", self.worked_body(**change)).status, 400, change)
        self.assertEqual(self.owner.post("/api/print/calculate", self.worked_body(material_id="nope")).status, 404)
        self.assertEqual(self.owner.post("/api/print/calculate", self.worked_body(printer_id="nope")).status, 404)

    def test_shipping_rush_tax_through_the_api(self):
        self.owner.put("/api/print/settings", dict(SETTINGS, tax_rate=10))
        res = self.owner.post("/api/print/calculate", self.worked_body(rush=True, shipping=5)).json["result"]
        self.assertEqual((res["rush_fee"], res["shipping"], res["tax"], res["total"], res["deposit"]), ("10.00", "5.00", "3.21", "40.30", "20.15"))

    # ---- settings, printers, materials
    def test_settings_validation_and_audit(self):
        self.assertEqual(self.owner.put("/api/print/settings", dict(SETTINGS, markup_pct=-1)).status, 400)
        self.assertEqual(self.owner.put("/api/print/settings", dict(SETTINGS, tax_rate=101)).status, 400)
        bad = dict(SETTINGS)
        del bad["rush_fee"]
        self.assertEqual(self.owner.put("/api/print/settings", bad).status, 400)
        self.assertIn("print.settings", [e["action"] for e in self.owner.get("/api/audit?limit=300").json["events"]])

    def test_printer_and_material_crud(self):
        r = self.owner.post("/api/print/printers", {"name": "Spare", "model": "X1", "enclosed": True, "avg_watts": 200,
                                                    "purchase_price": 500, "lifetime_hours": 4000, "status": "active"})
        self.assertEqual(r.status, 201, r.raw)
        p = r.json
        self.assertTrue(p["enclosed"])
        self.assertEqual(self.owner.post("/api/print/printers", {"name": "spare"}).status, 409)
        self.assertEqual(self.owner.put("/api/print/printers/%s" % p["id"], {"name": "Spare", "status": "retired"}).json["status"], "retired")
        self.assertEqual(self.owner.post("/api/print/printers", {"name": "Bad", "status": "exploded"}).status, 400)
        listed = next(x for x in self.owner.get("/api/print/printers").json["printers"] if x["id"] == p["id"])
        self.assertEqual(listed["machine_rate"], "0.00")      # the PUT above sent only a name and status, so watts and price reset to 0
        self.assertEqual(self.owner.request("DELETE", "/api/print/printers/%s" % p["id"]).status, 200)
        m = self.owner.post("/api/print/materials", {"name": "Nylon", "spool_price": 40, "spool_weight_g": 500, "waste_pct": 12}).json
        self.assertEqual(m["cost_per_gram"], "0.0800")
        self.assertEqual(self.owner.post("/api/print/materials", {"name": "NYLON", "spool_price": 1, "spool_weight_g": 1}).status, 409)
        self.assertEqual(self.owner.post("/api/print/materials", {"name": "Zero", "spool_price": 1, "spool_weight_g": 0}).status, 400)
        self.assertEqual(self.owner.put("/api/print/materials/%s" % m["id"], {"name": "Nylon", "spool_price": 50, "spool_weight_g": 500, "waste_pct": 12}).json["cost_per_gram"], "0.1000")
        self.assertEqual(self.owner.request("DELETE", "/api/print/materials/%s" % m["id"]).status, 200)

    # ---- saved quotes are locked
    def test_saved_quote_is_a_frozen_snapshot(self):
        r = self.owner.post("/api/print/quotes", dict(self.worked_body(), customer_name="Pat Customer", description="Bracket x1"))
        self.assertEqual(r.status, 201, r.raw)
        q = r.json
        self.assertEqual((q["customer_name"], q["total_cents"], q["quantity"]), ("Pat Customer", 2209, 1))
        before = self.owner.get("/api/print/quotes/%s" % q["id"]).json["snapshot"]
        self.assertEqual(before["result"]["price"], "22.09")
        self.assertEqual((before["material"]["name"], before["printer"]["name"], before["settings"]["markup_pct"]), ("PETG", "Kiln", 40))
        # change every input it depended on
        self.owner.put("/api/print/settings", dict(SETTINGS, markup_pct=200, minimum_charge=99))
        self.owner.put("/api/print/materials/%s" % self.material("PETG")["id"], {"name": "PETG", "spool_price": 99, "spool_weight_g": 1000, "waste_pct": 50})
        self.owner.request("DELETE", "/api/print/printers/%s" % self.printer_id)
        after = self.owner.get("/api/print/quotes/%s" % q["id"]).json
        self.assertEqual(after["snapshot"], before)
        self.assertEqual(after["total_cents"], 2209)
        # the database itself refuses edits to a saved quote
        db = self.ts.tenant_db(self.owner.tenant_id)
        with self.assertRaises(sqlite3.DatabaseError):
            db.execute("UPDATE print_quotes SET total_cents=1 WHERE id=?", (q["id"],))
        db.close()
        listed = self.owner.get("/api/print/quotes").json
        self.assertIn(q["id"], [x["id"] for x in listed["quotes"]])
        self.assertNotIn("snapshot", listed["quotes"][0])
        self.assertEqual(self.owner.request("DELETE", "/api/print/quotes/%s" % q["id"]).status, 200)
        self.assertEqual(self.owner.get("/api/print/quotes/%s" % q["id"]).status, 404)
        self.assertEqual(self.owner.put("/api/print/quotes/%s" % q["id"], {}).status, 405)      # there is no edit route
        # restore what the other tests expect
        self.owner.put("/api/print/materials/%s" % self.material("PETG")["id"], PETG)
        self.owner.post("/api/print/printers", dict(PRINTER, model="Elegoo Centauri 2", status="active"))

    def test_quote_inputs_are_checked_like_the_calculator(self):
        self.assertEqual(self.owner.post("/api/print/quotes", self.worked_body(grams=0)).status, 400)
        self.assertEqual(self.owner.post("/api/print/quotes", dict(self.worked_body(), customer_name="x" * 121)).status, 400)

    # ---- access and isolation
    def test_permissions(self):
        anon = Client(self.ts)
        for path in ("/api/print/settings", "/api/print/printers", "/api/print/materials", "/api/print/quotes"):
            self.assertEqual(anon.get(path).status, 401, path)
            self.assertEqual(self.tech.get(path).status, 200, path)                  # same as the services catalogue: staff can look
        self.assertEqual(self.tech.post("/api/print/calculate", self.worked_body()).status, 200)
        self.assertEqual(self.tech.put("/api/print/settings", SETTINGS).status, 403)
        self.assertEqual(self.tech.post("/api/print/printers", {"name": "Nope"}).status, 403)
        self.assertEqual(self.tech.post("/api/print/materials", {"name": "Nope", "spool_price": 1, "spool_weight_g": 1}).status, 403)
        self.assertEqual(self.tech.post("/api/print/quotes", self.worked_body()).status, 403)

    def test_quotes_and_rates_are_private_to_each_shop(self):
        q = self.owner.post("/api/print/quotes", dict(self.worked_body(), customer_name="Private")).json
        other = Client(self.ts)
        self.assertEqual(other.register("Isolated Print Shop", "print-isolated@example.com").status, 200)
        self.assertEqual(other.get("/api/print/quotes").json["quotes"], [])
        self.assertEqual(other.get("/api/print/quotes/%s" % q["id"]).status, 404)
        self.assertEqual(other.request("DELETE", "/api/print/quotes/%s" % q["id"]).status, 404)
        self.assertEqual(other.post("/api/print/calculate", self.worked_body()).status, 404)     # another shop's material id
        self.assertEqual(other.put("/api/print/settings", dict(SETTINGS, markup_pct=1)).status, 200)
        self.assertEqual(self.owner.get("/api/print/settings").json["markup_pct"], 40)


class PageGuards(unittest.TestCase):
    def test_nav_route_and_script_are_wired(self):
        static = pathlib.Path(__file__).resolve().parent.parent / "static"
        app = (static / "app.js").read_text(encoding="utf-8")
        self.assertIn('["#/print-pricing", "Print Pricing"]', app)
        self.assertIn("printPricingView", app)
        self.assertIn("/printpricing.js", (static / "index.html").read_text(encoding="utf-8"))
        js = (static / "printpricing.js").read_text(encoding="utf-8")
        for bad in ("innerHTML", "eval(", "document.write"):
            self.assertNotIn(bad, js)


if __name__ == "__main__":
    unittest.main()
