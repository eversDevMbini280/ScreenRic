import pytest

from screenric import ffmpeg
from screenric.project import Project, Text


def test_segments_become_one_timeline(project):
    assert [round(c.duration, 1) for c in project.clips] == [4.0, 4.0]
    assert project.sources[0].tracks == ["mic", "system"]
    assert project.size == (320, 180)


def test_split_delete_undo(project):
    project.checkpoint()
    project.split(1.0)
    project.split(2.0)
    project.texts = [Text("dedans", 1.2, 0.5), Text("après", 5.0)]
    project.delete_clip(1)
    assert project.duration == pytest.approx(7.0, abs=0.05)
    assert [(t.text, round(t.start, 2)) for t in project.texts] == [("après", 4.0)]
    project.undo()
    assert len(project.clips) == 2
    project.redo()
    assert len(project.clips) == 3


def test_trim_stays_inside_source(project):
    project.trim(0, start=-5, end=99)
    assert project.clips[0].start == 0
    assert project.clips[0].end == project.sources[0].duration
    project.trim(0, start=3.99)
    assert project.clips[0].duration >= 0.099


def test_card_splits_and_shifts(project):
    project.texts = [Text("après", 3.0)]
    assert project.insert_card(2.0, "Partie 2", 2.5) == 1
    assert [c.kind for c in project.clips] == ["video", "card", "video", "video"]
    assert project.texts[0].start == 5.5


def test_save_and_reopen(project):
    project.insert_card(0, "Salut")
    project.save()
    assert Project.open(project.folder).state() == project.state()


def test_lengthening_a_clip_keeps_later_titles_in_place(project):
    """Raccourcir puis rallonger un morceau doit ramener le titre suivant au même endroit."""
    project.texts = [Text("sur le bleu", 5.0)]
    project.trim(0, end=2.0)
    assert project.texts[0].start == pytest.approx(3.0, abs=0.05)
    project.trim(0, end=4.0)
    assert project.texts[0].start == pytest.approx(5.0, abs=0.05)


def test_title_follows_the_clip_it_is_on(project):
    project.texts = [Text("sur le rouge", 1.0), Text("sur le bleu", 5.0)]
    project.move_clip(0, 1)
    starts = {t.text: round(t.start, 1) for t in project.texts}
    assert starts == {"sur le rouge": 5.0, "sur le bleu": 1.0}


def test_interrupted_recording_is_recovered(project, tmp_path):
    """FR-003 : fichier coupé net, comme après une panne de courant."""
    raw = project.path(project.sources[0].path)
    folder = tmp_path / "panne"
    (folder / "raw").mkdir(parents=True)
    ffmpeg.run("-i", raw, "-map", "0", "-c", "copy", "-live", "1", folder / "entier.mkv")
    data = (folder / "entier.mkv").read_bytes()
    (folder / "raw" / "segment_001.mkv").write_bytes(data[:len(data) * 3 // 4])
    (folder / "recording.json").write_text('{"tracks": ["mic", "system"]}')
    p = Project.open(folder)
    assert 2.0 < p.duration < 4.0
    assert p.sources[0].tracks == ["mic", "system"]
    # Le fichier retenu a de nouveau une durée et un index : l'aperçu peut s'y déplacer.
    assert b"\x1c\x53\xbb\x6b" in p.path(p.sources[0].path).read_bytes()
