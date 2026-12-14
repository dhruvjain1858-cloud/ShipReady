-- ExportOps Intelligence schema. Amounts are in USD. Safe to re-run: drops and recreates.

DROP TABLE IF EXISTS risk_snapshot, material_issues, order_stage_log, order_lines, orders,
                     products, buyers, stages, app_meta CASCADE;

-- Reference date for the demo data, so the demo and the tests always see the same "today".
CREATE TABLE app_meta (key text PRIMARY KEY, value text NOT NULL);

CREATE TABLE stages (
    code        text PRIMARY KEY,
    name        text NOT NULL,
    seq         int  NOT NULL UNIQUE,
    normal_days int  NOT NULL CHECK (normal_days > 0)   -- working days the stage usually takes
);

CREATE TABLE buyers (
    id      serial PRIMARY KEY,
    name    text NOT NULL UNIQUE,
    country text NOT NULL,
    port    text NOT NULL            -- usual destination port
);

CREATE TABLE products (
    sku           text PRIMARY KEY,
    name          text NOT NULL,
    category      text NOT NULL,
    cbm_per_unit  numeric(8,4)  NOT NULL CHECK (cbm_per_unit > 0),   -- packed volume, cubic metres
    material_cost numeric(10,2) NOT NULL CHECK (material_cost >= 0),
    labour_cost   numeric(10,2) NOT NULL CHECK (labour_cost >= 0)
);

CREATE TABLE orders (
    id               text PRIMARY KEY,
    buyer_id         int  NOT NULL REFERENCES buyers (id),
    order_date       date NOT NULL,
    ship_by          date NOT NULL,           -- vessel cut-off: goods must leave the factory by this date
    destination_port text NOT NULL,
    freight_cost     numeric(10,2) NOT NULL DEFAULT 0 CHECK (freight_cost >= 0),
    status           text NOT NULL DEFAULT 'in_production'
                     CHECK (status IN ('in_production', 'ready', 'shipped')),
    shipped_on       date,
    CHECK (ship_by > order_date),
    CHECK ((status = 'shipped') = (shipped_on IS NOT NULL))
);

CREATE TABLE order_lines (
    order_id   text NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    sku        text NOT NULL REFERENCES products (sku),
    qty        int  NOT NULL CHECK (qty > 0),
    unit_price numeric(10,2) NOT NULL CHECK (unit_price > 0),
    PRIMARY KEY (order_id, sku)
);

-- One row per stage an order has entered. completed_on IS NULL = the order's current stage.
CREATE TABLE order_stage_log (
    order_id     text NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    stage_code   text NOT NULL REFERENCES stages (code),
    started_on   date NOT NULL,
    completed_on date,
    qc_passed    boolean,                     -- only for the QC stage
    PRIMARY KEY (order_id, stage_code),
    CHECK (completed_on IS NULL OR completed_on >= started_on)
);
-- At most one open stage per order.
CREATE UNIQUE INDEX one_open_stage ON order_stage_log (order_id) WHERE completed_on IS NULL;

CREATE TABLE material_issues (
    id          serial PRIMARY KEY,
    order_id    text NOT NULL REFERENCES orders (id) ON DELETE CASCADE,
    description text NOT NULL,
    raised_on   date NOT NULL,
    resolved_on date
);

-- Risk results written by the risk engine after every change, so reports and the copilot can query them.
CREATE TABLE risk_snapshot (
    order_id   text PRIMARY KEY REFERENCES orders (id) ON DELETE CASCADE,
    level      text NOT NULL CHECK (level IN ('high', 'medium', 'low')),
    slack_days int,                            -- working days to spare before ship_by (negative = late)
    reasons    text NOT NULL,                  -- human-readable, one reason per line
    as_of      date NOT NULL
);

INSERT INTO stages VALUES
    ('cutting',   'Cutting',   1, 3),
    ('carving',   'Carving',   2, 5),
    ('polishing', 'Polishing', 3, 4),
    ('finishing', 'Finishing', 4, 3),
    ('qc',        'QC',        5, 1),
    ('packing',   'Packing',   6, 2);

-- Read-only role for the AI copilot: a second safety layer under the SQL guard.
-- Some hosted databases don't let the app user create roles; setup still succeeds there,
-- and the copilot reports that it is unavailable instead of running without this layer.
DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'copilot_ro') THEN
    CREATE ROLE copilot_ro NOLOGIN;
  END IF;
  EXECUTE 'GRANT USAGE ON SCHEMA public TO copilot_ro';
  EXECUTE 'GRANT SELECT ON stages, buyers, products, orders, order_lines, order_stage_log,
                         material_issues, risk_snapshot TO copilot_ro';
EXCEPTION WHEN insufficient_privilege THEN
  RAISE NOTICE 'copilot_ro role not set up: %', SQLERRM;
END $$;

-- Log of AI calls (agent and SQL copilot). Not dropped above: it survives demo resets.
CREATE TABLE IF NOT EXISTS ai_traces (
    id            bigserial PRIMARY KEY,
    at            timestamptz NOT NULL DEFAULT now(),
    kind          text NOT NULL,
    question      text NOT NULL,
    outcome       text NOT NULL,
    answer        text,
    error         text,
    steps         jsonb NOT NULL DEFAULT '[]',
    model         text,
    llm_calls     int NOT NULL DEFAULT 0,
    input_tokens  int NOT NULL DEFAULT 0,
    output_tokens int NOT NULL DEFAULT 0,
    latency_ms    int NOT NULL DEFAULT 0
);
