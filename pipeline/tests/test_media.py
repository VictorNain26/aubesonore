import json
import shutil
import subprocess
from pathlib import Path

import pytest

from radio.socle import media
from radio.socle.media import (
    Cue,
    Tags,
    ToolError,
    cover_of,
    cue_from_frames,
    cue_of,
    cue_points,
    isrc_of,
    prepare,
    probe,
    read_tags,
)

TOOLS = all(shutil.which(t) for t in ("ffmpeg", "ffprobe", "rsgain"))


@pytest.mark.parametrize(
    ("tags", "isrc"),
    [
        ({"tsrc": "FRZ039800212"}, "FRZ039800212"),  # ID3
        ({"isrc": "fr-z03-98-00212"}, "FRZ039800212"),  # Vorbis, avec tirets et en minuscules
        ({"isrc": "FRZ0398"}, None),  # trop court
        ({"isrc": "FRZ03980021?"}, None),
        ({}, None),
    ],
)
def test_the_isrc_is_read_from_either_tag_and_normalized(
    tags: dict[str, str], isrc: str | None
) -> None:
    assert isrc_of(tags) == isrc


def _melody(path: Path, seed: int) -> None:
    """Une note tirée au hasard par quart de seconde."""
    note = f"floor(12*(sin(floor(t*4)*{seed}7.13)*0.5+0.5))"
    subprocess.run(
        [
            "ffmpeg",
            "-v",
            "error",
            "-y",
            "-f",
            "lavfi",
            "-i",
            f"aevalsrc=sin(2*PI*t*220*pow(2\\,{note}/12)):s=44100:d=60",
            "-ac",
            "2",
            str(path),
        ],
        check=True,
    )


RSGAIN = Path(str(shutil.which("rsgain")))
needs_tools = pytest.mark.skipif(not TOOLS, reason="ffmpeg et rsgain requis")


@pytest.fixture(scope="module")
def full(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Le fichier d'un dépôt : une mélodie de 60 s en FLAC, générée une fois pour le module."""
    path = tmp_path_factory.mktemp("source") / "full.flac"
    _melody(path, 1)
    return path


@needs_tools
def test_preparation_writes_a_tagged_mp3_with_its_cover(full: Path, tmp_path: Path) -> None:
    p = probe(full)
    assert (p.codec, round(p.duration_s), p.kbps) == ("flac", 60, None)
    cover = tmp_path / "cover.jpg"
    _ffmpeg("-f", "lavfi", "-i", "color=red:s=64x64", "-frames:v", "1", str(cover))
    dest = tmp_path / "123.mp3"
    tags_in = Tags("Artiste", "Titre", "Album", cover.read_bytes(), "FRZ039800212")
    prepare(full, dest, p.codec, tags_in, RSGAIN)
    tags = _tags(dest)
    assert probe(dest).codec == "mp3"
    assert (tags["artist"], tags["title"], tags["album"]) == ("Artiste", "Titre", "Album")
    assert "comment" not in tags  # plus d'identifiant Deezer dans les fichiers d'antenne
    assert "REPLAYGAIN_TRACK_GAIN" in {k.upper() for k in tags}
    assert tags["TSRC"] == "FRZ039800212"
    assert cue_of(dest) == cue_points(full)  # points de coupe du fichier source
    assert _pictures(dest) == 1  # la pochette survit à rsgain
    assert sorted(f.name for f in tmp_path.iterdir() if f.name.startswith(".")) == []

    # Les balises et la pochette d'un fichier source se relisent pour sa copie d'antenne.
    assert isrc_of(read_tags(dest)) == "FRZ039800212"
    assert read_tags(dest)["artist"] == "Artiste"
    assert cover_of(dest) is not None
    assert sorted(f.name for f in tmp_path.iterdir() if f.name.startswith(".")) == []

    # Un MP3 est copié sans réencodage, mais ses anciennes pochette et TSRC ne passent pas.
    bare = tmp_path / "124.mp3"
    prepare(dest, bare, "mp3", Tags("Artiste", "Titre", "", None), RSGAIN)
    assert _pictures(bare) == 0
    assert "TSRC" not in _tags(bare)
    assert cover_of(bare) is None

    # Un repère se lit dans la bibliothèque Plex, qui peut être en lecture seule : la pochette se
    # relit sans rien écrire à côté du fichier source.
    shelf = tmp_path / "plex"
    shelf.mkdir()
    source = shelf / "repere.mp3"
    source.write_bytes(dest.read_bytes())
    shelf.chmod(0o555)
    try:
        assert cover_of(source) is not None
        assert [f.name for f in shelf.iterdir()] == ["repere.mp3"]
    finally:
        shelf.chmod(0o755)


def test_a_cover_that_is_not_an_image_is_dropped(full: Path, tmp_path: Path) -> None:
    # La pochette d'un dépôt vient de l'extérieur : une liste ffconcat qui s'y fait passer ferait
    # lire à ffmpeg un fichier local, intégré à la copie d'antenne.
    secret = tmp_path / "secret.jpg"
    _ffmpeg("-f", "lavfi", "-i", "color=blue:s=8x8", "-frames:v", "1", str(secret))
    fake = f"ffconcat version 1.0\nfile '{secret}'\n".encode()
    dest = tmp_path / "125.mp3"
    prepare(full, dest, "flac", Tags("Artiste", "Titre", "", fake), RSGAIN)
    assert _pictures(dest) == 0
    assert probe(dest).codec == "mp3"


def _ffmpeg(*args: str) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args], check=True)


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_mp3_bitrate_ignores_an_embedded_cover(tmp_path: Path) -> None:
    low, covered, cover = tmp_path / "low.mp3", tmp_path / "covered.mp3", tmp_path / "c.png"
    _ffmpeg("-f", "lavfi", "-i", "anoisesrc=d=10", "-c:a", "libmp3lame", "-b:a", "128k", str(low))
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "nullsrc=s=1000x1000,geq=random(1)*255:128:128",
        "-frames:v",
        "1",
        str(cover),
    )
    _ffmpeg(
        "-i",
        str(low),
        "-i",
        str(cover),
        "-map",
        "0:a",
        "-map",
        "1:0",
        "-c",
        "copy",
        "-id3v2_version",
        "3",
        str(covered),
    )
    # Débit du flux audio seul : une grande pochette ne fait pas passer un MP3 128 kbit/s.
    assert probe(covered).kbps == 128


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_failed_preparation_leaves_no_temporary_file(tmp_path: Path) -> None:
    src = tmp_path / "src.flac"
    _melody(src, 1)
    with pytest.raises(ToolError):
        prepare(src, tmp_path / "1.mp3", "flac", Tags("A", "T", "", b"jpeg"), Path("/bin/false"))
    assert sorted(f.name for f in tmp_path.iterdir()) == ["src.flac"]


def _tags(f: Path) -> dict[str, str]:
    out = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags", "-of", "json", str(f)],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return dict(json.loads(out)["format"]["tags"])


def _pictures(f: Path) -> int:
    out = subprocess.run(
        [
            "ffprobe",
            "-v",
            "error",
            "-show_entries",
            "stream=index:stream_disposition=attached_pic",
            "-of",
            "json",
            str(f),
        ],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    return sum(s["disposition"]["attached_pic"] for s in json.loads(out)["streams"])


def _sound(path: Path, *parts: tuple[float, float | None]) -> None:
    """Une suite de segments (durée, volume en dB ; None pour du silence numérique)."""
    inputs, labels = [], []
    for i, (seconds, db) in enumerate(parts):
        src = (
            f"anullsrc=r=44100:cl=mono:d={seconds}"
            if db is None
            else f"sine=f=440:r=44100:d={seconds},volume={db}dB"
        )
        inputs += ["-f", "lavfi", "-i", src]
        labels.append(f"[{i}]")
    _ffmpeg(
        *inputs,
        "-filter_complex",
        f"{''.join(labels)}concat=n={len(parts)}:v=0:a=1",
        str(path),
    )


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_cue_points_cut_silence_as_liquidsoap_autocue_does(tmp_path: Path) -> None:
    # Liquidsoap 2.4.5 (autocue.internal), lancé dans le conteneur AzuraCast sur le même son en
    # MP3, a donné cue_in 0,6 : 0,9 (la trame qui précède le son), moins 0,1 et 0,2 s.
    wav = tmp_path / "s.wav"
    _sound(wav, (1, None), (5, -3), (3, None))
    cue = cue_points(wav)
    assert cue is not None
    assert round(cue.cue_in, 3) == 0.6 and 6.0 <= cue.cue_out <= 6.5


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_a_quiet_ending_is_music_not_silence(tmp_path: Path) -> None:
    # 30 dB sous le reste : au-dessus du seuil de fin (- 42 dB sous la sonie intégrée), gardé.
    wav = tmp_path / "s.wav"
    _sound(wav, (5, -3), (2, -33), (2, None))
    cue = cue_points(wav)
    assert cue is not None and cue.cue_in == 0.0 and 6.9 <= cue.cue_out <= 7.5


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_a_hiss_far_below_the_track_is_silence(tmp_path: Path) -> None:
    # Breaks if the thresholds are absolute: the fade of a record ends on a hiss, here 57 dB
    # under the music, below its integrated loudness - 42 dB, so cut.
    wav = tmp_path / "s.wav"
    _ffmpeg(
        "-f",
        "lavfi",
        "-i",
        "sine=f=440:r=44100:d=5,volume=-3dB",
        "-f",
        "lavfi",
        "-i",
        "anoisesrc=r=44100:d=3:c=pink:a=0.001",
        "-filter_complex",
        "[0][1]concat=n=2:v=0:a=1",
        str(wav),
    )
    cue = cue_points(wav)
    assert cue is not None and 5.0 <= cue.cue_out <= 5.6


@pytest.mark.skipif(not TOOLS, reason="ffmpeg requis")
def test_no_sound_gives_no_cue(tmp_path: Path) -> None:
    wav = tmp_path / "s.wav"
    _sound(wav, (3, None))
    assert cue_points(wav) is None


def _frames(*m: float, integrated: float = -10.0) -> list[tuple[float, float, float]]:
    return [(i / 10, v, integrated) for i, v in enumerate(m)]


def test_the_sound_ends_after_its_last_loud_frame() -> None:
    # Seuil de fin : - 10 - 42 = - 52. La dernière trame au-dessus commence à 0,4 s : la fin est
    # le début de la suivante, 0,5 s, la fin de cette trame.
    frames = _frames(-200, -20, -20, -20, -50, -60, -70)
    assert cue_from_frames(frames, 0.7) == Cue(0.0, 0.5)


def test_a_sound_loud_to_the_last_frame_ends_with_the_file() -> None:
    assert cue_from_frames(_frames(-200, -20, -20, -20), 0.43) == Cue(0.0, 0.43)


def test_the_integrated_loudness_is_read_on_the_last_complete_frame() -> None:
    # La dernière trame, incomplète, porte une sonie intégrée fausse (- 80) : seuils - 52 et non
    # - 122, et la trame à - 60 est du silence.
    frames = _frames(-20, -20, -20, -60, -60)
    frames[-1] = (frames[-1][0], -60, -80.0)
    assert cue_from_frames(frames, 0.5) == Cue(0.0, 0.3)


def test_the_start_takes_liquidsoap_margin_and_ignores_a_tiny_cut() -> None:
    # Première trame forte à 3,0 s : 2,9 (la précédente), - 0,1, - 0,2 = 2,6.
    late = _frames(*([-200] * 30), -20, -20, -20)
    cue = cue_from_frames(late, 3.3)
    assert cue is not None and round(cue.cue_in, 3) == 2.6
    # Première trame forte à 0,3 s : 0,2 - 0,1 = 0,1, sous 0,2 : pas de coupe.
    early = cue_from_frames(_frames(-200, -200, -200, -20, -20, -20), 0.6)
    assert early is not None and early.cue_in == 0.0


def test_a_stuck_tool_is_a_named_tool_error(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(media, "TOOL_TIMEOUT_S", 1.0)
    with pytest.raises(ToolError, match="sleep : délai de 1 s dépassé"):
        media.run_tool(["sleep", "5"])
