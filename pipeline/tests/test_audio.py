import io
import wave
from pathlib import Path

import numpy as np
import pytest

from radio.empreintes.effnet import (
    DIM,
    EffnetEmbedder,
    check_model,
)
from radio.socle.config import Settings
from radio.socle.epingles import ModelError

MODEL = Settings(_env_file=None).effnet_model
needs_model = pytest.mark.skipif(not MODEL.exists(), reason="modèle EffNet absent")


def test_check_model(tmp_path: Path) -> None:
    with pytest.raises(ModelError, match="absent"):
        check_model(tmp_path / "none.pb")
    p = tmp_path / "m.pb"
    p.write_bytes(b"x")
    with pytest.raises(ModelError, match="somme de contrôle"):
        check_model(p)
    with pytest.raises(ModelError):
        EffnetEmbedder(p)


@pytest.fixture(scope="module")
def effnet() -> EffnetEmbedder:
    return EffnetEmbedder(MODEL)


def sine_wav(path: Path, seconds: float = 5.0, sr: int = 16000, f: float = 440.0) -> Path:
    t = np.arange(int(seconds * sr)) / sr
    pcm = (0.3 * np.sin(2 * np.pi * f * t) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    path.write_bytes(buf.getvalue())
    return path


@needs_model
def test_effnet_embeds_audio(effnet: EffnetEmbedder, tmp_path: Path) -> None:
    v = effnet.embed_file(sine_wav(tmp_path / "s.wav"))
    assert v is not None and v.shape == (DIM,) and v.dtype == np.float32
    assert abs(float(np.linalg.norm(v)) - 1.0) < 1e-5


@needs_model
def test_effnet_reads_only_the_central_thirty_seconds(
    effnet: EffnetEmbedder, tmp_path: Path
) -> None:
    # 30 s à 440 Hz entourées de 30 s à 880 Hz de chaque côté : seul le centre compte.
    sr = 16000
    t = np.arange(30 * sr) / sr
    centre = 0.3 * np.sin(2 * np.pi * 440 * t)
    edge = 0.3 * np.sin(2 * np.pi * 880 * t)
    pcm = (np.concatenate([edge, centre, edge]) * 32767).astype("<i2")
    long = tmp_path / "long.wav"
    with wave.open(str(long), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sr)
        w.writeframes(pcm.tobytes())
    a = effnet.embed_file(long)
    b = effnet.embed_file(sine_wav(tmp_path / "c.wav", seconds=30))
    assert a is not None and b is not None
    assert float(a @ b) > 0.999


@needs_model
def test_effnet_rejects_garbage(effnet: EffnetEmbedder, tmp_path: Path) -> None:
    garbage = tmp_path / "x.mp3"
    garbage.write_bytes(b"not audio at all")
    assert effnet.embed_file(garbage) is None


@needs_model
def test_effnet_rejects_too_short(effnet: EffnetEmbedder, tmp_path: Path) -> None:
    assert effnet.embed_file(sine_wav(tmp_path / "s.wav", seconds=1.0)) is None


class _GraphFailing:
    def __init__(self, **kwargs: object) -> None:
        pass

    def __call__(self, audio: object) -> object:
        raise RuntimeError("TensorFlow : graphe en échec")


@needs_model
def test_effnet_counts_a_failing_graph_as_a_missed_embedding(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    # Le graphe TensorFlow d'essentia est remplacé par un graphe qui lève, le reste est réel :
    # l'empreinte est ratée (None), `empreintes` la compte et continue au lieu de s'arrêter.
    import essentia.standard

    monkeypatch.setattr(essentia.standard, "TensorflowPredictEffnetDiscogs", _GraphFailing)
    assert EffnetEmbedder(MODEL).embed_file(sine_wav(tmp_path / "s.wav")) is None
