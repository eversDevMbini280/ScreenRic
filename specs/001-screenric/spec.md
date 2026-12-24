# Spécification : ScreenRic

**Statut** : v0.1 | **Créée le** : 2026-12-24

Enregistreur d'écran de bureau, léger, avec montage intégré. Il capture l'écran, le micro
et le son de l'ordinateur, puis permet de couper, sonoriser, titrer et exporter.

## Clarifications (session du 2026-12-24)

- Q : Quel usage ? → R : démos de réalisations, tutos, webcam, réseaux sociaux, réunions, cours, films.
- Q : Quel niveau de montage ? → R : simple et fluide (une piste vidéo, une piste texte, sons séparés).
- Q : Comment améliorer la voix ? → R : un bouton, puis des réglages.
- Q : Quel nom ? → R : ScreenRic.

## Parcours utilisateur

1. **Enregistrer (P1)** : je choisis micro, son du PC et webcam, je lance ; une barre flottante
   déplaçable permet pause, reprise et arrêt. L'éditeur s'ouvre à la fin.
2. **Monter (P1)** : je coupe, supprime, raccourcis et déplace des morceaux, avec annulation.
3. **Soigner le son (P1)** : « Améliorer ma voix » réduit le bruit, clarifie et égalise ;
   micro, son du PC et musique ont chacun leur volume.
4. **Habiller (P2)** : j'ajoute des titres, des cartons de transition et de la musique.
   Chaque titre a sa police, ses couleurs, son étiquette et ses animations ; une transition peut
   relier deux morceaux ; le son d'un morceau peut être fondu, ou séparé puis découpé.
5. **Exporter (P1)** : MP4 au format d'origine, 1080p ou vertical 9:16, avec netteté en option.

## Exigences

- **FR-001** : micro et son du PC sont enregistrés sur deux pistes séparées.
- **FR-002** : pause et reprise ne laissent aucun temps mort dans la vidéo.
- **FR-003** : un arrêt brutal ne doit pas rendre l'enregistrement illisible (conteneur Matroska).
- **FR-004** : l'enregistrement s'arrête proprement avant que le disque soit plein.
- **FR-005** : le montage ne modifie jamais les fichiers d'origine.
- **FR-006** : le son entendu dans l'aperçu est celui de l'export (même mixeur).
- **FR-007** : tout reste sur la machine, sans compte ni réseau.

## Critères de réussite

- **SC-001** : utilisable sur un PC de 2015 avec 8 Go de RAM.
- **SC-002** : décalage image/son inférieur à 100 ms après export.
- **SC-003** : la durée exportée correspond à la timeline à 0,1 s près.

## Hors périmètre v0.1

Multipiste vidéo, transitions animées, filtres de couleur, sous-titres automatiques.
