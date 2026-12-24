import pytest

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
