-- Phase 2: market data, data quality, regimes, point-in-time listings.

CREATE TABLE IF NOT EXISTS market_snapshots (
    ts          timestamptz NOT NULL,
    pair        text        NOT NULL,
    source      text        NOT NULL,               -- 'kraken' | 'coinbase'
    bid         numeric     NOT NULL,
    ask         numeric     NOT NULL,
    last        numeric     NOT NULL,
    volume_24h_usd numeric  NOT NULL,
    PRIMARY KEY (pair, source, ts)
);
CREATE INDEX IF NOT EXISTS market_snapshots_ts ON market_snapshots (ts);

CREATE TABLE IF NOT EXISTS data_quality_events (
    id      bigserial PRIMARY KEY,
    ts      timestamptz NOT NULL DEFAULT now(),
    pair    text NOT NULL,
    flags   text[] NOT NULL,
    detail  jsonb NOT NULL DEFAULT '{}',
    cleared_at timestamptz
);

CREATE TABLE IF NOT EXISTS regimes (
    day         date NOT NULL,
    pair        text NOT NULL,
    version     text NOT NULL,
    label       text NOT NULL,
    high_vol    boolean NOT NULL,
    close       numeric NOT NULL,
    ema         numeric,
    ema_slope   numeric,
    vol_30d     numeric,
    vol_pctl    numeric,
    PRIMARY KEY (day, pair, version)
);

-- Point-in-time exchange listings (recorded daily from now on, so future backtests know what was tradable when).
CREATE TABLE IF NOT EXISTS asset_listings (
    exchange    text NOT NULL,                       -- 'kraken' | 'coinbase'
    symbol      text NOT NULL,                       -- exchange's own symbol
    base        text,
    quote       text,
    status      text NOT NULL,
    ordermin    numeric,
    costmin     numeric,
    first_seen  date NOT NULL,
    last_seen   date NOT NULL,
    PRIMARY KEY (exchange, symbol)
);
