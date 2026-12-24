Light screen recorder with a built-in video editor.

| Your computer | File |
|---|---|
| Ubuntu 26.04 | `ScreenRic-Ubuntu.deb`, then `sudo apt install ./ScreenRic-Ubuntu.deb` |
| Windows 10 or 11 (test version) | `ScreenRic-Windows.exe` |
| Mac with an Apple chip, M1 or newer (test version) | `ScreenRic-Mac-Apple.dmg` |
| Mac with an Intel chip (test version) | `ScreenRic-Mac-Intel.dmg` |

The Windows and macOS versions are signed by MUPUNU InformatiX with our own certificate (`packaging/certificate.pem`), which Microsoft and Apple
do not know. The system therefore still warns you the first time:

- **Windows:** click "More info", then "Run anyway".
- **macOS:** try to open ScreenRic once, then go to System Settings, Privacy & Security, and click "Open Anyway". macOS also asks
  for permission to record the screen; the computer's sound cannot be recorded there.

The Ubuntu package is signed too. To check it, download `ScreenRic-Ubuntu.deb.asc` and
[our public key](https://github.com/eversDevMbini280/ScreenRic/blob/main/packaging/ubuntu-key.asc), then run `gpg --import ubuntu-key.asc` and
`gpg --verify ScreenRic-Ubuntu.deb.asc ScreenRic-Ubuntu.deb`.

From this version on, ScreenRic tells you when a new version is out: click "Mettre à jour". On Ubuntu it also updates with the rest of the system.
(`Packages` and `InRelease` are only there for Ubuntu.)

Found a problem? [Tell us](https://github.com/eversDevMbini280/ScreenRic/issues). These versions include FFmpeg, which is under the GPL.
