from core.errors import DomainError


def list_routes(conn):
    return conn.execute("SELECT * FROM ride_routes ORDER BY code").fetchall()


def route_for(conn, code):
    route = conn.execute("SELECT * FROM ride_routes WHERE code=%s", (code,)).fetchone()
    if route is None:
        raise DomainError(404, "骑行路线不存在")
    waypoints = conn.execute("""
        SELECT sequence,label,east_km,north_km
        FROM ride_waypoints WHERE route_code=%s ORDER BY sequence
    """, (code,)).fetchall()
    if len(waypoints) < 2:
        raise DomainError(409, "路线至少需要两个路径点")
    return {**route, "waypoints": waypoints}
