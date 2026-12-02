CREATE TABLE rider_feedback (
    run_id bigint NOT NULL,
    stop_code text NOT NULL,
    verdict text NOT NULL CHECK (verdict IN ('helpful', 'skipped')),
    observed_at timestamptz NOT NULL,
    note text NOT NULL,
    PRIMARY KEY (run_id, stop_code),
    FOREIGN KEY (run_id, stop_code) REFERENCES stop_suggestions(run_id, stop_code)
);
CREATE INDEX rider_feedback_observed_at ON rider_feedback(observed_at);
