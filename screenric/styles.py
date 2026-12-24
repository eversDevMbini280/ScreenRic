"""Modèles prêts à l'emploi : styles de texte, étiquettes et bandeaux d'interview."""


def _style(font="", **values):
    base = {"font": font, "spacing": 0, "bold": False, "italic": False, "color": "#FFFFFF", "color2": "",
            "color_angle": 90, "outline": 0, "outline_color": "#000000", "shadow": False, "glow": 0,
            "glow_color": "#FF3D9A", "depth": 0, "depth_color": "#000000", "box": False,
            "box_shape": "round", "box_color": "#150F26", "box_color2": "", "box_angle": 0,
            "box_opacity": 100, "box_radius": 25, "box_border": 0, "box_border_color": "#FFFFFF",
            "sub_size": 100, "sub_color": ""}
    return base | values


def _box(font, color, shape, box_color, **values):
    return _style(font, color=color, box=True, box_shape=shape, box_color=box_color, **values)


def _neon(font, color, glow, **values):
    return _style(font, color=color, glow=60, glow_color=glow, **values)


def _lower(font, shape, accent="#F5B921", sub_color="#FFFFFF", box_color="#12131A", **values):
    """Nom et fonction, en bas à gauche, qui se déploient puis se referment comme à la télévision."""
    place = {"position": "bottom", "align": "left", "size": 7, "sub_size": 50, "anim_in": "unfold",
             "anim_out": "unfold", "anim_time": 0.9, "bold": True}
    return _box(font, values.pop("color", "#FFFFFF"), shape, box_color, box_border_color=accent,
                sub_color=sub_color, box_radius=0) | place | values


# Bandeaux d'interview : qui parle, et sa fonction.
INTERVIEW = {
    "Cible dorée": _lower("Montserrat", "target"),
    "Ligne dorée": _lower("Montserrat", "cross"),
    "Trait doré": _lower("Montserrat", "side"),
    "Bande dorée": _lower("Montserrat", "band", anim_in="curtain", anim_out="curtain", sub_color="#150F26"),
    "Souligné fin": _lower("Raleway", "under", spacing=4),
    "Papier": _lower("Montserrat", "boxes", color="#12131A", sub_color="#12131A", box_color="#FFFFFF"),
    "Carré violet": _lower("Poppins", "square", anim_in="curtain", anim_out="curtain", accent="#7A2BE2", color="#12131A", sub_color="#5A5A66",
                           box_color="#FFFFFF"),
    "Losange rouge": _lower("Oswald", "diamond", anim_in="build", anim_out="build", accent="#E0194B"),
    "Équerre": _lower("Outfit", "hook", anim_in="build", anim_out="build"),
    "Journal TV": _lower("Archivo Black", "slab", accent="#FFFFFF", sub_color="#12131A", box_color="#C8102E",
                         bold=False),
    "Capsules": _lower("Poppins", "pills", anim_in="build", anim_out="build", accent="#FFFFFF", sub_color="#C2185B", box_color="#D81B60"),
    "Prestige": _lower("Cinzel", "gold", box_color="#C98A1B", box_color2="#FFE08A", color="#1B1405",
                       sub_color="#3A2C08"),
    "Direct bleu": _lower("Teko", "boxes", anim_in="curtain", anim_out="curtain", accent="#FFFFFF", sub_color="#0B3A8C", box_color="#1257D6",
                          box_color2="#19A7F0", size=9),
    "Trait néon": _lower("Outfit", "side", accent="#2EF2C8", sub_color="#2EF2C8"),
}

# Styles de texte : seulement les lettres, jamais ce qu'il y a derrière.
TEXT = {
    "Simples": {
        "Simple": _style(bold=True, color="#FBF7FF"),
        "Impact": _style("Anton", outline=8),
        "Titre net": _style("Bebas Neue", spacing=6, shadow=True),
        "Minimal": _style("Outfit", spacing=4),
        "Cinéma": _style("League Gothic", spacing=22, shadow=True),
        "Élégant": _style("Playfair Display", italic=True, shadow=True),
        "Luxe": _style("Cinzel", color="#F0D9A0", spacing=12),
        "Magazine": _style("Abril Fatface", shadow=True),
        "Journal": _style("Gloock", color="#F4EBDD", shadow=True),
        "Signature": _style("Great Vibes", shadow=True),
        "Carnet": _style("Caveat", bold=True, color="#FFF3C4", shadow=True),
        "Feutre": _style("Permanent Marker", color="#FF8A3D", outline=5),
    },
    "Dégradés": {
        "Couchant": _style("Montserrat", bold=True, color="#FFD43B", color2="#FF3D77"),
        "Océan": _style("Poppins", bold=True, color="#5EF2E0", color2="#2A6BFF"),
        "Or": _style("Cinzel", bold=True, color="#FFF0B3", color2="#C98A1B", shadow=True),
        "Argent": _style("Michroma", color="#FFFFFF", color2="#8E97A8", shadow=True),
        "Feu": _style("Anton", color="#FFE14D", color2="#F0260F", outline=5, outline_color="#3B0A05"),
        "Aurore": _style("Syne", bold=True, color="#7CFFB2", color2="#8A6CFF", color_angle=0),
        "Magenta": _style("Archivo Black", color="#FF9A3D", color2="#C026D3", color_angle=0),
        "Lavande": _style("Fredoka", bold=True, color="#F3D9FF", color2="#8A6CFF"),
        "Menthe": _style("Lexend", bold=True, color="#E4FFF1", color2="#1FBF83"),
        "Pêche": _style("Pacifico", color="#FFE3C2", color2="#FF6F7D", shadow=True),
        "Glace": _style("Bebas Neue", color="#FFFFFF", color2="#58C7FF", spacing=5, outline=4,
                        outline_color="#0B3A66"),
        "Royal": _style("Playfair Display", bold=True, color="#FFD9F2", color2="#7A2BE2", shadow=True),
    },
    "Néon": {
        "Néon rose": _neon("Pacifico", "#FFE6F3", "#FF2E93"),
        "Néon bleu": _neon("Outfit", "#E3F8FF", "#1EA7FF", bold=True),
        "Néon vert": _neon("Audiowide", "#E9FFE9", "#22E06B"),
        "Néon orange": _neon("Yellowtail", "#FFF1DC", "#FF7A1A"),
        "Néon violet": _neon("Orbitron", "#F4E8FF", "#9B4DFF"),
        "Enseigne": _neon("Monoton", "#D9F6FF", "#2EC4F0"),
        "Bar de nuit": _neon("Mr Dafoe", "#FFE9E9", "#FF2B2B"),
        "Hologramme": _neon("Syncopate", "#A8FFF4", "#00D5FF", color2="#FF9DF5", color_angle=0),
    },
    "Relief": {
        "Punch": _style("Bangers", color="#FFD43B", outline=9, shadow=True),
        "Bande dessinée": _style("Bangers", color="#FFFFFF", outline=6, depth=16, depth_color="#E3171B"),
        "Bloc": _style("Archivo Black", color="#FFFFFF", depth=18, depth_color="#3D6BFF"),
        "Arcade": _style("Press Start 2P", color="#FFE14D", color2="#FF7A1A", depth=14, depth_color="#7A1FA2"),
        "Jeu vidéo": _style("Press Start 2P", color="#37D67A", outline=8),
        "Bonbon": _style("Cherry Bomb One", color="#FF5FA8", outline=10, outline_color="#FFFFFF"),
        "Autocollant": _style("Lilita One", color="#3D6BFF", outline=12, outline_color="#FFFFFF", shadow=True),
        "Rétro": _style("Shrikhand", color="#FFB25E", outline=6, outline_color="#5A1E3C", shadow=True),
        "Années 80": _style("Mr Dafoe", color="#FFFFFF", color2="#FF5FD2", depth=10, depth_color="#3B1C8C"),
        "Affiche": _style("Bowlby One", color="#FFF1D6", depth=14, depth_color="#D9480F"),
        "Dessin animé": _style("Luckiest Guy", color="#FFE14D", color2="#FF9A1F", outline=8,
                               outline_color="#1D2A6B", depth=10, depth_color="#1D2A6B"),
        "Chewing-gum": _style("Chewy", color="#FFC2E2", color2="#FF4FA0", outline=7, outline_color="#7A1450"),
    },
}

# Étiquettes prêtes : une forme et des lettres assorties.
LABELS = {
    "Classique": _style(bold=True, color="#FBF7FF", box=True, box_opacity=84),
    "Surligné": _box("Montserrat", "#000000", "round", "#FFD43B", bold=True, box_radius=0),
    "Bandeau": _box("Archivo Black", "#FFFFFF", "round", "#E3171B", box_radius=0),
    "Pilule": _box("Poppins", "#FFFFFF", "pill", "#FF4D8D", box_color2="#8A4DFF", bold=True),
    "Bulle": _box("Fredoka", "#150F26", "bubble", "#FFFFFF", bold=True),
    "Nuage": _box("Sniglet", "#3D6BFF", "cloud", "#FFFFFF"),
    "Sport": _box("Teko", "#FFFFFF", "slant", "#E3171B", box_color2="#7A0A12", bold=True, spacing=4),
    "Hexagone": _box("Orbitron", "#FFFFFF", "hex", "#1746D1", box_color2="#12B5CB", bold=True),
    "Direction": _box("Lexend", "#0B2A14", "arrow", "#37D67A", bold=True),
    "Prix": _box("Lilita One", "#FFFFFF", "tag", "#E8590C"),
    "Promo": _box("Bangers", "#FFFFFF", "burst", "#E3171B", outline=5, outline_color="#5A0508"),
    "Ruban": _box("Playfair Display", "#FFFFFF", "ribbon", "#B3123F", bold=True),
    "Bannière": _box("Cinzel", "#FFF3D1", "banner", "#7A1FA2", bold=True),
    "Ticket": _box("Special Elite", "#3A2412", "ticket", "#F7DDA4"),
    "Timbre": _box("Abril Fatface", "#B3123F", "stamp", "#FFF8EC"),
    "Pellicule": _box("Bebas Neue", "#FFFFFF", "film", "#111111", spacing=8),
    "Fenêtre": _box("Space Mono", "#1D2026", "window", "#EDEFF5", box_border_color="#FF5F57"),
    "Post-it": _box("Patrick Hand", "#3A3000", "note", "#FFE45E"),
    "Papier déchiré": _box("Homemade Apple", "#2B2B2B", "torn", "#FBF6EA"),
    "Machine": _box("Special Elite", "#150F26", "round", "#F4EBDD", box_radius=0),
    "Pinceau": _box("Permanent Marker", "#FFFFFF", "brush", "#E3171B"),
    "Vagues": _box("Boogaloo", "#FFFFFF", "wave", "#1EA7FF", box_color2="#2BD9C0"),
    "Marqueur": _box("Montserrat", "#FFFFFF", "marker", "#FF3D77", bold=True),
    "Souligné": _box("Outfit", "#FFFFFF", "underline", "#FFD43B", box_color2="#FF3D77", bold=True),
    "Générique": _box("Josefin Sans", "#FFFFFF", "lines", "#FFFFFF", spacing=14),
    "Info": _box("Oswald", "#FFFFFF", "bar", "#12172B", box_opacity=88, box_border_color="#E3171B"),
    "Décalé": _box("Space Grotesk", "#150F26", "offset", "#FFFFFF", bold=True, box_radius=0,
                   box_border_color="#8A6CFF"),
    "Cadre": _box("Raleway", "#FFFFFF", "frame", "#FFFFFF", box_radius=0, spacing=10),
    "Crochets": _box("Syncopate", "#FFFFFF", "corners", "#4FE0C6"),
    "Verre": _box("Urbanist", "#FFFFFF", "round", "#FFFFFF", box_opacity=24, box_radius=60, box_border=2, bold=True),
    "Futur": _box("Orbitron", "#2EC4F0", "bevel", "#0B1030", spacing=8, box_opacity=80, box_border=4,
                  box_border_color="#2EC4F0"),
}


def _letters(style):
    return {k: v for k, v in style.items() if not k.startswith(("box", "sub_"))}


TEXT = {group: {name: _letters(style) for name, style in looks.items()} for group, looks in TEXT.items()}
STYLES = {name: style for looks in TEXT.values() for name, style in looks.items()}
