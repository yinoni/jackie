import math
import random

from jackie import race
from jackie.race import KINDS, Race


def fresh(now=0.0):
    r = Race((1200, 800), now, start=(600, 400), rng=random.Random(1))
    r.next_item = r.next_hazard = r.next_event = 1e9  # nothing spawns unless a test adds it
    return r


def put(r, kind, x, y, born=0.0):
    r.items.append({**kind, "x": x, "y": y, "born": born, "life": kind["life"]})


def test_gas_moves_the_car_forward_and_arrows_steer():
    r = fresh()
    x0, a0 = r.car[0], r.car[2]
    for i in range(30):
        r.step(i / 60, 1 / 60, {"up"})
    assert r.car[0] < x0  # starts facing left
    for i in range(30, 60):
        r.step(i / 60, 1 / 60, {"up", "right"})
    assert r.car[2] != a0


def test_car_stays_on_screen():
    r = fresh()
    for i in range(600):
        r.step(i / 60, 1 / 60, {"up"})
    assert 20 <= r.car[0] <= 1180 and 20 <= r.car[1] <= 780


def test_combo_multiplies_quick_grabs():
    r = fresh()
    put(r, KINDS[0], 600, 400)
    r.step(1.0, 0.01)
    put(r, KINDS[0], 600, 400)
    r.step(1.5, 0.01)
    assert r.score == 1 + 2 and r.combo == 2
    put(r, KINDS[0], 600, 400)
    r.step(5.0, 0.01)  # too slow, combo resets
    assert r.combo == 1 and r.score == 4


def test_hazard_spins_and_costs_points():
    r = fresh()
    r.score = 2
    r.hazards.append({"kind": "🛢️", "x": 600, "y": 400, "born": 0, "life": 9})
    events = r.step(1.0, 0.01)
    assert "crash" in events and r.score == 0 and r.spin_until > 1.0


def test_turbo_and_magnet_power_ups():
    r = fresh()
    put(r, KINDS[2], 600, 400)
    assert "power" in r.step(1.0, 0.01)
    assert r.turbo_until > 1.0
    for i in range(60):
        r.step(1.0 + i / 60, 1 / 60)
    assert r.car[3] > race.MAX_V  # turbo drives past the normal top speed

    m = fresh()
    put(m, KINDS[3], 600, 400)
    m.step(1.0, 0.01)
    put(m, KINDS[0], 800, 400)
    m.step(1.1, 0.1)
    assert m.items[0]["x"] < 800  # pulled toward the car


def test_bug_runs_away_and_double_points_event():
    r = fresh()
    put(r, KINDS[4], 700, 400)
    r.step(1.0, 0.1)
    assert r.items[0]["x"] > 700

    d = fresh()
    d.double_until = 10
    put(d, KINDS[1], 600, 400)
    d.step(1.0, 0.01)
    assert d.score == 10


def test_random_events_happen():
    r = fresh()
    r.next_event = 1.0
    assert "event" in r.step(1.0, 0.01)
    assert r.banner and r.next_event > 1.0


def test_summary_mentions_finished_task():
    r = fresh()
    r.score = 42
    assert "42" in r.summary(30.0, True) and "המשימה" in r.summary(30.0, True)
    assert "עצרת" in r.summary(30.0, False)
    assert math.isfinite(r.elapsed(3.0))


def test_typing_pose_alternates_hands_and_talks():
    from pathlib import Path

    from jackie.sprite import typing_pose

    assert typing_pose(0.0, "awake", 0) == "typing-a"
    assert typing_pose(0.15, "awake", 0) == "typing-b"
    assert typing_pose(0.0, "speaking", 0.9) == "typing-a-talk-2"
    assert "-dim" in typing_pose(1.05, "awake", 0)
    art = Path(__file__).resolve().parent.parent / "content" / "art" / "face" / "code"
    for t in range(0, 640, 7):
        for state, level in (("awake", 0), ("speaking", 0.2), ("speaking", 0.9)):
            assert (art / f"{typing_pose(t / 100, state, level)}.png").exists()
