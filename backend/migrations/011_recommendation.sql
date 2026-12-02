CREATE TABLE rider_profiles (
    code text PRIMARY KEY,
    label text NOT NULL,
    water_weight smallint NOT NULL CHECK (water_weight BETWEEN 0 AND 10),
    repair_weight smallint NOT NULL CHECK (repair_weight BETWEEN 0 AND 10),
    food_weight smallint NOT NULL CHECK (food_weight BETWEEN 0 AND 10),
    max_detour_km double precision NOT NULL CHECK (max_detour_km > 0)
);
CREATE TABLE recommendation_runs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    profile_code text NOT NULL REFERENCES rider_profiles(code),
    route_code text NOT NULL REFERENCES ride_routes(code),
    departure_at timestamptz NOT NULL,
    max_detour_km double precision NOT NULL CHECK (max_detour_km > 0),
    eligible_count integer NOT NULL CHECK (eligible_count >= 0),
    created_at timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX recommendation_runs_profile ON recommendation_runs(profile_code, id DESC);
CREATE TABLE stop_suggestions (
    run_id bigint NOT NULL REFERENCES recommendation_runs(id),
    stop_code text NOT NULL REFERENCES supply_stops(code),
    rank smallint NOT NULL CHECK (rank > 0),
    eta timestamptz NOT NULL,
    detour_km double precision NOT NULL CHECK (detour_km >= 0),
    score double precision NOT NULL,
    baseline double precision NOT NULL,
    feedback_boost double precision NOT NULL,
    PRIMARY KEY (run_id, stop_code),
    UNIQUE (run_id, rank)
);
