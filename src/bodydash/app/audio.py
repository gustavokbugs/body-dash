"""Sound effects.

The MVP has no music and no voice, only short effects.  Rather than
shipping binary assets, the effects are *synthesised* into 16-bit WAV
files the first time the game runs and cached in the user's data folder.
That keeps the repository text-only, makes every sound tweakable in code,
and removes any licensing question.

If the audio device cannot be opened the whole module degrades to no-ops:
audio must never prevent the game from running.
"""

from __future__ import annotations

import logging
import math
import struct
import wave
from dataclasses import dataclass
from pathlib import Path

from ..data import paths
from .panda_paths import panda_path


log = logging.getLogger(__name__)

SAMPLE_RATE = 44100
CACHE_VERSION = 2


@dataclass(frozen=True)
class Voice:
    """A simple additive/FM voice description."""

    duration: float
    f0: float
    f1: float
    kind: str = "sine"       # sine | square | noise | fm
    attack: float = 0.005
    decay: float = 0.10
    gain: float = 0.5
    fm_ratio: float = 2.0
    fm_index: float = 0.0
    noise_mix: float = 0.0


#: Every sound the game can play.
VOICES: dict[str, Voice] = {
    "lane": Voice(0.16, 520, 900, "sine", 0.004, 0.12, 0.35, noise_mix=0.25),
    "jump": Voice(0.26, 380, 880, "sine", 0.004, 0.20, 0.45, fm_index=1.4, fm_ratio=1.5),
    "land": Voice(0.14, 240, 110, "sine", 0.002, 0.11, 0.40, noise_mix=0.35),
    "crouch": Voice(0.18, 420, 190, "sine", 0.004, 0.14, 0.35, noise_mix=0.20),
    "hit": Voice(0.42, 220, 70, "square", 0.002, 0.36, 0.60, noise_mix=0.45),
    "life_lost": Voice(0.55, 330, 120, "fm", 0.006, 0.48, 0.55, fm_index=3.0, fm_ratio=0.5),
    "combo": Voice(0.20, 700, 1400, "sine", 0.004, 0.16, 0.40),
    "dodge": Voice(0.08, 900, 1200, "sine", 0.002, 0.06, 0.16),
    "game_over": Voice(1.10, 300, 70, "fm", 0.01, 1.00, 0.60, fm_index=2.2, fm_ratio=0.5),
    "victory": Voice(0.90, 520, 1050, "sine", 0.01, 0.80, 0.55, fm_index=0.8, fm_ratio=2.0),
    "select": Voice(0.09, 660, 880, "sine", 0.002, 0.07, 0.30),
    "back": Voice(0.10, 520, 340, "sine", 0.002, 0.08, 0.28),
    "countdown": Voice(0.16, 880, 880, "sine", 0.004, 0.12, 0.35),
    "start": Voice(0.45, 440, 880, "sine", 0.01, 0.38, 0.45, fm_index=1.0, fm_ratio=1.5),
    "tracking_lost": Voice(0.40, 500, 250, "square", 0.006, 0.34, 0.35),
    "tracking_ok": Voice(0.28, 400, 800, "sine", 0.006, 0.22, 0.35),
    "calibrated": Voice(0.50, 600, 1200, "sine", 0.01, 0.42, 0.45),
}


def _render(voice: Voice) -> bytes:
    """Render one voice to raw 16-bit mono PCM."""
    import random

    total = int(SAMPLE_RATE * voice.duration)
    frames = bytearray()
    phase = 0.0
    fm_phase = 0.0
    rng = random.Random(1234)
    for i in range(total):
        t = i / SAMPLE_RATE
        k = i / max(1, total - 1)
        freq = voice.f0 + (voice.f1 - voice.f0) * k

        # amplitude envelope: linear attack, exponential decay
        if t < voice.attack:
            env = t / max(1e-6, voice.attack)
        else:
            env = math.exp(-(t - voice.attack) / max(1e-6, voice.decay))

        phase += 2.0 * math.pi * freq / SAMPLE_RATE
        if voice.kind == "square":
            sample = 1.0 if math.sin(phase) >= 0 else -1.0
        elif voice.kind == "noise":
            sample = rng.uniform(-1.0, 1.0)
        elif voice.kind == "fm":
            fm_phase += 2.0 * math.pi * freq * voice.fm_ratio / SAMPLE_RATE
            sample = math.sin(phase + voice.fm_index * math.sin(fm_phase))
        else:
            sample = math.sin(phase)
            if voice.fm_index:
                fm_phase += 2.0 * math.pi * freq * voice.fm_ratio / SAMPLE_RATE
                sample = math.sin(phase + voice.fm_index * math.sin(fm_phase))

        if voice.noise_mix:
            sample = sample * (1.0 - voice.noise_mix) + rng.uniform(-1.0, 1.0) * voice.noise_mix

        value = int(max(-1.0, min(1.0, sample * env * voice.gain)) * 32000)
        frames += struct.pack("<h", value)
    return bytes(frames)


def generate_sounds(directory: Path | None = None, force: bool = False) -> Path:
    """Write every effect as a .wav.  Returns the directory."""
    target = directory or (paths.data_dir() / "sfx")
    target.mkdir(parents=True, exist_ok=True)
    stamp = target / f".v{CACHE_VERSION}"
    if stamp.exists() and not force:
        return target
    for old in target.glob(".v*"):
        old.unlink(missing_ok=True)
    for name, voice in VOICES.items():
        path = target / f"{name}.wav"
        if path.exists() and not force:
            continue
        with wave.open(str(path), "wb") as handle:
            handle.setnchannels(1)
            handle.setsampwidth(2)
            handle.setframerate(SAMPLE_RATE)
            handle.writeframes(_render(voice))
    stamp.touch()
    log.info("efeitos sonoros gerados em %s", target)
    return target


class SoundBank:
    """Loads and plays the effects through Panda3D's audio manager."""

    def __init__(self, loader=None, enabled: bool = True, volume: float = 0.8) -> None:
        self.enabled = enabled
        self.volume = max(0.0, min(1.0, volume))
        self._loader = loader
        self._sounds: dict[str, object] = {}
        self._dir: Path | None = None
        self._failed = False

    def load(self) -> None:
        if self._loader is None or self._failed:
            return
        try:
            self._dir = generate_sounds()
            for name in VOICES:
                path = self._dir / f"{name}.wav"
                if not path.exists():
                    continue
                sound = self._loader.loadSfx(panda_path(path))
                if sound is not None:
                    sound.setVolume(self.volume)
                    self._sounds[name] = sound
            log.info("%s efeitos carregados", len(self._sounds))
        except Exception as exc:  # pragma: no cover - audio device dependent
            self._failed = True
            log.warning("audio indisponivel (%s); jogo continua sem som", exc)

    def play(self, name: str, volume: float | None = None) -> None:
        if not self.enabled or self._failed:
            return
        sound = self._sounds.get(name)
        if sound is None:
            return
        try:
            sound.setVolume(self.volume if volume is None else max(0.0, min(1.0, volume)))
            sound.play()
        except Exception:  # pragma: no cover
            pass

    def set_volume(self, volume: float) -> None:
        self.volume = max(0.0, min(1.0, volume))
        for sound in self._sounds.values():
            try:
                sound.setVolume(self.volume)  # type: ignore[attr-defined]
            except Exception:
                pass

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = enabled
