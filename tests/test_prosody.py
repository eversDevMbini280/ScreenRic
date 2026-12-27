"""Vitesse, ton et intonation, mesurés sur les voix livrées avec ScreenRic."""
import wave
from pathlib import Path

import numpy as np
import pytest

from screenric import prosody, voice

VOICES = Path(voice.__file__).parent / "voices"


@pytest.fixture(params=sorted(voice.READY))
def spoken(request):
    with wave.open(str(VOICES / f"{request.param}.wav")) as w:
        return np.frombuffer(w.readframes(w.getnframes()), "<i2"), w.getframerate()


def notes(sound, rate):
    """La mélodie, en demi-tons."""
    heights = prosody._heights(sound.astype(np.float32), rate)
    return 12 * np.log2(heights[heights > 0])


def spread(found):
    return np.subtract(*np.percentile(found, [85, 15]))


def test_nothing_changes_without_a_setting(spoken):
    sound, rate = spoken
    assert prosody.shape(sound, rate) is sound
    again = prosody.shape(sound, rate, life=1.0001)  # découpée puis remontée : presque la même onde
    assert len(again) == len(sound) and np.corrcoef(again, sound)[0, 1] > 0.95


@pytest.mark.parametrize("speed", [0.7, 1.5])
def test_speed_keeps_the_tone(spoken, speed):
    sound, rate = spoken
    said = prosody.shape(sound, rate, speed)
    assert len(said) == round(len(sound) / speed)
    assert np.median(notes(said, rate)) == pytest.approx(np.median(notes(sound, rate)), abs=1)


@pytest.mark.parametrize("tone", [-3, 3])
def test_tone_keeps_the_length(spoken, tone):
    sound, rate = spoken
    said = prosody.shape(sound, rate, tone=tone)
    assert len(said) == len(sound)
    assert np.median(notes(said, rate)) - np.median(notes(sound, rate)) == pytest.approx(tone, abs=1.2)


def test_intonation_widens_or_flattens_the_melody(spoken):
    sound, rate = spoken
    flat, plain, alive = (spread(notes(prosody.shape(sound, rate, life=x), rate)) for x in (0, 1, 1.8))
    assert flat < plain * 0.6 and alive > plain * 1.2


@pytest.mark.parametrize("sound", [np.zeros(24000, "<i2"), np.zeros(0, "<i2"), np.full(30000, 9000, "<i2"),
                                   np.random.default_rng(1).integers(-9000, 9000, 24000).astype("<i2")])
def test_silence_and_noise_are_harmless(sound):
    said = prosody.shape(sound, 24000, 1.3, 3, 1.5)
    assert said.dtype == np.dtype("<i2") and len(said) in (len(sound), round(len(sound) / 1.3))
