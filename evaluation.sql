-- Separate SQLite FILE. Only the offline adjudicator can open it.
PRAGMA foreign_keys=ON;
BEGIN IMMEDIATE;
CREATE TABLE verdicts (
    experiment_id TEXT NOT NULL,
    run_id TEXT NOT NULL,
    ordinal INTEGER NOT NULL CHECK(ordinal IN (1,2)),
    output_sha256 TEXT NOT NULL,
    suite_sha256 TEXT NOT NULL,
    passed INTEGER CHECK(passed IN (0,1)),
    reason TEXT NOT NULL,
    PRIMARY KEY(experiment_id,run_id,ordinal,suite_sha256)
) STRICT;
CREATE TABLE measurements (
    experiment_id TEXT NOT NULL,
    policy_id TEXT NOT NULL,
    stratum TEXT NOT NULL,
    metric TEXT NOT NULL,
    numerator REAL NOT NULL,
    denominator INTEGER NOT NULL CHECK(denominator>=0),
    estimate REAL,
    ci_low REAL,
    ci_high REAL,
    PRIMARY KEY(experiment_id,policy_id,stratum,metric),
    CHECK(denominator>0 OR estimate IS NULL)
) STRICT;
PRAGMA user_version=1;
COMMIT;
