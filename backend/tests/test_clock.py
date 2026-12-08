from app import clock


def test_frozen_time_tick(frozen_time):
    assert clock.now().isoformat() == "2026-12-08T12:00:00+00:00"
    frozen_time.tick(minutes=10, hours=1)
    assert clock.now().isoformat() == "2026-12-08T13:10:00+00:00"


def test_now_is_utc_aware():
    assert clock.now().utcoffset().total_seconds() == 0
