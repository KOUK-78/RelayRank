-- RelayRank v1. Apply to a new, private SQLite database. Repeat PRAGMAs per connection.
PRAGMA foreign_keys = ON;
PRAGMA journal_mode = WAL;
PRAGMA busy_timeout = 5000;
BEGIN IMMEDIATE;

CREATE TABLE models (
    model_id TEXT PRIMARY KEY,
    tag TEXT NOT NULL,
    digest TEXT NOT NULL,
    options_json TEXT NOT NULL CHECK(json_valid(options_json)),
    enabled INTEGER NOT NULL DEFAULT 1 CHECK(enabled IN (0,1)),
    UNIQUE(tag,digest,options_json)
) STRICT;

CREATE TABLE policies (
    policy_id TEXT PRIMARY KEY,
    backend TEXT NOT NULL CHECK(backend IN ('fixed','cascade','rpc','adaptive')),
    config_json TEXT NOT NULL CHECK(json_valid(config_json)),
    artifact_sha256 TEXT,
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
) STRICT;

CREATE TABLE policy_models (
    policy_id TEXT NOT NULL REFERENCES policies,
    model_id TEXT NOT NULL REFERENCES models,
    position INTEGER NOT NULL CHECK(position>=0),
    PRIMARY KEY(policy_id,model_id),
    UNIQUE(policy_id,position)
) STRICT;

-- Catalog references resolve only through the versioned, local task manifest.
CREATE TABLE tasks (
    task_id TEXT PRIMARY KEY,
    kind TEXT NOT NULL CHECK(kind IN ('sql','python')),
    family TEXT NOT NULL,
    split TEXT NOT NULL CHECK(split IN ('train','calibration','test','demo')),
    bundle_sha256 TEXT NOT NULL,
    public_check_id TEXT NOT NULL
) STRICT;

CREATE TABLE experiments (
    experiment_id TEXT PRIMARY KEY,
    protocol_json TEXT NOT NULL CHECK(json_valid(protocol_json)),
    seed INTEGER NOT NULL,
    manifest_sha256 TEXT NOT NULL,
    started_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    finished_at TEXT
) STRICT;

CREATE TABLE runs (
    run_id TEXT PRIMARY KEY,
    idempotency_key TEXT NOT NULL UNIQUE,
    request_hash TEXT NOT NULL,
    task_id TEXT NOT NULL REFERENCES tasks,
    policy_id TEXT NOT NULL REFERENCES policies,
    experiment_id TEXT REFERENCES experiments,
    budget_ms INTEGER NOT NULL CHECK(budget_ms BETWEEN 100 AND 300000),
    max_calls INTEGER NOT NULL CHECK(max_calls BETWEEN 1 AND 2),
    state TEXT NOT NULL CHECK(state IN
        ('queued','running','accepted','abstained','blocked','failed','cancelled','interrupted')),
    cancel_requested INTEGER NOT NULL DEFAULT 0 CHECK(cancel_requested IN (0,1)),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    deadline_utc TEXT NOT NULL,
    ended_at TEXT,
    wall_ms REAL CHECK(wall_ms>=0),
    reason TEXT,
    answer TEXT,
    UNIQUE(run_id,policy_id),
    CHECK(state='accepted' OR answer IS NULL),
    CHECK(state<>'accepted' OR (answer IS NOT NULL AND length(answer)>0))
) STRICT;
CREATE INDEX runs_queue ON runs(state,created_at,run_id);
CREATE INDEX runs_experiment ON runs(experiment_id,task_id);

-- Each point precedes the generation it controls. Only observable features go here.
CREATE TABLE decisions (
    decision_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE,
    step INTEGER NOT NULL CHECK(step BETWEEN 0 AND 4),
    features_json TEXT NOT NULL CHECK(json_valid(features_json)),
    resident_model TEXT REFERENCES models,
    action TEXT NOT NULL CHECK(action IN
        ('generate','verify_more','repair','switch','accept','abstain','block')),
    scores_json TEXT NOT NULL CHECK(json_valid(scores_json)),
    remaining_ms REAL NOT NULL CHECK(remaining_ms>=0),
    reason TEXT NOT NULL,
    UNIQUE(run_id,step),
    UNIQUE(run_id,decision_id)
) STRICT;

CREATE TABLE attempts (
    attempt_id TEXT PRIMARY KEY,
    run_id TEXT NOT NULL,
    policy_id TEXT NOT NULL,
    decision_id TEXT NOT NULL UNIQUE,
    model_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal IN (1,2)),
    status TEXT NOT NULL CHECK(status IN ('pending','complete','error','timeout','interrupted')),
    output_sha256 TEXT,
    output_tokens INTEGER CHECK(output_tokens>=0),
    wall_ms REAL CHECK(wall_ms>=0),
    load_ms REAL CHECK(load_ms>=0),
    decode_ms REAL CHECK(decode_ms>=0),
    FOREIGN KEY(run_id,policy_id) REFERENCES runs(run_id,policy_id) ON DELETE CASCADE,
    FOREIGN KEY(run_id,decision_id) REFERENCES decisions(run_id,decision_id) ON DELETE CASCADE,
    FOREIGN KEY(policy_id,model_id) REFERENCES policy_models(policy_id,model_id),
    UNIQUE(run_id,ordinal)
) STRICT;

CREATE TABLE checks (
    attempt_id TEXT NOT NULL REFERENCES attempts ON DELETE CASCADE,
    check_id TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK(verdict IN ('pass','fail','unknown','error')),
    diagnostic_code TEXT NOT NULL,
    elapsed_ms REAL NOT NULL CHECK(elapsed_ms>=0),
    PRIMARY KEY(attempt_id,check_id)
) STRICT;

-- Offline only. A logged comparison can reuse one primary run in multiple pairs.
CREATE TABLE comparisons (
    experiment_id TEXT NOT NULL REFERENCES experiments,
    context_id TEXT NOT NULL,
    arm_a TEXT NOT NULL,
    arm_b TEXT NOT NULL,
    run_a TEXT NOT NULL REFERENCES runs ON DELETE CASCADE,
    run_b TEXT NOT NULL REFERENCES runs ON DELETE CASCADE,
    inclusion_p REAL NOT NULL CHECK(inclusion_p>0 AND inclusion_p<=1),
    label TEXT NOT NULL CHECK(label IN ('a','b','tie','unscored')),
    audit_ms REAL NOT NULL CHECK(audit_ms>=0),
    PRIMARY KEY(experiment_id,context_id,arm_a,arm_b),
    CHECK(arm_a<arm_b AND run_a<>run_b)
) STRICT;

-- Human feedback can disagree with official adjudication. Keep the two distinct.
CREATE TABLE feedback (
    run_id TEXT NOT NULL REFERENCES runs ON DELETE CASCADE,
    feedback_id TEXT NOT NULL,
    verdict TEXT NOT NULL CHECK(verdict IN ('useful','incorrect','uncertain')),
    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(run_id,feedback_id)
) STRICT;
PRAGMA user_version = 1;
COMMIT;
