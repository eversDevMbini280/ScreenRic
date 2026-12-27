"""Prend la place de screenric/engine/omnivoice-tts : mêmes options, mêmes messages, mais aucun calcul."""
import json
import sys
import time
from pathlib import Path

folder, words = Path(sys.argv[1]), sys.argv[2:]
words.remove("--stream-by-line")
options = dict(zip(words[::2], words[1::2], strict=True))
sys.stderr.reconfigure(encoding="utf-8")  # comme le vrai, même sous Windows
text = sys.stdin.buffer.read().decode()
said = Path(options["--ref-text"]).read_text(encoding="utf-8")
(folder / "demande.json").write_text(json.dumps({"text": text, "said": said, **options}), encoding="utf-8")
while (folder / "attends").exists():
    time.sleep(0.02)
if "échoue" in text:
    print("[OmniVoice] plus de mémoire", file=sys.stderr)
    sys.exit(1)
header = b"RIFF\xff\xff\xff\x7fWAVEfmt " + bytes(20) + b"data\xff\xff\xff\x7f"  # 44 octets, comme le vrai
for i, line in enumerate(text.splitlines()):
    sys.stdout.buffer.write(header)
    sys.stdout.buffer.flush()
    while i and (folder / "attends la suite").exists():
        time.sleep(0.02)
    print("[TTS] Reference: encoded to [K=8, T=113] codes", file=sys.stderr)
    print("[TTS-Stream] Chunked: 2 chunks, T_total=500 frames", file=sys.stderr)
    for part in (1, 2):
        print(f"[TTS-Stream] Chunk {part}/2: chars=20 T=250", file=sys.stderr)
        for step in (8, 16):
            print(f"[MaskGIT-Step] {step}/16 demask=4", file=sys.stderr, flush=True)
    if "coupe" not in line:
        sys.stdout.buffer.write(b"\x00\x20\x00\xe0" * 24000)
    sys.stdout.buffer.flush()
