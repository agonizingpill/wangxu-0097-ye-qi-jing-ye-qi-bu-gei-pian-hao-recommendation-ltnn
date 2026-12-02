from core.errors import DomainError


def profile_for(conn, code):
    profile = conn.execute("SELECT * FROM rider_profiles WHERE code=%s", (code,)).fetchone()
    if profile is None:
        raise DomainError(404, "骑行者偏好不存在")
    return profile


def set_profile(conn, code, values):
    return conn.execute("""
        INSERT INTO rider_profiles(code,label,water_weight,repair_weight,food_weight,max_detour_km)
        VALUES (%(code)s,%(label)s,%(water_weight)s,%(repair_weight)s,%(food_weight)s,%(max_detour_km)s)
        ON CONFLICT (code) DO UPDATE SET
            label=EXCLUDED.label, water_weight=EXCLUDED.water_weight,
            repair_weight=EXCLUDED.repair_weight, food_weight=EXCLUDED.food_weight,
            max_detour_km=EXCLUDED.max_detour_km
        RETURNING *
    """, {**values, "code": code}).fetchone()
