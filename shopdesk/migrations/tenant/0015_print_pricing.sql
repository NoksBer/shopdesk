-- Print Pricing calculator: printers, materials, rates and saved quotes. Additive only (new tables and their starter rows).
-- Money and rates are dollars (REAL) because rates such as electricity per kWh are fractions of a cent; the calculator
-- works with exact decimals and rounds each line to cents.

CREATE TABLE printers(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  model TEXT NOT NULL DEFAULT '',
  enclosed INTEGER NOT NULL DEFAULT 0,
  hourly_rate REAL,                                   -- optional override of the computed machine rate ($/hour)
  avg_watts INTEGER NOT NULL DEFAULT 0 CHECK(avg_watts >= 0),
  purchase_price REAL NOT NULL DEFAULT 0 CHECK(purchase_price >= 0),
  lifetime_hours INTEGER NOT NULL DEFAULT 0 CHECK(lifetime_hours >= 0),
  status TEXT NOT NULL DEFAULT 'active' CHECK(status IN ('active','maintenance','retired')),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_printers_name ON printers(name COLLATE NOCASE);

CREATE TABLE materials(
  id TEXT PRIMARY KEY,
  name TEXT NOT NULL,
  spool_price REAL NOT NULL CHECK(spool_price >= 0),
  spool_weight_g REAL NOT NULL CHECK(spool_weight_g > 0),
  waste_pct REAL NOT NULL DEFAULT 0 CHECK(waste_pct >= 0),
  created_at TEXT NOT NULL,
  updated_at TEXT NOT NULL
);
CREATE UNIQUE INDEX idx_materials_name ON materials(name COLLATE NOCASE);

CREATE TABLE print_settings(
  id INTEGER PRIMARY KEY CHECK(id = 1),
  electricity_rate_kwh REAL NOT NULL DEFAULT 0.15,
  labor_rate_design REAL NOT NULL DEFAULT 25,         -- $/hour
  labor_rate_setup REAL NOT NULL DEFAULT 20,
  labor_rate_post REAL NOT NULL DEFAULT 20,
  markup_pct REAL NOT NULL DEFAULT 40,
  minimum_charge REAL NOT NULL DEFAULT 10,
  rush_fee REAL NOT NULL DEFAULT 10,
  tax_rate REAL NOT NULL DEFAULT 0,                   -- percent
  default_deposit_pct REAL NOT NULL DEFAULT 50,
  default_waste_pct REAL NOT NULL DEFAULT 8,          -- starting waste for a new material
  updated_at TEXT NOT NULL
);

-- A saved quote is a frozen copy: every input, rate and result is stored in `snapshot`, so editing settings, printers or
-- materials later never changes it. The database refuses any UPDATE of a quote (it can only be deleted).
CREATE TABLE print_quotes(
  id TEXT PRIMARY KEY,
  created_at TEXT NOT NULL,
  created_by TEXT REFERENCES users(id),
  customer_name TEXT NOT NULL DEFAULT '',
  description TEXT NOT NULL DEFAULT '',
  mode TEXT NOT NULL,
  quantity INTEGER NOT NULL,
  total_cents INTEGER NOT NULL,
  snapshot TEXT NOT NULL
);
CREATE INDEX idx_print_quotes_created ON print_quotes(created_at);
CREATE TRIGGER print_quotes_no_update BEFORE UPDATE ON print_quotes
BEGIN SELECT RAISE(ABORT, 'saved quotes are locked'); END;

-- Starter rows (placeholder prices: edit them on the Print Pricing page).
INSERT INTO print_settings(id, updated_at) VALUES(1, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

INSERT INTO printers(id, name, model, enclosed, hourly_rate, avg_watts, purchase_price, lifetime_hours, status, created_at, updated_at)
VALUES(lower(hex(randomblob(8))), 'Kiln', 'Elegoo Centauri 2', 0, NULL, 150, 300, 5000, 'active',
       strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));

INSERT INTO materials(id, name, spool_price, spool_weight_g, waste_pct, created_at, updated_at) VALUES
  (lower(hex(randomblob(8))), 'PLA', 20, 1000, 5, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  (lower(hex(randomblob(8))), 'PETG', 22, 1000, 8, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  (lower(hex(randomblob(8))), 'ABS/ASA', 25, 1000, 10, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
  (lower(hex(randomblob(8))), 'TPU', 30, 1000, 10, strftime('%Y-%m-%dT%H:%M:%SZ', 'now'), strftime('%Y-%m-%dT%H:%M:%SZ', 'now'));
