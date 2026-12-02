from core.errors import DomainError


def list_stops(conn):
    return conn.execute("SELECT * FROM supply_stops ORDER BY code").fetchall()


def publish_status(conn, code, values):
    updated = conn.execute("""
        UPDATE supply_stops SET status=%(status)s,schedule_note=%(schedule_note)s
        WHERE code=%(code)s RETURNING *
    """, {**values, "code": code}).fetchone()
    if updated is None:
        raise DomainError(404, "未知的补给站")
    return updated
