"""Assemblage final avec FFmpeg."""
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

from . import audio, ffmpeg, transitions
from .denoise import Cancelled
from .titles import span

FPS = 30
FORMATS = {"original": "Taille d'origine", "1080p": "Full HD 1920 × 1080",
           "vertical": "Vertical 9:16 (1080 × 1920)"}


def output_size(project, fmt):
    return {"1080p": (1920, 1080), "vertical": (1080, 1920)}.get(fmt) or project.size


def _plan(project):
    """(index, morceau, images, images de transition). Compter en images entières évite tout
    décalage cumulé avec le son."""
    plan, begin = [], 0.0
    for i, c in enumerate(project.clips):
        frames = round((begin + c.duration) * FPS) - round(begin * FPS)
        begin += c.duration
        if frames:
            lead = min(frames, round(project.transition_at(i) * FPS)) if plan else 0
            plan.append((i, c, frames, lead))
    return plan


def _picture(project, c, n, fmt, sharpen, card, first, count):
    """(entrée, filtres) donnant `count` images de c à partir de la `first`-ième, dans [v{n}]."""
    w, h = output_size(project, fmt)
    graph = []
    if c.kind == "card":
        inputs = ["-loop", 1, "-framerate", FPS, "-i", card]
        chain = f"[{n}:v]"
    else:
        inputs = ["-ss", f"{c.start + first / FPS:.4f}", "-t", f"{count / FPS + 0.5:.4f}",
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
                 f"trim=end_frame={count},setpts=PTS-STARTPTS[v{n}]")
    return inputs, graph


def _raw(project, c, fmt, sharpen, card, first, count):
    """Images brutes d'un morceau, telles qu'elles seront dans la vidéo finale."""
    inputs, graph = _picture(project, c, 0, fmt, sharpen, card, first, count)
    graph.append(f"[v0]scale=in_color_matrix={_colours(project, c)[1]}:in_range=tv,format=bgra[out]")
    return ffmpeg.command("-loglevel", "error", *inputs, "-filter_complex", ";".join(graph),
                          "-map", "[out]", "-f", "rawvideo", "-")


def _colours(project, c):
    """(étiquette du fichier, conversion à employer). Sans étiquette, l'usage dépend de la hauteur."""
    if c.kind == "card":
        return "unknown", "bt601"
    info = ffmpeg.probe(project.path(project.sources[c.source].path))
    return info["matrix"], {"bt709": "bt709", "bt470bg": "bt601", "smpte170m": "bt601",
                            "bt2020nc": "bt2020"}.get(info["matrix"],
                                                      "bt709" if info["height"] > 576 else "bt601")


def _join(project, fmt, sharpen, before, item, cards, path):
    """Écrit les images d'une transition, qui remplaceront le début du morceau entrant."""
    i, c, _frames, lead = item
    k, old, old_frames, _ = before
    w, h = size = output_size(project, fmt)
    tail = min(8, old_frames)
    last = ffmpeg.output(_raw(project, old, fmt, sharpen, cards.get(k), old_frames - tail, tail))[-w * h * 4:]
    reader = subprocess.Popen(_raw(project, c, fmt, sharpen, cards.get(i), 0, lead),
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **ffmpeg.FLAGS)
    writer = subprocess.Popen(ffmpeg.command(
        "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "bgra", "-s", f"{w}x{h}", "-r", FPS, "-i", "-",
        "-vf", f"scale=out_color_matrix={_colours(project, c)[1]}:out_range=tv,format=yuv420p", "-c:v", "libx264",
        "-preset", "ultrafast", "-crf", 5, path), stdin=subprocess.PIPE, **ffmpeg.FLAGS)
    try:
        for f in range(lead):
            image = reader.stdout.read(w * h * 4)
            if len(image) < w * h * 4 or len(last) < w * h * 4:
                raise ffmpeg.FFmpegError("Une image de transition est illisible.")
            writer.stdin.write(transitions.blend(c.transition, f / lead, size, last, image))
        writer.stdin.close()
        if writer.wait():
            raise ffmpeg.FFmpegError("Une transition n'a pas pu être écrite.")
    finally:
        for p in (reader, writer):
            if p.poll() is None:
                p.kill()
                p.wait()
        reader.stdout.close()


def build(project, fmt, sharpen, wav, images, output):
    """Arguments FFmpeg. `images` : PNG des cartons, images des textes (voir `_text_images`),
    et petites vidéos des transitions."""
    inputs, graph, count = [], [], 0
    for i, c, frames, lead in _plan(project):
        if lead:
            inputs += ["-i", images["join", i]]
            # Même étiquette que le morceau : sinon FFmpeg reteinte ces images pour les raccorder.
            graph.append(f"[{count}:v]setparams=colorspace={_colours(project, c)[0]}:color_primaries=unknown:"
                         f"color_trc=unknown,setsar=1,format=yuv420p,setpts=PTS-STARTPTS[v{count}]")
            count += 1
        if frames > lead:
            more, chain = _picture(project, c, count, fmt, sharpen, images.get(("card", i)),
                                   lead, frames - lead)
            inputs += more
            graph += chain
            count += 1
    graph.append(f"{''.join(f'[v{n}]' for n in range(count))}concat=n={count}:v=1:a=0[base0]")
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
        audio.write_wav(project, audio.prepare(project, cancelled=cancelled), tmp / "mix.wav")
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
        plan = _plan(project)
        cards = {i: path for (kind, i), path in images.items() if kind == "card"}
        joins = [(a, b) for a, b in zip(plan, plan[1:], strict=False) if b[3]]
        share = 0.4 if joins else 0.0  # part de l'avancement prise par les transitions
        for n, (a, b) in enumerate(joins):
            if cancelled():
                raise Cancelled
            images["join", b[0]] = tmp / f"join{b[0]}.mkv"
            _join(project, fmt, sharpen, a, b, cards, images["join", b[0]])
            progress(share * (n + 1) / len(joins))
        with open(tmp / "log", "w+b") as log:
            p = subprocess.Popen(build(project, fmt, sharpen, tmp / "mix.wav", images, partial),
                                 stdout=subprocess.PIPE, stderr=log, text=True, **ffmpeg.FLAGS)
            try:
                for line in p.stdout:
                    if cancelled():
                        raise Cancelled
                    key, _, value = line.strip().partition("=")
                    if key == "out_time_us" and value.lstrip("-").isdigit():
                        done = min(1.0, max(0.0, int(value) / 1e6 / project.duration))
                        progress(share + (1 - share) * done)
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
