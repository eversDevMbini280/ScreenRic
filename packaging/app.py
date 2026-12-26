"""Point d'entrée des versions Windows et macOS. `--self-test DOSSIER` filme, monte et exporte pour de vrai ;
`--update-test DOSSIER ADRESSE` se met à jour depuis un faux site de versions (fake-release.py)."""
import sys


def self_test(folder):
    import json
    import subprocess
    import traceback
    from pathlib import Path

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "log.txt", "w", encoding="utf-8", buffering=1)  # noqa: SIM115 - ouvert jusqu'à la fin
    sys.excepthook = lambda *e: (traceback.print_exception(*e, file=log), app.exit(1))
    app = QApplication(sys.argv[:1])

    from screenric import capture, compress, ffmpeg, titles, voice
    from screenric.export import export
    from screenric.project import Project, Text
    from screenric.ui import theme
    from screenric.ui.main import MainWindow

    app.setStyle("Fusion")
    app.setStyleSheet(theme.QSS)
    app.setQuitOnLastWindowClosed(False)
    print("ffmpeg", ffmpeg.exe(), file=log)
    said = subprocess.run([str(voice.engine())], capture_output=True, stdin=subprocess.DEVNULL, check=False).stderr
    print("moteur de voix", said.splitlines()[:1], file=log)
    assert b"Usage" in said
    window = MainWindow()
    window.show()
    work = folder / "video"
    work.mkdir()
    mic = sys.platform == "win32"  # macOS demanderait une autorisation, et personne n'est là pour répondre
    options = capture.Options(mic=mic, system=mic)
    (work / "recording.json").write_text(json.dumps({"tracks": options.tracks}))
    recorder = capture.create(options, work)
    recorder.choosing.connect(lambda _p: recorder.record_region((0, 0, 1, 1), app.primaryScreen()))
    recorder.started.connect(lambda: (print("enregistre", file=log), QTimer.singleShot(3000, recorder.stop)))
    recorder.failed.connect(lambda e: (print("ÉCHEC", e, file=log), app.exit(1)))

    def finished():
        print("son :", recorder.last_error or "rien à signaler", file=log)
        project = Project.open(work)
        project.texts.append(Text("ScreenRic", 0.2, 1.5))
        project.save()
        out = export(project, folder / "out.mp4", draw=titles.draw_png)
        info = ffmpeg.probe(out)
        print("export", info, file=log)
        assert info["duration"] > 2
        ffmpeg.run("-ss", 1, "-i", out, "-frames:v", 1, folder / "video.png")
        window.grab().save(str(folder / "home.png"))
        for file in ("out.mp4", "home.png"):
            source = compress.look(folder / file)
            small = compress.compress(source, "light", folder / f"small{source.suffix}")
            print("compression", file, source.weight, "->", small.stat().st_size, file=log)
        window.open_project(work)
        QTimer.singleShot(4000, lambda: (window.grab().save(str(folder / "editor.png")), print("OK", file=log), app.exit(0)))
    recorder.finished.connect(finished)
    recorder.begin()
    return app.exec()


def update_test(folder, releases):
    from pathlib import Path

    from PySide6.QtCore import QTimer
    from PySide6.QtWidgets import QApplication

    from screenric import updates

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    log = open(folder / "update.txt", "w", encoding="utf-8", buffering=1)  # noqa: SIM115 - ouvert jusqu'à la fin
    app = QApplication(sys.argv[:1])
    updater = updates.Updater(kind=updates.kind(), releases=releases)

    def ready():
        print("signature vérifiée", file=log)
        started = updater.install() if sys.platform == "win32" else True
        print("OK" if started else "installateur non lancé", file=log)
        app.quit()
    updater.available.connect(lambda v: (print("version", v, file=log), updater.fetch()))
    updater.ready.connect(ready)
    updater.failed.connect(lambda m: (print("ÉCHEC", m, file=log), app.quit()))
    QTimer.singleShot(150_000, lambda: (print("trop long", file=log), app.quit()))
    updater.check()
    return app.exec()


if "--update-test" in sys.argv:
    sys.exit(update_test(*sys.argv[-2:]))
if "--self-test" in sys.argv:
    sys.exit(self_test(sys.argv[-1]))

from screenric.__main__ import main  # noqa: E402

sys.exit(main())
