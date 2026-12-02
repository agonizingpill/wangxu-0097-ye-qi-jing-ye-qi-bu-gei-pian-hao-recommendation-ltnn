POINTS = [
    ("RIVER-10", 0, "青枫桥", 0., 0.),
    ("RIVER-10", 1, "双榆角", 5., 0.),
    ("RIVER-10", 2, "北滩广场", 10., 0.),
]
STOPS = [
    ("WATER-03", "龙汀夜间饮水台", "water", 3.4, 0.5, 1320, 60, "open_listed", "值班亭 22:00–次日01:00"),
    ("FIX-08", "北滩快修架", "repair", 8.0, 0.4, 0, 120, "open_listed", "夜班 00:00–02:00"),
    ("DAY-05", "双榆日间补食亭", "food", 5.0, 0.0, 480, 1200, "open_listed", "白班 08:00–20:00"),
    ("HILL-02", "澄坡补给亭", "food", 2.0, 4.0, 1260, 180, "open_listed", "离主线较远，21:00–次日03:00"),
    ("GATE-06", "江廊夜柜", "food", 6.0, 0.1, 1260, 120, "open_listed", "原夜班 21:00–次日02:00"),
]


def seed(conn):
    conn.execute("""
        INSERT INTO ride_routes(code,label,town,speed_kph)
        VALUES ('RIVER-10','青枫桥至北滩十公里练习线','栖原',20) ON CONFLICT DO NOTHING
    """)
    conn.execute("""
        INSERT INTO rider_profiles(code,label,water_weight,repair_weight,food_weight,max_detour_km)
        VALUES ('RIDER-S','松鹭练习组',4,3,6,1.0) ON CONFLICT DO NOTHING
    """)
    with conn.cursor() as cursor:
        cursor.executemany("""
            INSERT INTO ride_waypoints(route_code,sequence,label,east_km,north_km)
            VALUES (%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, POINTS)
        cursor.executemany("""
            INSERT INTO supply_stops(code,label,category,east_km,north_km,opens_minute,closes_minute,status,schedule_note)
            VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s) ON CONFLICT DO NOTHING
        """, STOPS)
