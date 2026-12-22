"""Illustrations de la une : photos libres (licence Unsplash), choisies par famille de risque.

Ce sont des illustrations génériques, sans lien avec les publications citées : les
images des médias ne sont pas reprises (droits d'auteur)."""

# (fichier, auteur, profil Unsplash, texte alternatif)
PHOTOS = {
    "a1": ("Andrew Stutesman", "drwmrk", "Carte du monde piquée d'épingles de couleur."),
    "a2": ("The New York Public Library", "nypl", "Carte ancienne du monde."),
    "b1": ("Paul Marsan", "pmarsan", "Policiers français dans une rue."),
    "b2": ("ev", "ev", "Policiers en tenue de maintien de l'ordre, en noir et blanc."),
    "c1": ("Markus Spiske", "markusspiske", "Code informatique vert sur fond noir."),
    "c2": ("Mika Baumeister", "kommumikation", "Écran d'ordinateur affichant du code."),
    "d1": ("Robin Worrall", "robin_rednine", "Mains tenant des smartphones."),
    "d2": ("dole777", "dole777", "Applications de réseaux sociaux sur un smartphone."),
    "e1": ("Sébastien Ramage", "ramagesebastien", "Manifestants avec pancartes à Paris."),
    "e2": ("Glen Carrie", "glencarrie", "Lettres formant le mot VOTE."),
    "f1": ("Mat Napo", "matnapo", "Cortège de manifestants dans une rue de Paris."),
    "f2": ("Pierre-Louis Mièze", "plmieze", "Forces de l'ordre avec boucliers derrière un fumigène."),
    "g1": ("Andrew Hall", "andrew_hall", "Pylônes et lignes à haute tension."),
    "g2": ("Insaanu Studio", "insaanustudio", "Carte du monde en relief bleu et blanc."),
    "h1": ("Markus Spiske", "markusspiske", "Billets en euros dans une enveloppe."),
    "h2": ("Ibrahim Boran", "ibrahimboran", "Billets en euros de différentes valeurs."),
    "i1": ("Arnaud Jaegers", "ajaegers", "Une enveloppe glissée dans une urne transparente."),
    "i2": ("Element5 Digital", "element5digital", "Autocollants de vote sur une table."),
    "j1": ("Sasun Bughdaryan", "sasun1990", "Marteau de juge et livre ouvert."),
    "j2": ("Tingey Injury Law Firm", "tingeyinjurylawfirm", "Marteau de juge en bois."),
}
FALLBACK = ["i1", "e2", "i2"]


def _file(key: str) -> str:
    return "/static/img/urne.webp" if key == "i1" else f"/static/img/r-{key}.webp"


def photos_for(articles) -> list[dict]:
    """Une photo par article, différente pour chacun, selon sa famille de risque."""
    used: set[str] = set()
    out = []
    for a in articles:
        theme = (a.get("theme") if hasattr(a, "get") else a["theme"]) or ""
        cands = [f"{theme.lower()}1", f"{theme.lower()}2"] if theme else []
        cands += FALLBACK + list(PHOTOS)
        key = next(k for k in cands if k in PHOTOS and k not in used) if len(used) < len(PHOTOS) else "i1"
        used.add(key)
        author, handle, alt = PHOTOS[key]
        out.append({"src": _file(key), "author": author, "url": f"https://unsplash.com/@{handle}", "alt": alt})
    return out


def credits() -> list[dict]:
    seen, out = set(), []
    for author, handle, _ in PHOTOS.values():
        if handle not in seen:
            seen.add(handle)
            out.append({"author": author, "url": f"https://unsplash.com/@{handle}"})
    return out
