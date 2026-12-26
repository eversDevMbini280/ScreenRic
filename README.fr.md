<div align="center">

# ScreenRic

**Enregistre ton écran, ta voix et le son du PC. Monte ta vidéo au même endroit.**

Gratuit, libre, et tout reste sur ta machine.

[English](README.md) · [Installer](#installer) · [Contribuer](CONTRIBUTING.md)

![Éditeur de ScreenRic](docs/editor.png)

</div>

ScreenRic est né d'une frustration : sur Ubuntu, je perdais le son quand j'enregistrais mon écran.
Il garde **deux pistes séparées** : tu peux baisser la musique sans toucher à ta voix, ou
nettoyer ton micro sans abîmer le reste.

## Ce que tu peux faire

- **Enregistrer** l'écran, une fenêtre ou une zone que tu traces, avec le micro, le son du PC et ta webcam dans une bulle.
- **Garder la main** avec une petite barre flottante : pause, reprise, arrêt.
- **Monter** : couper, supprimer, raccourcir, déplacer, annuler. Tes fichiers d'origine restent intacts.
- **Ne garder que ta voix** : un bouton retire le ventilateur, la rue ou le clavier derrière toi, puis égalise le volume.
- **Habiller** : titres animés (27 animations), 44 styles de texte, 31 étiquettes prêtes, 14 bandeaux d’interview, dégradés, 110 polices libres (et les tiennes),
  contours, étiquettes, cartons, photos.
- **Enchaîner** : 66 transitions entre les morceaux, montrées à l'écran comme dans la vidéo finale.
- **Travailler le son** : musique, volume et fondus tirés à la souris, micro et son du PC réglés à part.
- **Suivre le rythme** : les temps de la musique sont trouvés tout seuls, et les coupes se calent dessus.
- **Voix off** : tape un texte, ou choisis ceux de la vidéo, et ta voix clonée ou une voix prête le lit pendant que les phrases s'affichent.
  Tout se passe sur ton ordinateur, sans autre logiciel ni compte. Au premier démarrage, ScreenRic
  télécharge tout seul ce qu'il faut (environ 700 Mo, une seule fois). Le modèle de voix interdit l'usage commercial.
- **Exporter** en MP4 : taille d'origine, Full HD ou vertical 9:16, très nette ou plus légère.
- **Compresser** n'importe quelle vidéo ou image de ton ordinateur : trois choix, le poids annoncé avant, et une copie plus légère.
  L'original n'est jamais touché.

![Accueil de ScreenRic](docs/home.png)

## Installer

### Linux

Testé sur Ubuntu 26.04 (GNOME, Wayland). Télécharge
[ScreenRic-Ubuntu.deb](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Ubuntu.deb)
et ouvre-le avec le Centre d'applications, ou lance dans le dossier où il se trouve :

```bash
sudo apt install ./ScreenRic-Ubuntu.deb
```

Depuis le code :

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
./install.sh
```

ScreenRic apparaît ensuite dans tes applications. Pour le retirer : `./install.sh --remove`.

### Windows et macOS

Le montage et l'export utilisent le même code partout. **La capture y est expérimentale** : elle est
écrite, mais n'a pas encore été essayée sur de vraies machines. Si tu en as une, ton retour est précieux.

- Windows 10 ou 11 : [ScreenRic-Windows.exe](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Windows.exe). Si Windows prévient : « Informations complémentaires », puis « Exécuter quand même ».
- Mac à puce Apple : [ScreenRic-Mac-Apple.dmg](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Mac-Apple.dmg). Puce Intel :
  [ScreenRic-Mac-Intel.dmg](https://github.com/eversDevMbini280/ScreenRic/releases/latest/download/ScreenRic-Mac-Intel.dmg). L'ouvrir une fois, puis l'autoriser dans Réglages Système, Confidentialité et sécurité.

Au démarrage, ScreenRic regarde sur GitHub s'il existe une nouvelle version, et affiche alors un bouton de mise à jour. Rien sur toi n'est envoyé.

Ou depuis le code, avec Python 3.10 ou plus récent :

```bash
git clone https://github.com/eversDevMbini280/ScreenRic.git
cd ScreenRic
pip install .
python -m screenric
```

## Où en est chaque système

| | Linux | Windows | macOS |
|---|---|---|---|
| Écran entier | oui | à tester | à tester |
| Zone choisie | oui | à tester | à tester |
| Une seule fenêtre | oui | pas encore | pas encore |
| Micro | oui | à tester | à tester |
| Son du PC | oui | à tester | non (pilote virtuel requis) |
| Montage et export | oui | à tester | à tester |

## Raccourcis de l'éditeur

| Touche | Action |
|---|---|
| `Espace` | Lecture ou pause |
| `S` | Couper à la tête de lecture |
| `Suppr` | Supprimer la sélection |
| `←` `→` | Une image en arrière ou en avant (avec `Maj` : une seconde) |
| `Ctrl` + molette | Zoomer dans la timeline |
| `Ctrl+Z` / `Ctrl+Maj+Z` | Annuler / rétablir |

## Bon à savoir

- Sous Linux, la barre flottante et la bulle webcam sont filmées si tu enregistres l'écran entier.
  La barre devient presque transparente quand tu ne la survoles pas ; place-la dans un coin.
- Si tu enregistres une seule fenêtre, la bulle webcam n'apparaît pas dans la vidéo.
- L'enregistrement s'arrête tout seul quand il ne reste que 1 Go sur le disque.
- Les projets sont dans `Vidéos/ScreenRic`.

## Fais-en ta propre version

Le code est court, en Python, et sous licence MIT : fork, change les couleurs, ajoute ta fonction,
publie ta variante. Quelques chantiers ouverts :

- [ ] Essayer et corriger la capture sous Windows et macOS
- [ ] Baisser la musique automatiquement quand tu parles
- [ ] Sous-titres automatiques, en local
- [ ] Interface en anglais et dans d'autres langues
- [ ] Paquets prêts à l'emploi (Flatpak, .exe, .dmg)

Le [guide de contribution](CONTRIBUTING.md) explique comment démarrer.

## Construit avec

[Qt pour Python](https://doc.qt.io/qtforpython/), [FFmpeg](https://ffmpeg.org/),
[GStreamer](https://gstreamer.freedesktop.org/) et [PipeWire](https://pipewire.org/).

Développé par **MUPUNU InformatiX**, avec l'aide de [Claude](https://claude.com/claude-code), l'assistant IA
d'Anthropic. Licence [MIT](LICENSE) : tu peux tout modifier, en gardant la
mention de copyright.
