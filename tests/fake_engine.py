"""Prend la place de screenric/engine/omnivoice-tts : mêmes options, mêmes messages, mais aucun calcul."""
import json
import sys
import time
import wave
from pathlib import Path

folder, options = Path(sys.argv[1]), dict(zip(sys.argv[2::2], sys.argv[3::2], strict=True))
sys.stderr.reconfigure(encoding="utf-8")  # comme le vrai, même sous Windows
text = sys.stdin.buffer.read().decode()
said = Path(options["--ref-text"]).read_text(encoding="utf-8")
(folder / "demande.json").write_text(json.dumps({"text": text, "said": said, **options}), encoding="utf-8")
while (folder / "attends").exists():
    time.sleep(0.02)
if "échoue" in text:
    print("[OmniVoice] plus de mémoire", file=sys.stderr)
    sys.exit(1)
print("[TTS-Long] Chunked: 2 chunks, T_total=500 frames", file=sys.stderr)
for part in (1, 2):
    print(f"[TTS-Long] Chunk {part}/2: chars=20 T=250", file=sys.stderr)
    for step in (8, 16):
        print(f"[MaskGIT-Step] {step}/16 demask=4", file=sys.stderr, flush=True)
with wave.open(options["-o"], "wb") as w:
    w.setnchannels(1)
    w.setsampwidth(2)
    w.setframerate(24000)
    w.writeframes(b"\x00\x20\x00\xe0" * 24000)
