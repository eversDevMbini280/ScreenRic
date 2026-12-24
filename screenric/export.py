"""Assemblage final avec FFmpeg."""
import subprocess
import tempfile
from pathlib import Path

from . import audio, ffmpeg

FPS = 30
FORMATS = {"original": "Taille d'origine", "1080p": "Full HD 1920 × 1080",
           "vertical": "Vertical 9:16 (1080 × 1920)"}


class Cancelled(Exception):
    pass


def output_size(project, fmt):
    return {"1080p": (1920, 1080), "vertical": (1080, 1920)}.get(fmt) or project.size


def build(project, fmt, sharpen, wav, images, output):
    """Arguments FFmpeg. `images` : PNG des cartons (par index) et des textes."""
    w, h = output_size(project, fmt)
    inputs, graph, labels = [], [], []
    begin = 0.0
    for i, c in enumerate(project.clips):
        # Compter en images entières évite tout décalage cumulé avec le son.
        frames = round((begin + c.duration) * FPS) - round(begin * FPS)
        begin += c.duration
        if frames < 1:
            continue
        n = len(labels)
        if c.kind == "card":
            inputs += ["-loop", 1, "-framerate", FPS, "-i", images["card", i]]
            chain = f"[{n}:v]"
        else:
            inputs += ["-ss", f"{c.start:.4f}", "-t", f"{c.duration + 0.5:.4f}",
                       "-i", project.path(project.sources[c.source].path)]
            chain = f"[{n}:v]fps={FPS}:start_time=0,"
            if sharpen:
                chain += "hqdn3d=1.5:1.5:3:3,"
            fit = f"scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2:flags=lanczos"
            if sharpen:
                fit += ",unsharp=5:5:0.7:3:3:0"
            if fmt == "vertical":
                graph.append(f"{chain}split[a{n}][b{n}]")
                graph.append(f"[a{n}]scale=270:480:force_original_aspect_ratio=increase,crop=270:480,"
                             f"gblur=sigma=12,eq=brightness=-0.12,scale={w}:{h}[bg{n}]")
                graph.append(f"[b{n}]{fit}[fg{n}]")
                chain = f"[bg{n}][fg{n}]overlay=(W-w)/2:(H-h)/2,"
            else:
                chain += f"{fit},pad={w}:{h}:-1:-1,"
        graph.append(f"{chain}setsar=1,format=yuv420p,tpad=stop=-1:stop_mode=clone,"
                     f"trim=end_frame={frames},setpts=PTS-STARTPTS[v{n}]")
        labels.append(f"[v{n}]")
    count = len(labels)
    graph.append(f"{''.join(labels)}concat=n={count}:v=1:a=0[base0]")
    last = 0
    for k, t in enumerate(project.texts):
        length = min(t.duration, project.duration - t.start)
        if length <= 0 or not t.text.strip():
            continue
        fade = min(0.3, length / 3)
        inputs += ["-loop", 1, "-framerate", FPS, "-t", f"{length:.3f}", "-i", images["text", k]]
        graph.append(f"[{count + last}:v]format=rgba,fade=in:d={fade:.3f}:alpha=1,"
                     f"fade=out:st={length - fade:.3f}:d={fade:.3f}:alpha=1,"
                     f"setpts=PTS+{t.start:.4f}/TB[t{k}]")
        graph.append(f"[base{last}][t{k}]overlay=eof_action=pass[base{last + 1}]")
        last += 1
    return ffmpeg.command(
        "-loglevel", "error", *inputs, "-i", wav, "-filter_complex", ";".join(graph),
        "-map", f"[base{last}]", "-map", f"{count + last}:a", "-r", FPS,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-progress", "pipe:1", output)


def export(project, output, fmt="original", sharpen=False, draw=None,
           progress=lambda f: None, cancelled=lambda: False):
    """Appel bloquant. `draw(item, taille, chemin)` dessine un carton ou un texte en PNG."""
    if not project.clips:
        raise ValueError("La timeline est vide.")
    output = Path(output)
    # Écrit à côté puis renomme : un export raté n'écrase jamais une vidéo existante.
    partial = output.with_name(output.stem + ".partiel.mp4")
    with tempfile.TemporaryDirectory(dir=project.folder) as tmp:
        tmp = Path(tmp)
        audio.write_wav(project, audio.prepare(project), tmp / "mix.wav")
        size, images = output_size(project, fmt), {}
        for kind, items in (("card", project.clips), ("text", project.texts)):
            for i, item in enumerate(items):
                if kind == "text" or item.kind == "card":
                    images[kind, i] = tmp / f"{kind}{i}.png"
                    draw(item, size, images[kind, i])
        with open(tmp / "log", "w+b") as log:
            p = subprocess.Popen(build(project, fmt, sharpen, tmp / "mix.wav", images, partial),
                                 stdout=subprocess.PIPE, stderr=log, text=True, **ffmpeg.FLAGS)
            try:
                for line in p.stdout:
                    if cancelled():
                        raise Cancelled
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.lstrip("-").isdigit():
                        progress(min(1.0, max(0.0, int(value) / 1e6 / project.duration)))
                if p.wait():
                    log.seek(0)
                    raise ffmpeg.FFmpegError(log.read().decode(errors="replace").strip()[-800:])
                partial.replace(output)
            finally:
                if p.poll() is None:
                    p.kill()
                    p.wait()
                p.stdout.close()
                partial.unlink(missing_ok=True)
    return output
