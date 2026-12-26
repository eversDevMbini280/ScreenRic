"""Ce qui s'installe tout seul au premier démarrage, depuis un petit serveur local."""
import pytest
from test_ui import wait

from screenric import extras
from screenric.ui.download import Downloads


@pytest.fixture
def work():
    work = Downloads()
    work.seen, work.errors = [], []
    work.failed.connect(work.errors.append)
    yield work
    work.stop()


def test_everything_is_installed_once(shop, work):
    work.start()
    wait(lambda: not extras.missing())
    assert [e.path.read_bytes() for e in shop.extras] == list(shop.files.values()) and work.percent == 100
    work.start()
    assert not work.reply and len(shop.asked) == 2 and not work.errors
    assert not list(extras.folder().glob("*.part"))


@pytest.mark.parametrize("resumes", [True, False])
def test_a_cut_download_goes_on(shop, work, resumes):
    shop.resumes = resumes
    (extras.folder() / "un.part").write_bytes(shop.files["un"][:20])
    work.start()
    wait(lambda: not extras.missing())
    assert shop.asked[0] == ("un", "bytes=20-") and not work.errors


def test_a_wrong_file_is_refused(shop, work):
    shop.files["un"] = b"autre chose"
    work.start()
    wait(lambda: work.errors)
    assert "pas le bon" in work.error and not list(extras.folder().glob("un*")) and work.again.isActive()
    shop.files["un"] = b"premier" * 9
    work.start()
    wait(lambda: not extras.missing())


def test_without_internet_it_waits(shop, work):
    shop.extras[0] = shop.extras[0]._replace(url="http://127.0.0.1:9/un")
    work.start()
    wait(lambda: work.errors)
    assert "attend internet" in work.error and work.again.isActive()


def test_two_windows_do_not_download_twice(shop, work):
    other = Downloads()
    work.start()
    other.start()
    assert not other.reply and other.again.isActive()
    wait(lambda: not extras.missing())
    other.stop()


def test_a_full_disk_is_said(shop, work, monkeypatch):
    monkeypatch.setattr("screenric.ui.download.shutil.disk_usage", lambda _p: type("U", (), {"free": 1}))
    work.start()
    assert "Mo libres" in work.error and not shop.asked
