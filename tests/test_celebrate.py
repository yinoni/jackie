import io
import random
import wave

from jackie.celebrate import Burst, chime_wav


def test_burst_flies_up_falls_and_ends():
    b = Burst((350, 280), 0.0, rng=random.Random(3))
    assert len(b.bits) == 70 and b.ring(0.1)
    top = min(bit[1] for bit in b.bits)
    b.step(0.1, 620)
    assert min(bit[1] for bit in b.bits) < top  # thrown upward first
    t = 0.0
    while not b.over(t) and t < 5:
        t += 1 / 60
        b.step(1 / 60, 620)
    assert b.over(t) and t < 3


def test_chime_is_a_short_wav():
    with wave.open(io.BytesIO(chime_wav())) as w:
        assert w.getnchannels() == 1 and 0.5 < w.getnframes() / w.getframerate() < 1.2
