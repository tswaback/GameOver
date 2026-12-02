from dataclasses import replace

import pytest

from app.countdown import GREEN, RED, YELLOW, Clock, Timer, color_at, display, remaining
from app.persistence import Store

START = Clock(1_800_000_000_000, 100_000, "boot-one")


def after(milliseconds, *, wall_offset=0):
    return Clock(START.wall + milliseconds + wall_offset, START.ticks + milliseconds, START.boot)


@pytest.fixture
def timer(tmp_path):
    store = Store(tmp_path / "state.sqlite3")
    engine = Timer(store)
    engine.start(2, START)
    yield engine
    store.close()


@pytest.mark.parametrize("value", [0, -1, True, 1.5, 1_000_000])
def test_start_requires_valid_whole_minutes(tmp_path, value):
    store = Store(tmp_path / "state.sqlite3")
    with pytest.raises(ValueError, match="whole number"):
        Timer(store).start(value, START)
    store.close()


def test_only_one_timer_and_absolute_deadline(timer):
    with pytest.raises(ValueError, match="already"):
        timer.start(4, START)
    assert timer.state.deadline == START.wall + 120_000
    assert timer.state.duration == 120_000
    assert timer.tick(after(12_344)) == (107_656, False)


def test_last_millisecond_then_expire_and_confirm_lock(timer):
    assert timer.tick(after(119_999)) == (1, True)
    assert timer.tick(after(120_000)) == (0, False)
    assert timer.state.status == "expired_pending"
    with pytest.raises(ValueError):
        timer.start(4, after(120_000))
    timer.confirm_lock()
    assert timer.store.load_countdown().status == "expired"
    timer.start(4, after(121_000))
    assert timer.state.duration == 240_000


def test_sleep_and_wall_clock_changes(timer):
    assert timer.tick(after(75_000)) == (45_000, False)
    assert timer.tick(after(100_000, wall_offset=-140_000)) == (20_000, False)
    assert timer.tick(after(110_000, wall_offset=15_000)) == (0, False)


def test_reboot_uses_original_wall_deadline_then_new_uptime_anchor(timer):
    new_boot = Clock(START.wall + 73_000, 1000, "boot-two")
    restored = Timer(timer.store)
    assert restored.tick(new_boot) == (47_000, False)
    assert restored.state.deadline == timer.state.deadline
    assert restored.state.boot == "boot-two"
    assert restored.tick(replace(new_boot, wall=new_boot.wall - 6000, ticks=11_000)) == (
        37_000,
        False,
    )


def test_rollback_before_saved_anchor_after_reboot_expires(timer):
    assert timer.tick(Clock(START.wall - 1, 500, "boot-two")) == (0, False)
    assert timer.state.status == "expired_pending"


def test_reboot_after_expiry_and_recovery_before_lock(timer):
    restored = Timer(timer.store)
    restored.tick(Clock(START.wall + 130_000, 500, "boot-two"))
    assert Timer(timer.store).state.status == "expired_pending"


def test_pause_restart_resume_and_stop(timer):
    timer.pause(after(50_001))
    restored = Timer(timer.store)
    assert restored.state.status == "paused"
    assert restored.tick(after(350_000)) == (69_999, False)
    restored.resume(after(350_000))
    assert restored.state.deadline == START.wall + 419_999
    assert restored.state.duration == 120_000
    assert restored.state.started == START.wall
    restored.stop(after(351_000))
    assert restored.state.status == "idle"
    assert Timer(timer.store).state.status == "idle"


def test_late_pause_and_stop_cannot_clear_enforcement(timer):
    timer.pause(after(120_000))
    timer.stop(after(120_000))
    assert remaining(timer.state, after(120_000)) == 0
    timer.tick(after(120_000))
    assert timer.state.status == "expired_pending"


def test_audio_fires_at_five_seconds_once_across_restart(timer):
    assert timer.tick(after(114_999)) == (5001, False)
    assert timer.tick(after(115_000)) == (5000, True)
    restored = Timer(timer.store)
    assert restored.tick(after(116_000)) == (4000, False)


def test_color_anchors_and_interpolation():
    assert [color_at(fraction) for fraction in (1, 0.5, 0.1, 0)] == [GREEN, YELLOW, RED, RED]
    assert color_at(0.75) == (158, 248, 54)
    assert color_at(0.3) == (255, 144, 44)


@pytest.mark.parametrize(
    ("left", "text", "scale", "frequency"),
    [
        (7_200_000, "120:00", 1, 0),
        (60_000, "01:00", 1, 0),
        (30_001, "00:31", 1, 0),
        (30_000, "30", 2, 1),
        (16_000, "16", 2, 1),
        (15_000, "15", 2, 1.8),
        (6_000, "6", 2, 1.8),
        (5_000, "5", 2, 3.2),
        (1, "1", 2, 3.2),
    ],
)
def test_display_and_warning_sizes(left, text, scale, frequency):
    frame = display(left, 7_200_000)
    assert (frame.text, frame.scale, frame.pulse_hz) == (text, scale, frequency)
    if scale == 2:
        assert frame.color == RED
        assert display(left, 7_200_000, paused=True).pulse_hz == 0
