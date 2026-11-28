-- Platform database: risk state, audit trail, approvals, research memory, AI cost ledger.
-- Freqtrade keeps its own per-bot trade database; this schema references trades by (bot, trade_id).

CREATE TABLE IF NOT EXISTS equity_snapshots (
    bot        text        NOT NULL,
    ts         timestamptz NOT NULL DEFAULT now(),
    equity     numeric     NOT NULL,
    open_value numeric     NOT NULL DEFAULT 0,
    source     text        NOT NULL,              -- 'paper-api' | 'exchange'
    PRIMARY KEY (bot, ts)
);

CREATE TABLE IF NOT EXISTS risk_state (
    bot         text PRIMARY KEY,
    mode        text        NOT NULL,
    reason      text        NOT NULL,
    since       timestamptz NOT NULL DEFAULT now(),
    reset_at    timestamptz,                       -- last owner-approved resume (baseline reset)
    actions_done jsonb      NOT NULL DEFAULT '[]', -- one-time actions already executed for this event
    updated_at  timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS risk_events (
    id          bigserial PRIMARY KEY,
    ts          timestamptz NOT NULL DEFAULT now(),
    bot         text        NOT NULL,
    enforcement text        NOT NULL,              -- 'enforce' | 'monitor'
    from_mode   text,
    to_mode     text        NOT NULL,
    reason      text        NOT NULL,
    metrics     jsonb       NOT NULL,
    actions     jsonb       NOT NULL DEFAULT '[]'
);

-- Owner approvals (verified with an authenticator code). Append-only.
CREATE TABLE IF NOT EXISTS approvals (
    id          bigserial PRIMARY KEY,
    ts          timestamptz NOT NULL DEFAULT now(),
    kind        text        NOT NULL,              -- 'risk_limits' | 'resume' | 'proposal' | ...
    subject     text        NOT NULL,              -- e.g. limits sha256, bot name, proposal id
    note        text,
    verified_by text        NOT NULL               -- 'totp'
);

-- Append-only audit log of every consequential action, human or automated.
CREATE TABLE IF NOT EXISTS audit_log (
    id     bigserial PRIMARY KEY,
    ts     timestamptz NOT NULL DEFAULT now(),
    actor  text        NOT NULL,                   -- 'risk-supervisor' | 'owner' | 'agent:research' ...
    action text        NOT NULL,
    detail jsonb       NOT NULL DEFAULT '{}'
);

-- Research memory
CREATE TABLE IF NOT EXISTS journal (
    id            bigserial PRIMARY KEY,
    ts            timestamptz NOT NULL DEFAULT now(),
    kind          text NOT NULL,                   -- 'hypothesis' | 'finding' | 'experiment' | 'rejected' | 'approved_change' | 'observation'
    title         text NOT NULL,
    body          text NOT NULL,
    strategy      text,
    tags          text[] NOT NULL DEFAULT '{}',
    reconsider_if text,                            -- for rejected ideas: what new evidence would justify a retest
    author        text NOT NULL                    -- 'owner' | 'claude-code' | 'agent:research' ...
);

CREATE TABLE IF NOT EXISTS experiments (
    id           bigserial PRIMARY KEY,
    ts           timestamptz NOT NULL DEFAULT now(),
    family       text NOT NULL,
    strategy     text NOT NULL,
    version      text NOT NULL,
    spec_sha256  text NOT NULL,
    data_split   text NOT NULL,                    -- 'development' | 'validation' | 'holdout'
    params       jsonb NOT NULL DEFAULT '{}',
    cost_multiplier numeric NOT NULL DEFAULT 1,
    results      jsonb,
    requested_by text NOT NULL
);

CREATE TABLE IF NOT EXISTS strategy_versions (
    strategy     text NOT NULL,
    version      text NOT NULL,
    git_commit   text NOT NULL,
    spec_sha256  text,
    status       text NOT NULL,                    -- 'research' | 'challenger' | 'champion' | 'retired' | 'reference'
    created_at   timestamptz NOT NULL DEFAULT now(),
    PRIMARY KEY (strategy, version)
);

CREATE TABLE IF NOT EXISTS proposals (
    id          bigserial PRIMARY KEY,
    ts          timestamptz NOT NULL DEFAULT now(),
    author      text NOT NULL,
    title       text NOT NULL,
    body        text NOT NULL,
    evidence    jsonb NOT NULL DEFAULT '{}',
    status      text NOT NULL DEFAULT 'open'       -- 'open' | 'approved' | 'rejected' | 'implemented'
);

CREATE TABLE IF NOT EXISTS ai_costs (
    id            bigserial PRIMARY KEY,
    ts            timestamptz NOT NULL DEFAULT now(),
    task          text NOT NULL,
    model         text NOT NULL,
    input_tokens  integer NOT NULL DEFAULT 0,
    output_tokens integer NOT NULL DEFAULT 0,
    cache_read_tokens integer NOT NULL DEFAULT 0,
    usd           numeric NOT NULL DEFAULT 0
);

-- Enforce append-only on audit and approval records.
CREATE OR REPLACE FUNCTION forbid_change() RETURNS trigger AS $$
BEGIN
    RAISE EXCEPTION '% is append-only', TG_TABLE_NAME;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS audit_log_append_only ON audit_log;
CREATE TRIGGER audit_log_append_only BEFORE UPDATE OR DELETE ON audit_log
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
DROP TRIGGER IF EXISTS approvals_append_only ON approvals;
CREATE TRIGGER approvals_append_only BEFORE UPDATE OR DELETE ON approvals
    FOR EACH ROW EXECUTE FUNCTION forbid_change();
