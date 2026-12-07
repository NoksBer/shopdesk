"""Print Pricing math. Pure functions (no database, no I/O) so the numbers can be tested on their own.

All arithmetic uses Decimal. Every money line is rounded to whole cents (half up) as it is produced, and the later lines
add up the ROUNDED lines, so what is shown always adds up.

  material  = grams x cost_per_gram x (1 + waste_pct/100)                (per piece, then x quantity)
  rate      = printer hourly_rate override if set, else avg_watts/1000 x electricity_rate + purchase_price/lifetime_hours
  machine   = print hours x rate                                         (per piece, then x quantity)
  labor     = setup minutes x setup rate (once per job, spread over the quantity)
            + post-processing minutes x post rate (per piece)
            + design minutes x design rate (once per job)
  subtotal  = material + machine + labor                                 ("cost")
  price     = max(subtotal x (1 + markup_pct/100), minimum_charge)
  rush fee, shipping, tax and deposit are separate lines:
  tax       = (price + rush fee) x tax_rate/100       (shipping is passed through: not marked up, not taxed)
  total     = price + rush fee + shipping + tax
  profit    = price + rush fee - subtotal             (tax and shipping are not income)
"""
from decimal import ROUND_HALF_UP, Decimal

D = Decimal
CENT = D("0.01")


def money(value):
    """Round to cents, half up."""
    return (value if isinstance(value, D) else D(str(value))).quantize(CENT, rounding=ROUND_HALF_UP)


def cents(value):
    return int(money(value) * 100)


def dec(value):
    """Exact Decimal from a stored float / int / str (floats go through their shortest repr, so 0.45 stays 0.45)."""
    return D(str(value))


def machine_rate(printer, electricity_rate_kwh):
    """Dollars per print hour for a printer (a dict with hourly_rate, avg_watts, purchase_price, lifetime_hours)."""
    if printer is None:
        return D(0)
    if printer.get("hourly_rate") not in (None, "") and dec(printer["hourly_rate"]) > 0:
        return dec(printer["hourly_rate"])                      # the override wins
    power = dec(printer["avg_watts"]) / 1000 * dec(electricity_rate_kwh)
    wear = dec(printer["purchase_price"]) / dec(printer["lifetime_hours"]) if dec(printer["lifetime_hours"]) > 0 else D(0)
    return power + wear


def calculate(inp, settings, material, printer):
    """inp: grams, hours, minutes, quantity, setup_min, post_min, design_min, rush (bool), shipping, ballpark (bool).
    settings: a print_settings row as a dict. material / printer: dicts. Returns a dict of Decimals (dollars) and
    integers; see the keys below. The same function prices a live preview and a saved quote."""
    qty = int(inp.get("quantity", 1))
    ballpark = bool(inp.get("ballpark"))
    grams = dec(inp["grams"])
    hours_each = dec(inp["hours"]) + dec(inp.get("minutes", 0)) / 60
    setup_min = D(0) if ballpark else dec(inp.get("setup_min", 0))
    post_min = D(0) if ballpark else dec(inp.get("post_min", 0))
    design_min = D(0) if ballpark else dec(inp.get("design_min", 0))
    rush = bool(inp.get("rush")) and not ballpark
    shipping = D(0) if ballpark else money(inp.get("shipping", 0))

    cost_per_gram = dec(material["spool_price"]) / dec(material["spool_weight_g"])
    material_cost = money(grams * cost_per_gram * (1 + dec(material["waste_pct"]) / 100) * qty)
    rate = machine_rate(printer, settings["electricity_rate_kwh"])
    total_hours = hours_each * qty
    machine_cost = money(total_hours * rate)
    setup_cost = money(setup_min / 60 * dec(settings["labor_rate_setup"]))              # once per job
    post_cost = money(post_min / 60 * dec(settings["labor_rate_post"]) * qty)           # every piece
    design_cost = money(design_min / 60 * dec(settings["labor_rate_design"]))           # once per job
    labor_cost = setup_cost + post_cost + design_cost
    subtotal = material_cost + machine_cost + labor_cost

    marked_up = money(subtotal * (1 + dec(settings["markup_pct"]) / 100))
    minimum = money(settings["minimum_charge"])
    price = max(marked_up, minimum)
    rush_fee = money(settings["rush_fee"]) if rush else D(0)
    taxable = price + rush_fee
    tax = money(taxable * dec(settings["tax_rate"]) / 100)
    total = price + rush_fee + shipping + tax
    deposit = money(total * dec(settings["default_deposit_pct"]) / 100)

    revenue = price + rush_fee
    profit = revenue - subtotal
    margin_pct = (profit / revenue * 100).quantize(D("0.1"), rounding=ROUND_HALF_UP) if revenue > 0 else D(0)
    per_hour = money(profit / total_hours) if total_hours > 0 else None
    each = lambda v: money(v / qty)                                                       # noqa: E731

    return {
        "quantity": qty, "ballpark": ballpark, "total_print_hours": total_hours.quantize(D("0.01")),
        "cost_per_gram": cost_per_gram.quantize(D("0.0001")), "machine_rate": money(rate),
        "material": material_cost, "machine": machine_cost, "setup": setup_cost, "post_processing": post_cost,
        "design": design_cost, "labor": labor_cost, "subtotal": subtotal, "marked_up": marked_up,
        "minimum_applied": minimum > marked_up, "price": price, "rush_fee": rush_fee, "shipping": shipping,
        "tax": tax, "total": total, "deposit": deposit, "cost": subtotal, "profit": profit,
        "margin_pct": margin_pct, "profit_per_hour": per_hour,
        "per_piece": {"cost": each(subtotal), "price": each(price), "profit": each(profit),
                      "total": each(total), "profit_per_hour": per_hour},     # profit per print hour is the same either way
    }


def to_json(result):
    """Decimals -> strings with 2 decimals (money) so the browser and stored snapshots never see float rounding."""
    def one(v):
        if isinstance(v, Decimal):
            return str(v)
        if isinstance(v, dict):
            return {k: one(x) for k, x in v.items()}
        return v
    return one(result)
