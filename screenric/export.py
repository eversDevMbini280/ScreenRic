"""Assemblage final avec FFmpeg."""
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from . import audio, ffmpeg
from .titles import span

FPS = 30
FORMATS = {"original": "Taille d'origine", "1080p": "Full HD 1920 × 1080",
           "vertical": "Vertical 9:16 (1080 × 1920)"}


class Cancelled(Exception):
    pass


def output_size(project, fmt):
    return {"1080p": (1920, 1080), "vertical": (1080, 1920)}.get(fmt) or project.size


def build(project, fmt, sharpen, wav, images, output):
    """Arguments FFmpeg. `images` : PNG des cartons, et images des textes (voir `_text_images`)."""
    w, h = output_size(project, fmt)
    inputs, graph, labels = [], [], []
    runs = []  # suites de morceaux sans transition : [étiquettes, images, transition, durée]
    order = [i for i, c in enumerate(project.clips) if c.duration * FPS >= 1]
    begin = 0.0
    for i, c in enumerate(project.clips):
        # Compter en images entières évite tout décalage cumulé avec le son.
        frames = round((begin + c.duration) * FPS) - round(begin * FPS)
        begin += c.duration
        if frames < 1:
            continue
        n = len(labels)
        # Le morceau sortant garde sa dernière image le temps de la transition suivante.
        follower = next((k for k in order if k > i), len(project.clips))
        extra = round(project.transition_at(follower) * FPS)
        lead = round(project.transition_at(i) * FPS) if n else 0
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
                     f"trim=end_frame={frames + extra},setpts=PTS-STARTPTS[v{n}]")
        labels.append(f"[v{n}]")
        if lead or not runs:
            runs.append([[], 0, c.transition, lead])
        runs[-1][0].append(f"[v{n}]")
        runs[-1][1] += frames
    count = len(labels)
    total = 0
    for k, (parts, frames, name, lead) in enumerate(runs):
        graph.append(f"{''.join(parts)}concat=n={len(parts)}:v=1:a=0,fps={FPS},settb=1/{FPS}[r{k}]")
        if k:
            graph.append(f"[x{k - 1}][r{k}]xfade=transition={name}:duration={lead / FPS:.4f}:"
                         f"offset={total / FPS:.4f},settb=1/{FPS}[x{k}]")
        else:
            graph.append(f"[r{k}]null[x{k}]")
        total += frames
    graph.append(f"[x{len(runs) - 1}]null[base0]")
    last, used = 0, count
    for k, t in enumerate(project.texts):
        if ("text", k) not in images:
            continue
        parts = []
        for source, frames in images["text", k]:
            loop = ["-loop", 1] if "%" not in str(source) else []
            inputs += [*loop, "-framerate", FPS, "-t", f"{frames / FPS:.4f}", "-i", source]
            parts.append(f"[{used}:v]")
            used += 1
        graph.append(f"{''.join(parts)}concat=n={len(parts)}:v=1:a=0,format=rgba,"
                     f"setpts=PTS+{t.start:.4f}/TB[t{k}]")
        graph.append(f"[base{last}][t{k}]overlay=eof_action=pass[base{last + 1}]")
        last += 1
    return ffmpeg.command(
        "-loglevel", "error", *inputs, "-i", wav, "-filter_complex", ";".join(graph),
        "-map", f"[base{last}]", "-map", f"{used}:a", "-r", FPS,
        "-c:v", "libx264", "-preset", "veryfast", "-crf", 20, "-pix_fmt", "yuv420p",
        "-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-progress", "pipe:1", output)


def _text_images(item, length, size, folder, draw):
    """Suite de (image ou série d'images, nombre d'images) : entrée, texte posé, sortie."""
    item = replace(item, duration=length)
    total, moving = max(1, round(length * FPS)), min(round(span(item) * FPS), round(length * FPS) // 2)
    first = moving if item.anim_in != "none" else 0
    final = moving if item.anim_out != "none" else 0
    parts = []
    for name, begin, frames in (("in", 0, first), ("out", total - final, final)):
        for f in range(frames):
            draw(item, size, folder / f"{name}{f:03}.png", (begin + f + 0.5) / FPS)
        if frames:
            parts.append((folder / f"{name}%03d.png", frames))
    if total > first + final:
        draw(item, size, folder / "hold.png")
        parts.insert(1 if first else 0, (folder / "hold.png", total - first - final))
    return parts


def export(project, output, fmt="original", sharpen=False, draw=None,
           progress=lambda f: None, cancelled=lambda: False):
    """Appel bloquant. `draw(item, taille, chemin[, instant])` dessine un carton ou un texte."""
    if not project.clips:
        raise ValueError("La timeline est vide.")
    output = Path(output)
    # Écrit à côté puis renomme : un export raté n'écrase jamais une vidéo existante.
    partial = output.with_name(output.stem + ".partiel.mp4")
    with tempfile.TemporaryDirectory(dir=project.folder) as tmp:
        tmp = Path(tmp)
        audio.write_wav(project, audio.prepare(project), tmp / "mix.wav")
        size, images = output_size(project, fmt), {}
        for i, c in enumerate(project.clips):
            if c.kind == "card":
                images["card", i] = tmp / f"card{i}.png"
                draw(c, size, images["card", i])
        for i, t in enumerate(project.texts):
            length = min(t.duration, project.duration - t.start)
            if length > 0 and t.text.strip():
                if cancelled():
                    raise Cancelled
                (tmp / f"text{i}").mkdir()
                images["text", i] = _text_images(t, length, size, tmp / f"text{i}", draw)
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
