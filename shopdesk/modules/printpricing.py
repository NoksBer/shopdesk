"""Print Pricing calculator for 3D printing work: settings, printers, materials, a calculator and locked saved quotes.
Same access rules as the services catalogue: services.read to look and calculate, services.write to change anything."""
import json
import sqlite3
from decimal import Decimal, InvalidOperation

from .. import printcalc
from ..audit import audit
from ..db import tx
from ..util import ApiError, clean_text, new_id, now_iso

D = Decimal
STATUSES = ("active", "maintenance", "retired")
SETTING_RANGES = {                      # column: (minimum, maximum)
    "electricity_rate_kwh": (0, 10), "labor_rate_design": (0, 1000), "labor_rate_setup": (0, 1000),
    "labor_rate_post": (0, 1000), "markup_pct": (0, 1000), "minimum_charge": (0, 100000), "rush_fee": (0, 100000),
    "tax_rate": (0, 100), "default_deposit_pct": (0, 100), "default_waste_pct": (0, 100),
}
SETTING_COLS = tuple(SETTING_RANGES)
PRINTER_COLS = "id, name, model, enclosed, hourly_rate, avg_watts, purchase_price, lifetime_hours, status, created_at, updated_at"
MATERIAL_COLS = "id, name, spool_price, spool_weight_g, waste_pct, created_at, updated_at"
# Whole statements are built once here (never from request data) so every execute() below gets a plain constant.
PRINTER_ONE = "SELECT " + PRINTER_COLS + " FROM printers WHERE id=?"
PRINTER_LIST = "SELECT " + PRINTER_COLS + " FROM printers ORDER BY name COLLATE NOCASE"
PRINTER_DEFAULT = "SELECT " + PRINTER_COLS + " FROM printers WHERE status='active' ORDER BY created_at, id LIMIT 1"
MATERIAL_ONE = "SELECT " + MATERIAL_COLS + " FROM materials WHERE id=?"
MATERIAL_LIST = "SELECT " + MATERIAL_COLS + " FROM materials ORDER BY name COLLATE NOCASE"
SETTINGS_SQL = "SELECT " + ", ".join(SETTING_COLS) + ", updated_at FROM print_settings WHERE id=1"


def register(router):
    router.add("GET", "/api/print/settings", get_settings, "services.read")
    router.add("PUT", "/api/print/settings", put_settings, "services.write")
    router.add("GET", "/api/print/printers", list_printers, "services.read")
    router.add("POST", "/api/print/printers", create_printer, "services.write")
    router.add("PUT", "/api/print/printers/<id>", update_printer, "services.write")
    router.add("DELETE", "/api/print/printers/<id>", delete_printer, "services.write")
    router.add("GET", "/api/print/materials", list_materials, "services.read")
    router.add("POST", "/api/print/materials", create_material, "services.write")
    router.add("PUT", "/api/print/materials/<id>", update_material, "services.write")
    router.add("DELETE", "/api/print/materials/<id>", delete_material, "services.write")
    router.add("POST", "/api/print/calculate", calculate, "services.read")
    router.add("GET", "/api/print/quotes", list_quotes, "services.read")
    router.add("POST", "/api/print/quotes", save_quote, "services.write")
    router.add("GET", "/api/print/quotes/<id>", get_quote, "services.read")
    router.add("DELETE", "/api/print/quotes/<id>", delete_quote, "services.write")


# ---------------------------------------------------------------- input helpers
def _num(body, key, lo, hi, default=None):
    """A number from the request as an exact Decimal in [lo, hi]. Booleans and junk are rejected."""
    value = body.get(key, default)
    if value is None or value == "":
        if default is None:
            raise ApiError(400, "%s is required" % key)
        value = default
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise ApiError(400, "%s must be a number" % key)
    try:
        number = D(str(value).strip())
    except InvalidOperation:
        raise ApiError(400, "%s must be a number" % key)
    if not number.is_finite() or not D(lo) <= number <= D(hi):
        raise ApiError(400, "%s must be between %s and %s" % (key, lo, hi))
    return number


def _flag(body, key, default=False):
    value = body.get(key, default)
    if not isinstance(value, bool):
        raise ApiError(400, "%s must be true or false" % key)
    return value


def _row(db, sql, ident):
    row = db.execute(sql, (ident if isinstance(ident, str) else "",)).fetchone()
    if row is None:
        raise ApiError(404, "Not found")
    return row


def _out(row):
    out = dict(row)
    if "enclosed" in out:
        out["enclosed"] = bool(out["enclosed"])
    return out


# ---------------------------------------------------------------- settings
def _settings(db):
    return dict(db.execute(SETTINGS_SQL).fetchone())


def get_settings(ctx):
    return _settings(ctx.db)


def put_settings(ctx):
    body = ctx.req.json()
    values = {k: float(_num(body, k, lo, hi)) for k, (lo, hi) in SETTING_RANGES.items()}
    with tx(ctx.db):
        ctx.db.execute("UPDATE print_settings SET electricity_rate_kwh=?, labor_rate_design=?, labor_rate_setup=?, "
                       "labor_rate_post=?, markup_pct=?, minimum_charge=?, rush_fee=?, tax_rate=?, default_deposit_pct=?, "
                       "default_waste_pct=?, updated_at=? WHERE id=1",
                       tuple(values[k] for k in SETTING_COLS) + (now_iso(),))
        audit(ctx.db, ctx.user.id, "print.settings", "print_settings", "1", ip=ctx.req.ip)
    return _settings(ctx.db)


# ---------------------------------------------------------------- printers
def _printer_data(body):
    hourly = body.get("hourly_rate")
    return {
        "name": clean_text(body, "name", max_len=80, required=True),
        "model": clean_text(body, "model", max_len=80),
        "enclosed": 1 if _flag(body, "enclosed") else 0,
        "hourly_rate": None if hourly in (None, "") else float(_num(body, "hourly_rate", 0, 1000)),
        "avg_watts": int(_num(body, "avg_watts", 0, 10000, 0)),
        "purchase_price": float(_num(body, "purchase_price", 0, 1000000, 0)),
        "lifetime_hours": int(_num(body, "lifetime_hours", 0, 1000000, 0)),
        "status": body.get("status", "active") if body.get("status", "active") in STATUSES else _bad("status"),
    }


def _bad(field):
    raise ApiError(400, "%s is not valid" % field)


def list_printers(ctx):
    rows = ctx.db.execute(PRINTER_LIST).fetchall()
    rate = _settings(ctx.db)["electricity_rate_kwh"]
    out = []
    for r in rows:
        p = _out(r)
        p["machine_rate"] = str(printcalc.machine_rate(p, rate).quantize(D("0.01")))     # what the calculator will use
        out.append(p)
    return {"printers": out}


def create_printer(ctx):
    data = _printer_data(ctx.req.json())
    pid, ts = new_id(), now_iso()
    try:
        with tx(ctx.db):
            ctx.db.execute("INSERT INTO printers(id, name, model, enclosed, hourly_rate, avg_watts, purchase_price, "
                           "lifetime_hours, status, created_at, updated_at) VALUES(?,?,?,?,?,?,?,?,?,?,?)",
                           (pid, data["name"], data["model"], data["enclosed"], data["hourly_rate"], data["avg_watts"],
                            data["purchase_price"], data["lifetime_hours"], data["status"], ts, ts))
            audit(ctx.db, ctx.user.id, "print.printer_created", "printer", pid, ip=ctx.req.ip)
    except sqlite3.IntegrityError:
        raise ApiError(409, "A printer with that name already exists")
    return 201, _out(_row(ctx.db, PRINTER_ONE, pid))


def update_printer(ctx):
    old = _row(ctx.db, PRINTER_ONE, ctx.params["id"])
    data = _printer_data(ctx.req.json())
    try:
        with tx(ctx.db):
            ctx.db.execute("UPDATE printers SET name=?, model=?, enclosed=?, hourly_rate=?, avg_watts=?, purchase_price=?, "
                           "lifetime_hours=?, status=?, updated_at=? WHERE id=?",
                           (data["name"], data["model"], data["enclosed"], data["hourly_rate"], data["avg_watts"],
                            data["purchase_price"], data["lifetime_hours"], data["status"], now_iso(), old["id"]))
            audit(ctx.db, ctx.user.id, "print.printer_updated", "printer", old["id"], ip=ctx.req.ip)
    except sqlite3.IntegrityError:
        raise ApiError(409, "A printer with that name already exists")
    return _out(_row(ctx.db, PRINTER_ONE, old["id"]))


def delete_printer(ctx):
    old = _row(ctx.db, PRINTER_ONE, ctx.params["id"])
    with tx(ctx.db):                                     # saved quotes keep their own copy, so removing is safe
        ctx.db.execute("DELETE FROM printers WHERE id=?", (old["id"],))
        audit(ctx.db, ctx.user.id, "print.printer_deleted", "printer", old["id"], ip=ctx.req.ip)
    return {"ok": True}


# ---------------------------------------------------------------- materials
def _material_data(body):
    return {
        "name": clean_text(body, "name", max_len=80, required=True),
        "spool_price": float(_num(body, "spool_price", 0, 100000)),
        "spool_weight_g": float(_num(body, "spool_weight_g", "0.001", 100000)),
        "waste_pct": float(_num(body, "waste_pct", 0, 100, 0)),
    }


def _material_out(row):
    m = dict(row)
    m["cost_per_gram"] = str((D(str(m["spool_price"])) / D(str(m["spool_weight_g"]))).quantize(D("0.0001")))   # computed, not stored
    return m


def list_materials(ctx):
    rows = ctx.db.execute(MATERIAL_LIST).fetchall()
    return {"materials": [_material_out(r) for r in rows]}


def create_material(ctx):
    data = _material_data(ctx.req.json())
    mid, ts = new_id(), now_iso()
    try:
        with tx(ctx.db):
            ctx.db.execute("INSERT INTO materials(id, name, spool_price, spool_weight_g, waste_pct, created_at, updated_at) "
                           "VALUES(?,?,?,?,?,?,?)", (mid, data["name"], data["spool_price"], data["spool_weight_g"],
                                                     data["waste_pct"], ts, ts))
            audit(ctx.db, ctx.user.id, "print.material_created", "material", mid, ip=ctx.req.ip)
    except sqlite3.IntegrityError:
        raise ApiError(409, "A material with that name already exists")
    return 201, _material_out(_row(ctx.db, MATERIAL_ONE, mid))


def update_material(ctx):
    old = _row(ctx.db, MATERIAL_ONE, ctx.params["id"])
    data = _material_data(ctx.req.json())
    try:
        with tx(ctx.db):
            ctx.db.execute("UPDATE materials SET name=?, spool_price=?, spool_weight_g=?, waste_pct=?, updated_at=? WHERE id=?",
                           (data["name"], data["spool_price"], data["spool_weight_g"], data["waste_pct"], now_iso(), old["id"]))
            audit(ctx.db, ctx.user.id, "print.material_updated", "material", old["id"], ip=ctx.req.ip)
    except sqlite3.IntegrityError:
        raise ApiError(409, "A material with that name already exists")
    return _material_out(_row(ctx.db, MATERIAL_ONE, old["id"]))


def delete_material(ctx):
    old = _row(ctx.db, MATERIAL_ONE, ctx.params["id"])
    with tx(ctx.db):
        ctx.db.execute("DELETE FROM materials WHERE id=?", (old["id"],))
        audit(ctx.db, ctx.user.id, "print.material_deleted", "material", old["id"], ip=ctx.req.ip)
    return {"ok": True}


# ---------------------------------------------------------------- calculator
def _gather(ctx, body):
    """Validate the calculator inputs and load the material, printer and current rates they refer to."""
    db = ctx.db
    mode = body.get("mode", "full")
    if mode not in ("full", "ballpark"):
        raise ApiError(400, "mode must be full or ballpark")
    ballpark = mode == "ballpark"
    material = _row(db, MATERIAL_ONE, body.get("material_id"))
    printer_id = body.get("printer_id")
    if printer_id:
        printer = _row(db, PRINTER_ONE, printer_id)
    elif ballpark:                                         # a ballpark needs no printer: use the first active one
        printer = db.execute(PRINTER_DEFAULT).fetchone()
    else:
        raise ApiError(400, "Choose a printer")
    hours = _num(body, "hours", 0, 1000, 0)
    minutes = _num(body, "minutes", 0, 59, 0)
    if hours + minutes <= 0:
        raise ApiError(400, "Enter the print time")
    inp = {
        "mode": mode, "ballpark": ballpark, "grams": _num(body, "grams", "0.01", 100000), "hours": hours, "minutes": minutes,
        "quantity": int(_num(body, "quantity", 1, 10000, 1)),
        "setup_min": _num(body, "setup_min", 0, 100000, 0), "post_min": _num(body, "post_min", 0, 100000, 0),
        "design_min": _num(body, "design_min", 0, 100000, 0), "rush": _flag(body, "rush"),
        "shipping": _num(body, "shipping", 0, 100000, 0),
    }
    if ballpark:                                           # ballpark = material, grams and hours only
        inp.update({"quantity": 1, "setup_min": D(0), "post_min": D(0), "design_min": D(0), "rush": False, "shipping": D(0)})
    return inp, _settings(db), dict(material), (dict(printer) if printer else None)


def _inputs_json(inp, material, printer):
    out = {k: (str(v) if isinstance(v, D) else v) for k, v in inp.items()}
    out["material_id"], out["printer_id"] = material["id"], printer["id"] if printer else None
    return out


def calculate(ctx):
    inp, settings, material, printer = _gather(ctx, ctx.req.json())
    result = printcalc.calculate(inp, settings, material, printer)
    return {"result": printcalc.to_json(result), "material": material["name"], "printer": printer["name"] if printer else None}


def save_quote(ctx):
    """Store a locked copy: the inputs, the material and printer as they are NOW, the rates used and the full breakdown."""
    body = ctx.req.json()
    customer = clean_text(body, "customer_name", max_len=120)
    description = clean_text(body, "description", max_len=500)
    inp, settings, material, printer = _gather(ctx, body)
    result = printcalc.calculate(inp, settings, material, printer)
    snapshot = {"version": 1, "inputs": _inputs_json(inp, material, printer), "material": material, "printer": printer,
                "settings": settings, "result": printcalc.to_json(result)}
    qid, ts = new_id(), now_iso()
    with tx(ctx.db):
        ctx.db.execute("INSERT INTO print_quotes(id, created_at, created_by, customer_name, description, mode, quantity, "
                       "total_cents, snapshot) VALUES(?,?,?,?,?,?,?,?,?)",
                       (qid, ts, ctx.user.id, customer, description, inp["mode"], inp["quantity"],
                        printcalc.cents(result["total"]), json.dumps(snapshot, sort_keys=True)))
        audit(ctx.db, ctx.user.id, "print.quote_saved", "print_quote", qid, {"total_cents": printcalc.cents(result["total"])}, ctx.req.ip)
    return 201, _quote(ctx.db, qid)


# ---------------------------------------------------------------- saved quotes
QUOTE_SQL = ("SELECT q.id, q.created_at, q.customer_name, q.description, q.mode, q.quantity, q.total_cents, q.snapshot, "
             "u.name AS created_by_name FROM print_quotes q LEFT JOIN users u ON u.id = q.created_by WHERE q.id = ?")


def _quote(db, qid):
    row = _row(db, QUOTE_SQL, qid)
    out = dict(row)
    out["snapshot"] = json.loads(out["snapshot"])
    return out


def list_quotes(ctx):
    limit = ctx.req.query_int("limit", 50, 1, 200)
    offset = ctx.req.query_int("offset", 0, 0, 1000000)
    rows = ctx.db.execute(
        "SELECT q.id, q.created_at, q.customer_name, q.description, q.mode, q.quantity, q.total_cents, u.name AS created_by_name "
        "FROM print_quotes q LEFT JOIN users u ON u.id = q.created_by ORDER BY q.created_at DESC, q.id LIMIT ? OFFSET ?",
        (limit, offset)).fetchall()
    total = ctx.db.execute("SELECT COUNT(*) FROM print_quotes").fetchone()[0]
    return {"quotes": [dict(r) for r in rows], "total": total}


def get_quote(ctx):
    return _quote(ctx.db, ctx.params["id"])


def delete_quote(ctx):
    old = _row(ctx.db, QUOTE_SQL, ctx.params["id"])
    with tx(ctx.db):
        ctx.db.execute("DELETE FROM print_quotes WHERE id=?", (old["id"],))
        audit(ctx.db, ctx.user.id, "print.quote_deleted", "print_quote", old["id"], ip=ctx.req.ip)
    return {"ok": True}
