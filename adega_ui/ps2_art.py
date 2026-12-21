"""Small original landscape prints, deterministic per title. No remote images."""

from functools import lru_cache
import random
from gi.repository import GdkPixbuf, GLib


@lru_cache(maxsize=14)
def artwork(file, stamp, width, title):
    height = int(width * 1.43)
    if file:
        try:
            fmt, w, h = GdkPixbuf.Pixbuf.get_file_info(str(file))
            if fmt and fmt.get_name() in ("jpeg", "png") and w * h <= 16000000:
                return GdkPixbuf.Pixbuf.new_from_file_at_scale(
                    str(file), width, height, True
                )
        except (GLib.Error, OSError):
            pass
    rng = random.Random(title)
    sky, horizon = rng.choice(
        [
            ("#342742", "#ee9a65"),
            ("#442029", "#ee7746"),
            ("#213638", "#ddc38c"),
            ("#233149", "#e49582"),
            ("#492924", "#f5bd64"),
        ]
    )
    x, y = rng.randint(53, 147), rng.randint(86, 148)
    svg = f"""<svg xmlns="http://www.w3.org/2000/svg" width="200" height="286">
    <defs><linearGradient id="sky" x2="0%" y2="100%"><stop stop-color="{sky}"/><stop offset=".62" stop-color="{horizon}"/><stop offset="1" stop-color="#1c1410"/></linearGradient></defs>
    <rect width="200" height="286" fill="url(#sky)"/>
    <circle cx="{x}" cy="{y}" r="44" fill="#ffe3a8"/>
    <circle cx="{x}" cy="{y}" r="50" stroke="#ffe3a8" stroke-opacity=".6" fill="none"/>"""
    for _ in range(38):
        svg += f'<circle cx="{rng.randrange(200)}" cy="{rng.randrange(95)}" r=".7" fill="#fff3cd"/>'
    for i in range(5):
        points = " ".join(
            f"{j},{rng.randrange(98,170)+i*24}" for j in range(0, 201, 40)
        )
        svg += f'<polygon points="0,286 {points} 200,286" fill="{sky if i<3 else "#160f0c"}" opacity="{.28+i*.17}"/>'
    svg += """<path d="M12 12H188V274H12Z M72 252H95 M105 252H128 M96 252L100 248L104 252L100 256Z" stroke="#fed292" stroke-opacity=".7" fill="none"/></svg>"""
    loader = GdkPixbuf.PixbufLoader.new_with_type("svg")
    loader.set_size(width, height)
    loader.write(svg.encode())
    loader.close()
    return loader.get_pixbuf()
