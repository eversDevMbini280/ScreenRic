Light screen recorder with a built-in video editor.

**New in 0.4.4**

- **Bluetooth earphones work on Ubuntu 26.04.** ScreenRic did not see them, and the sound came out of the computer instead.

**New in 0.4.3**

- **Speed, tone and intonation are now right under "Créer la voix off"**, on the same page as the text.
- **The sound follows your earphones.** Wireless earphones connected after opening a video are now used, even while listening.
- **Clicks always work.** A stuck arrow key could block the buttons of "Voix off".

**New in 0.4.2**

- **Change the voice: speed, tone and intonation.** It applies at once, even to a text already
  read. If a voice sounds flat, raise "Intonation".
- **Hear the beginning at once.** With a long text, "Écouter le début" plays the first sentences while the rest is being prepared.
- **The time left is shown**, instead of a bar with no explanation.
- The button "Lire" is now called **"Créer la voix off"**: it makes the voice, then you listen and add it to the video.

**New in 0.4.1**

- **Voice-over while the voice installs:** pick a voice, type your text or record your sample at once. The reading waits for the end,
  and creating your voice waits for the noise cleaner, which comes first. The page shows how far the installation is.
- **Hear a voice before choosing it.** The sound always follows the chosen voice, and coming back to a voice that already read your
  text is instant.
- **"Mes voix"** lists your cloned voices: listen, use or delete them.
- **Export:** the three levels are now called "Compression".

**New in 0.4.0**

- **Voice-over:** in the editor, click "Voix off". Type a text, or choose the texts of the video, and a voice reads it: your own,
  cloned from a short sample, or one of four ready-made voices. Everything runs on your computer. No commercial use of these voices.
- **Compress a video or a picture:** click "Compresser" on the home page. You see the expected size first, and the original is never
  touched. The export window can also make a lighter video.
- **Cleaner microphone:** "Améliorer ma voix" removes noise much better.
- **Recordings that no longer freeze** on Ubuntu.
- The first start downloads the voice tools (about 700 MB, once). You can use ScreenRic meanwhile.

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

Since 0.3.0, ScreenRic tells you when a new version is out: click "Mettre à jour". On Ubuntu it also updates with the rest of the system.
(`Packages` and `InRelease` are only there for Ubuntu.)

Found a problem? [Tell us](https://github.com/eversDevMbini280/ScreenRic/issues). These versions include FFmpeg, which is under the GPL.
