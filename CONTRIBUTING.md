# Contribuer à ScreenRic

Toutes les contributions comptent : code, tests sur ta machine, traduction, idées, design.
Français et anglais sont les bienvenus. *English issues and pull requests are welcome.*

## Lancer le projet

**Linux**

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
/usr/bin/python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e ".[dev]"
.venv/bin/python -s -m screenric
```

**Windows et macOS**

```bash
python -m venv .venv
# Windows : .venv\Scripts\activate    macOS : source .venv/bin/activate
pip install -e ".[dev]"
python -m screenric
```

## Tester

```bash
python -m pytest
```

Les tests créent leurs propres vidéos et n'enregistrent jamais ton écran ni ton micro.

## Où se trouve quoi

| Fichier | Rôle |
|---|---|
| `screenric/project.py` | Le montage : morceaux, textes, sons, annulation. Sans Qt, facile à tester. |
| `screenric/audio.py` | Amélioration de la voix et mixage, communs à l'aperçu et à l'export. |
| `screenric/export.py` | Construction de la commande FFmpeg. |
| `screenric/capture/linux.py` | Capture par portail, PipeWire et GStreamer. |
| `screenric/capture/generic.py` | Capture Windows et macOS, à éprouver. |
| `screenric/ui/` | Accueil, barre flottante, éditeur, timeline. |
| `specs/` | Ce que l'application doit faire, et pourquoi. |

## Proposer un changement

1. Fais un fork et crée une branche.
2. Garde un sujet par pull request, avec un test si le comportement change.
3. Pour une grosse idée, ouvre d'abord une issue : on en parle avant que tu y passes du temps.

Deux principes : **rester léger** (un PC de 2015 avec 8 Go doit suivre) et **tout garder en local**
(ni compte, ni envoi de données).
