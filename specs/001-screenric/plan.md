# Plan technique

- **Interface** : Python + PySide6 (Qt 6), une base de code pour Linux, Windows et macOS.
- **Capture Linux** : portail ScreenCast + PipeWire + GStreamer (fonctionne sous Wayland).
- **Capture Windows/macOS** : FFmpeg, plus `soundcard` pour le son du PC sous Windows. Expérimental.
- **Pause** : chaque reprise crée un nouveau segment ; la timeline les enchaîne.
- **Webcam** : bulle flottante filmée avec l'écran, donc aucune composition à calculer.
- **Son** : pistes décodées en PCM, mixées par NumPy pour l'aperçu comme pour l'export.
- **Export** : FFmpeg (x264). Les textes sont dessinés par Qt puis incrustés.
- **Projet** : un dossier par enregistrement, avec un `project.json`.
