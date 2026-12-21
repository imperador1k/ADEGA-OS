"""TV library, with one resident index and a disposable GTK overlay."""

from concurrent.futures import Future
from .ps2_art import artwork
import subprocess
import time
from pathlib import Path
from types import SimpleNamespace
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango
from .ps2 import Library, regular
from .ps2_pad import Pads
from .widgets import column, label, style
from .theme import set_image, GOLD

KEYS = {"left": "Left", "right": "Right", "up": "Up", "down": "Down", "play": "Return"}
SECTIONS = ["Todos", "Continuar", "Recentes", "Favoritos", "Multijogador"]
ERROR = "Não foi possível abrir o PCSX2. Confirma o acesso ao jogo e à BIOS."


def close_emulator(baseline):
    rows = subprocess.check_output(["wmctrl", "-lx"], timeout=2, text=True)
    for row in rows.splitlines():
        fields = row.split(None, 4)
        if (
            len(fields) >= 3
            and "pcsx2" in fields[2].lower()
            and int(fields[0], 16) not in baseline
        ):
            subprocess.run(["wmctrl", "-ic", fields[0]], check=True, timeout=2)
            return True
    return False


class Console:
    def __init__(self, w):
        self.w = w
        self.lib = Library()
        self.card = next(b for b in w.cards["Gaming"] if b.app_key == "ps2")
        self.card.detail.set_ellipsize(Pango.EllipsizeMode.END)
        self.card.detail.set_max_width_chars(20)
        self.page = self.session = self.timer = None
        self.running = self.again = False
        self.games = []
        self.history = {}
        self.selected = None
        self.section = 0
        self.generation = 0
        self.ready = False
        self.indexed = False
        self.error = ""
        self.monitors = {}
        self.count = 0
        self.pads = Pads(self.input, self.connected)
        w.connect("destroy", self.shutdown)
        self.period = GLib.timeout_add_seconds(120, self.refresh)
        self.refresh()

    def shutdown(self, *_):
        self.pads.close()
        for watcher in self.monitors.values():
            watcher.cancel()
        GLib.source_remove(self.period)
        if self.timer:
            GLib.source_remove(self.timer)

    def schedule(self, *_, delay=450):
        if self.timer:
            GLib.source_remove(self.timer)

        def run():
            self.timer = None
            self.refresh()
            return False

        self.timer = GLib.timeout_add(delay, run)

    def refresh(self, *_):
        if self.running or self.session:
            self.again = True
            return True
        self.running = True
        for p in (self.lib.games, *self.lib.covers):
            if p.is_dir() and p not in self.monitors:
                try:
                    m = Gio.File.new_for_path(str(p)).monitor_directory(0, None)
                    m.connect("changed", self.schedule)
                    self.monitors[p] = m
                except GLib.Error:
                    pass
        generation = self.generation

        def read():
            try:
                games, waiting = self.lib.scan()
                error = "Importação em curso…" if waiting else ""
            except OSError:
                games, waiting, error = (
                    [],
                    False,
                    "Biblioteca inacessível. Confirma a pasta de jogos.",
                )
            return games, waiting, error, self.lib.history(), self.lib.installed()

        def finish(result=None):
            previous = (self.games, self.history, self.ready, self.error)
            self.running = False
            if result:
                self.games, waiting, self.error, history, self.ready = result
                if generation == self.generation:
                    self.history = history
                if waiting:
                    self.schedule(delay=2200)
            else:
                self.error = (
                    "Não foi possível consultar a biblioteca ou guardar o histórico."
                )
            if self.again:
                self.again = False
                self.schedule()
            if (
                previous != (self.games, self.history, self.ready, self.error)
                or not self.indexed
            ):
                self.indexed = True
                self.render()

        self.w.run_job(read, finish, finish)
        return True

    def stats(self, g):
        return self.history.get(g.key, (0, 0, 0))

    def connected(self, count):
        self.count = count
        if self.page:
            self.pad_label.set_text(f"{count} comando" + ("" if count == 1 else "s"))

    def button(self, box, title, action, css="secondary"):
        b = style(Gtk.Button(label=title), css)
        b.connect("clicked", lambda _: action())
        box.add(b)
        return b

    def open(self, *_):
        w = self.w
        if w.modal or w.active_app or w.opening:
            return
        px = w.px
        w.modal = self.page = style(Gtk.EventBox(), "library")
        w.root.add_overlay(self.page)
        w.layout.set_sensitive(False)
        body = column()
        body.set_spacing(px(14))
        body.set_border_width(px(38))
        layers = Gtk.Overlay()
        self.page.add(layers)
        self.scene = Gtk.Image(halign=Gtk.Align.END)
        self.scene.set_opacity(0.26)
        layers.add(self.scene)
        layers.add_overlay(style(Gtk.Box(), "fade-art"))
        layers.add_overlay(body)
        header = Gtk.Box(spacing=px(12))
        body.add(header)
        self.button(header, "‹  Jogar", self.back)
        header.pack_start(label("PLAYSTATION  2", "eyebrow"), True, True, 0)
        self.pad_label = label("", "hint")
        header.add(self.pad_label)
        self.connected(self.count)
        self.button(header, "Atualizar", self.refresh)
        self.button(header, "Big Picture", lambda: self.launch(None))
        hero = Gtk.Box(spacing=px(46), valign=Gtk.Align.CENTER)
        body.pack_start(hero, True, True, 0)
        self.poster = style(Gtk.Image(), "case")
        self.poster.set_size_request(px(224), px(320))
        hero.add(self.poster)
        info = column()
        info.set_spacing(px(12))
        info.set_valign(Gtk.Align.CENTER)
        hero.pack_start(info, True, True, 0)
        self.kicker = label("", "eyebrow")
        self.title = label("", "ps-title")
        self.details = label("", "deck")
        self.story = label("", "desc")
        for widget in (self.kicker, self.title, self.details, self.story):
            widget.set_ellipsize(Pango.EllipsizeMode.END)
            widget.set_max_width_chars(42)
            info.add(widget)
        self.story.set_line_wrap(True)
        self.story.set_lines(2)
        actions = Gtk.Box(spacing=px(10))
        info.add(actions)
        self.play = self.button(
            actions, "Jogar", lambda: self.launch(self.game), "primary"
        )
        self.star = self.button(actions, "Favorito", self.favorite)
        self.options = self.button(actions, "Opções", self.options_toggle)
        self.tools = Gtk.Box(spacing=px(10))
        info.add(self.tools)
        self.button(self.tools, "Atualizar biblioteca", self.refresh)
        self.button(self.tools, "Abrir Big Picture", lambda: self.launch(None))
        self.button(self.tools, "Voltar ao jogo selecionado", self.options_toggle)
        bar = Gtk.Box(spacing=px(5))
        body.add(bar)
        self.tabs = [
            self.button(bar, t, lambda i=i: self.filter(i))
            for i, t in enumerate(SECTIONS)
        ]
        self.order = self.button(bar, "A → Z", self.sort)
        self.reverse = False
        self.search = Gtk.SearchEntry(placeholder_text="Pesquisar")
        self.search.set_width_chars(13)
        self.search.connect("search-changed", lambda _: self.render())
        bar.pack_end(self.search, False, False, 0)
        self.rail = Gtk.Box(spacing=px(12))
        body.add(self.rail)
        self.note = label("", "hint")
        self.note.set_ellipsize(Pango.EllipsizeMode.END)
        body.add(self.note)
        self.page.show_all()
        self.extra = False
        self.render()
        (self.play if self.game else self.tabs[0]).grab_focus()

    def back(self):
        if self.session or self.w.opening:
            return
        if self.extra:
            self.options_toggle()
            return
        if self.search.get_text():
            self.search.set_text("")
            return
        self.page.destroy()
        self.tools = None
        self.rail = self.poster = self.scene = self.play = self.options = self.star = (
            self.search
        ) = self.tabs = self.order = None
        self.page = self.w.modal = None
        self.w.layout.set_sensitive(True)
        self.card.grab_focus()
        artwork.cache_clear()

    def sort(self):
        self.reverse = not self.reverse
        self.order.set_label("Z → A" if self.reverse else "A → Z")
        self.render()

    def options_toggle(self):
        if not self.game:
            return
        self.extra = not self.extra
        self.render()
        (self.tools.get_children()[0] if self.extra else self.play).grab_focus()

    def filter(self, i):
        self.section = i
        self.selected = None
        self.render()

    def select(self, g):
        self.selected = g.key
        self.extra = False
        self.render()
        self.play.grab_focus()

    def favorite(self):
        if self.game and not self.session and self.star.get_sensitive():
            g = self.game
            self.star.set_sensitive(False)

            def done(history=None):
                if history is not None:
                    self.history = history
                    self.generation += 1
                if self.page:
                    self.star.set_sensitive(True)
                    self.render()
                    if history is None:
                        self.note.set_text(
                            "Não foi possível guardar. Confirma o espaço disponível."
                        )

            self.w.run_job(lambda: self.lib.history(g), done, done)

    def picture(self, image, g, width):
        set_image(image, "console", self.w.px(width * 0.64), GOLD)
        image.target = g
        info = regular(g.cover) if g.cover else None
        file = g.cover if info and info.st_size <= 8000000 else None
        size = self.w.px(width)

        def loaded(data):
            if (
                self.page
                and image.target is g
                and image.get_mapped()
                and not self.session
            ):
                image.set_from_pixbuf(data)
                if image == self.poster:
                    self.scene.set_from_pixbuf(
                        data.scale_simple(
                            self.w.px(625),
                            self.w.px(768),
                            GdkPixbuf.InterpType.BILINEAR,
                        )
                    )

        def decode():
            if image.target is g:
                return artwork(file, info.st_mtime_ns if info else 0, size, g.title)

        self.w.run_job(decode, lambda data: loaded(data) if data else None)

    def render(self):
        n = len(self.games)
        last = max(self.games, key=lambda g: self.stats(g)[1], default=None)
        caption = (
            f"{n} jogo"
            + ("" if n == 1 else "s")
            + (" · Disponível" if self.ready else " · Sem PCSX2")
        )
        if last and self.stats(last)[1]:
            caption += "\n" + last.title
        self.card.detail.set_text(caption)
        self.card.get_accessible().set_description(caption)
        if not self.page or self.session or self.w.opening:
            return
        old = self.w.get_focus()
        on_rail = old in self.rail.get_children()
        for c in self.rail.get_children():
            c.destroy()
        query = self.search.get_text().casefold()
        games = [g for g in self.games if query in g.title.casefold()]
        if self.section == 1:
            games = sorted(
                (g for g in games if self.stats(g)[1]), key=lambda g: -self.stats(g)[1]
            )
        elif self.section == 2:
            games.sort(key=lambda g: -g.added)
        elif self.section == 3:
            games = [g for g in games if self.stats(g)[0]]
        elif self.section == 4:
            games = [
                g for g in games if g.meta.get("players", "") in map(str, range(2, 9))
            ]
        elif self.reverse:
            games.reverse()
        for i, b in enumerate(self.tabs):
            b.set_visible(
                i == 0
                or i == self.section
                or (i == 1 and bool(last and self.stats(last)[1]))
                or (i == 2 and n > 4)
                or (i == 3 and any(self.stats(g)[0] for g in self.games))
                or (
                    i == 4
                    and any(
                        g.meta.get("players", "") in map(str, range(2, 9))
                        for g in self.games
                    )
                )
            )
            style(b, "chosen", i == self.section)
        self.order.set_visible(n > 4 and self.section == 0)
        self.search.set_visible(n > 4 or bool(query))
        g = self.game = next(
            (x for x in games if x.key == self.selected), games[0] if games else None
        )
        self.list = games
        if g and g.key != self.selected:
            self.extra = False
        self.play.set_sensitive(bool(g))
        self.options.set_sensitive(bool(g))
        self.note.set_text(
            self.error
            or (
                "PCSX2 indisponível nesta sessão."
                if not self.ready
                else "← →  Escolher jogo      ·      Quadrado  Favoritos      ·      Triângulo  Opções      ·      L1 / R1  Secções"
            )
        )
        self.tools.set_visible(bool(g and self.extra))
        self.poster.target = g
        if not g:
            self.scene.clear()
            self.title.set_text("Sem resultados" if n else "A tua biblioteca")
            self.kicker.set_text("PLAYSTATION  2")
            self.details.set_text(
                "Escolhe outra secção ou pesquisa."
                if n
                else "Os jogos importados vão aparecer aqui."
            )
            self.story.set_text("")
            self.star.hide()
            set_image(self.poster, "console", self.w.px(140), GOLD)
            if not self.w.get_focus() or on_rail:
                self.tabs[self.section].grab_focus()
            return
        self.star.show()
        self.selected = g.key
        pos = games.index(g)
        self.kicker.set_text(
            f"{SECTIONS[self.section].upper()}    /    {pos+1:02}   DE   {len(games):02}"
        )
        self.title.set_text(g.title)
        fav, _, secs = self.stats(g)
        self.star.set_label(
            "Retirar dos favoritos" if fav else "Adicionar aos favoritos"
        )
        fields = [g.meta.get(k) for k in ("genre", "year")]
        players = g.meta.get("players")
        if players:
            fields.append(players + (" jogador" if players == "1" else " jogadores"))
        if secs:
            fields.append(
                f"{secs//3600} h {(secs//60)%60:02} min" if secs >= 60 else f"{secs} s"
            )
        self.details.set_text("   ·   ".join(filter(None, fields)))
        self.story.set_text(
            g.meta.get("description", "")
            if not self.extra
            else g.path.name
            + "   ·   Mantém SELECT + START durante 2 s para pedir a saída."
        )
        self.options.set_label("Fechar opções" if self.extra else "Opções")
        self.picture(self.poster, g, 220)
        start = max(0, min(pos - 2, len(games) - 6))
        for item in games[start : start + 6] if len(games) > 1 else []:
            b = style(Gtk.Button(), "disc")
            style(b, "chosen", item == g)
            row = Gtk.Box(spacing=self.w.px(9))
            im = Gtk.Image()
            im.set_size_request(self.w.px(58), self.w.px(84))
            row.add(im)
            self.picture(im, item, 58)
            title = label(item.title, "desc")
            title.set_ellipsize(Pango.EllipsizeMode.END)
            title.set_max_width_chars(10)
            title.set_line_wrap(True)
            title.set_lines(2)
            row.add(title)
            b.add(row)
            b.set_size_request(self.w.px(196), -1)
            b.connect("clicked", lambda _, x=item: self.select(x))
            self.rail.add(b)
            b.show_all()
            if on_rail and item == g:
                b.grab_focus()

    def key(self, key):
        focus = self.w.get_focus()
        if key in ("Escape", "BackSpace") and not (
            key == "BackSpace" and focus == self.search
        ):
            self.back()
        elif focus == self.search and key not in ("Down", "Up", "Return"):
            return False
        elif key in ("Return", "KP_Enter", "space"):
            if isinstance(focus, Gtk.Button) and focus.is_sensitive():
                focus.clicked()
            else:
                self.play.grab_focus()
        elif (
            key in ("Left", "Right")
            and self.game
            and (focus == self.play or focus in self.rail.get_children())
        ):
            self.select(
                self.list[
                    (self.list.index(self.game) + (1 if key == "Right" else -1))
                    % len(self.list)
                ]
            )
        elif key in ("Left", "Right", "Up", "Down"):
            if focus == self.options and key == "Left":
                self.star.grab_focus()
            elif focus == self.star and key == "Left":
                self.play.grab_focus()
            else:
                self.page.child_focus(getattr(Gtk.DirectionType, key.upper()))
        elif key in ("f", "F"):
            self.favorite()
        elif key in ("o", "O"):
            self.options_toggle()
        elif key in ("Page_Up", "Page_Down"):
            indices = [i for i, b in enumerate(self.tabs) if b.get_visible()]
            self.filter(
                indices[
                    (indices.index(self.section) + (1 if key == "Page_Down" else -1))
                    % len(indices)
                ]
            )
        else:
            return False
        return True

    def input(self, action):
        w = self.w
        if self.session:
            if action == "exit":
                self.confirm()
            elif self.prompt:
                if action in ("left", "right"):
                    self.prompt.child_focus(
                        Gtk.DirectionType.LEFT
                        if action == "left"
                        else Gtk.DirectionType.RIGHT
                    )
                elif action in ("back", "play"):
                    b = self.prompt.get_focus()
                    if action == "play" and isinstance(b, Gtk.Button):
                        b.clicked()
                    else:
                        self.prompt.destroy()
            return
        if w.closed or w.opening or w.active_app or not w.is_active() or w.wake():
            return
        if self.page:
            if action == "back":
                self.back()
            elif action == "star":
                self.favorite()
            elif action == "options":
                self.options_toggle()
            else:
                self.key(dict(KEYS, prev="Page_Up", next="Page_Down").get(action, ""))
        elif not w.modal and action in KEYS:
            w.on_key(w, SimpleNamespace(keyval=Gdk.keyval_from_name(KEYS[action])))

    def launch(self, g):
        from launcher import start_process

        w = self.w
        if (
            w.opening
            or w.active_app
            or w.closed
            or w.maintenance_requested
            or Path("/opt/adega-update/runtime/maintenance").exists()
        ):
            return
        w.opening = req = Future()
        self.page.set_sensitive(False)
        self.page.get_style_context().add_class("opening")
        self.page.set_opacity(0.88)
        self.note.set_text("A abrir " + (g.title if g else "Big Picture") + "…")

        def start():
            try:
                return start_process(
                    "PlayStation 2", self.lib.prepare(g), w.log_dir, req
                )
            except ValueError as exc:
                return str(exc)

        def done(result=None):
            w.opening = None
            self.page.set_opacity(1)
            self.page.get_style_context().remove_class("opening")
            if not isinstance(result, tuple):
                w.return_requested = False
                self.page.set_sensitive(True)
                self.play.grab_focus()
                self.note.set_text(result or ERROR)
                return
            self.session = w.active_app = result
            self.playing = g
            self.prompt = None
            self.start = time.monotonic()
            self.scene.clear()
            self.rail.hide()
            artwork.cache_clear()
            if w.return_requested:
                self.confirm()
                w.return_requested = False

        w.run_job(start, done, done)

    def confirm(self):
        if self.prompt or not self.session:
            return
        dialog = self.prompt = Gtk.Dialog(
            title="ADEGA", transient_for=self.w, modal=True
        )
        style(dialog, "adega-dialog")
        dialog.set_keep_above(True)
        dialog.set_border_width(24)
        dialog.get_content_area().add(
            label("Sair do jogo? Guarda o progresso primeiro.", "deck")
        )
        dialog.add_button("Continuar a jogar", 1)
        dialog.add_button("Sair do jogo", 2)
        dialog.add_button("Cancelar", 3)

        def response(d, r):
            d.destroy()
            if r == 2 and self.session:
                baseline = self.session[2].baseline
                self.w.run_job(
                    lambda: close_emulator(baseline),
                    lambda ok: None if ok else self.failed_close(),
                    self.failed_close,
                )

        dialog.connect("response", response)
        dialog.connect("destroy", lambda *_: setattr(self, "prompt", None))
        dialog.show_all()
        dialog.get_widget_for_response(1).grab_focus()
        dialog.present()

    def failed_close(self):
        if self.session:
            self.confirm()
            if self.prompt:
                self.prompt.get_content_area().get_children()[0].set_text(
                    "Usa a opção de saída do PCSX2."
                )

    def poll(self):
        w = self.w
        _, child, tracker = self.session
        code = child.poll()
        if code is None:
            tracker.seen = True
            return
        if self.prompt:
            self.prompt.destroy()
        seconds = int(time.monotonic() - self.start)
        g = self.playing
        self.session = w.active_app = None
        self.rail.show()
        self.page.set_sensitive(True)
        w.fullscreen()
        w.present()
        self.render()
        (self.play if self.game else self.tabs[0]).grab_focus()
        if code:
            self.note.set_text(
                "O PCSX2 terminou inesperadamente. Confirma o jogo e as gravações."
            )
        elif g:

            def saved(history):
                self.history = history
                self.generation += 1
                self.render()

            self.w.run_job(
                lambda: self.lib.history(g, seconds),
                saved,
                lambda: (
                    self.note.set_text("Sem espaço para guardar o histórico.")
                    if self.page
                    else None
                ),
            )
        if self.again:
            self.again = False
            self.schedule()
