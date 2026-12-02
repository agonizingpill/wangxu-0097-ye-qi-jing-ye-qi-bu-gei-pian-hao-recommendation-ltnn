CREATE TABLE ride_routes (
    code text PRIMARY KEY,
    label text NOT NULL,
    town text NOT NULL,
    speed_kph double precision NOT NULL CHECK (speed_kph > 0)
);
CREATE TABLE ride_waypoints (
    route_code text NOT NULL REFERENCES ride_routes(code),
    sequence smallint NOT NULL CHECK (sequence >= 0),
    label text NOT NULL,
    east_km double precision NOT NULL,
    north_km double precision NOT NULL,
    PRIMARY KEY (route_code, sequence)
);
CREATE TABLE supply_stops (
    code text PRIMARY KEY,
    label text NOT NULL,
    category text NOT NULL CHECK (category IN ('water', 'repair', 'food')),
    east_km double precision NOT NULL,
    north_km double precision NOT NULL,
    opens_minute smallint NOT NULL CHECK (opens_minute BETWEEN 0 AND 1439),
    closes_minute smallint NOT NULL CHECK (closes_minute BETWEEN 0 AND 1439),
    status text NOT NULL CHECK (status IN ('open_listed', 'suspended')),
    schedule_note text NOT NULL,
    CHECK (opens_minute <> closes_minute)
);
