"""Process-local fonts, GTK3 styles and cached illustrations."""
import ctypes
import re
from functools import lru_cache
from pathlib import Path
from gi.repository import GdkPixbuf, GLib
from .catalog import APPS, PAGES

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / 'assets'
MOTION = 210
GOLD = '#e8c88c'


def load_fonts():
    try:
        fc = ctypes.CDLL('libfontconfig.so.1')
        add = fc.FcConfigAppFontAddFile
        add.argtypes = (ctypes.c_void_p, ctypes.c_char_p)
        add.restype = ctypes.c_int
        for font in sorted((ASSETS / 'type').glob('*.ttf')):
            add(None, bytes(font))
    except (OSError, AttributeError):
        pass  # The theme also specifies system fallbacks.


@lru_cache(maxsize=48)
def picture(name, size, colour):
    try:
        path = ASSETS / ('arch.svg' if name == 'arch' else f'art/{name}.svg')
        svg = path.read_text().replace('#ffffff', colour)
        loader = GdkPixbuf.PixbufLoader.new_with_type('svg')
        loader.set_size(size, size)
        loader.write(svg.encode())
        loader.close()
        return loader.get_pixbuf()
    except (GLib.Error, OSError, UnicodeError):
        return None


def set_image(image, name, size, colour):
    image.set_from_pixbuf(picture(name, size, colour))


def stylesheet(scale, home_scene='sala'):
    def px(size):
        return f'{round(size * scale)}px'

    css = (ROOT / 'theme.css').read_text()
    css = re.sub(r'(\d+)u\b', lambda m: px(int(m[1])), css)
    for page, (_, scene, *_) in PAGES.items():
        if page == 'Home' and home_scene in ('sala','cinema','musica','xadrez'):
            scene = home_scene
        path = ASSETS / 'scenes' / (scene + '.jpg')
        photo = f', url("{path.as_uri()}")' if path.is_file() else ''
        css += f"""
        .scene.{page} {{
          background-image:
            linear-gradient(to bottom, rgba(16,10,7,.82), rgba(16,10,7,.04) 36%, rgba(20,14,11,.05) 58%, #140e0b 100%),
            linear-gradient(to right, rgba(20,14,11,.98), rgba(20,14,11,.80) 31%, rgba(20,14,11,.02) 78%){photo};
        }}
        """
    for key, (_, _, _, start, end, _, _) in APPS.items():
        css += f"""
        button.tile.{key} {{
          background-image: linear-gradient(110deg, {start}, {end});
        }}
        """
    return css.encode()
