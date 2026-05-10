from __future__ import annotations

from bot.utils.rolling_window import RollingWindow


def test_record_single_channel_returns_one() -> None:
    rw = RollingWindow(window_seconds=30.0)
    assert rw.record(1, 100, 10, timestamp=0.0) == 1


def test_distinct_channels_grows_with_new_channels() -> None:
    rw = RollingWindow(window_seconds=30.0)
    assert rw.record(1, 100, 10, timestamp=0.0) == 1
    assert rw.record(1, 100, 11, timestamp=1.0) == 2
    assert rw.record(1, 100, 12, timestamp=2.0) == 3


def test_repeats_in_same_channel_dont_increase_count() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 100, 10, timestamp=1.0)
    rw.record(1, 100, 10, timestamp=2.0)
    assert rw.distinct_channels(1, 100, now=3.0) == 1


def test_old_hits_are_evicted() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 100, 11, timestamp=5.0)
    assert rw.distinct_channels(1, 100, now=6.0) == 2
    assert rw.distinct_channels(1, 100, now=40.0) == 0


def test_partial_eviction_keeps_recent() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 100, 11, timestamp=25.0)
    rw.record(1, 100, 12, timestamp=29.0)
    assert rw.distinct_channels(1, 100, now=31.0) == 2


def test_separate_users_dont_interfere() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 200, 11, timestamp=1.0)
    rw.record(1, 200, 12, timestamp=2.0)
    assert rw.distinct_channels(1, 100, now=3.0) == 1
    assert rw.distinct_channels(1, 200, now=3.0) == 2


def test_separate_guilds_dont_interfere() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(2, 100, 10, timestamp=1.0)
    rw.record(2, 100, 11, timestamp=2.0)
    assert rw.distinct_channels(1, 100, now=3.0) == 1
    assert rw.distinct_channels(2, 100, now=3.0) == 2


def test_channel_ids_returns_set_within_window() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 100, 11, timestamp=10.0)
    rw.record(1, 100, 12, timestamp=20.0)
    assert rw.channel_ids(1, 100, now=21.0) == {10, 11, 12}


def test_reset_user_clears_window() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 100, 11, timestamp=1.0)
    rw.reset_user(1, 100)
    assert rw.distinct_channels(1, 100, now=2.0) == 0


def test_cleanup_evicts_empty_users() -> None:
    rw = RollingWindow(window_seconds=30.0)
    rw.record(1, 100, 10, timestamp=0.0)
    rw.record(1, 200, 11, timestamp=0.0)
    removed = rw.cleanup(now=100.0)
    assert removed == 2
    assert rw.distinct_channels(1, 100, now=101.0) == 0


def test_distinct_for_unknown_user_is_zero() -> None:
    rw = RollingWindow(window_seconds=30.0)
    assert rw.distinct_channels(1, 999, now=0.0) == 0
    assert rw.channel_ids(1, 999, now=0.0) == set()
