"""TV settings. Keep GTK updates on the main loop, probes off it."""
import threading
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
from . import system
from .approval import request_host
from .widgets import column, label, style

SECTIONS = ('ADEGA Connect', 'Rede e Internet', 'Som', 'Imagem', 'Estado do sistema', 'Energia')


class Settings(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(transient_for=parent, modal=True, decorated=False, resizable=False)
        self.tv = parent
        self.px = px = parent.px
        self.set_title('Definições')
        style(self, 'preferences')
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_default_size(px(1030), px(564))
        body = self.get_content_area()
        body.set_border_width(px(34))
        row = Gtk.Box(spacing=px(32))
        body.pack_start(row, True, True, 0)
        left = column()
        left.set_spacing(px(9))
        left.add(label('A D E G A', 'eyebrow'))
        left.add(label('Definições', 'pref-title'))
        self.tabs = []
        for i, text in enumerate(SECTIONS):
            tab = Gtk.Button(label=text)
            tab.get_child().set_xalign(0)
            tab.connect('clicked', lambda _, index=i: self.select(index))
            left.add(tab)
            self.tabs.append(tab)
        back = Gtk.Button(label='Voltar à ADEGA')
        back.connect('clicked', lambda _: self.destroy())
        left.pack_end(back, False, False, 0)
        row.add(left)
        row.add(Gtk.Separator())
        right = column()
        right.set_spacing(px(14))
        row.pack_start(right, True, True, 0)
        self.title = label('', 'pref-title')
        right.add(self.title)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content = column()
        self.content.set_spacing(px(11))
        self.scroll.add(self.content)
        right.pack_start(self.scroll, True, True, 0)
        self.feedback = label(' ', 'connect-message')
        self.feedback.set_line_wrap(True)
        self.feedback.set_max_width_chars(55)
        right.add(self.feedback)
        self.connect('response', lambda *_: self.destroy())
        self.connect('destroy', self.dispose)
        self.connect('key-press-event', self.key)
        self.cancel = threading.Event()
        self.page = self.previous_cpu = self.last = None
        self.revision = 0
        self.awaiting = False
        self.timer = GLib.timeout_add_seconds(3, self.tick)
        self.select(0)
        self.show_all()
        self.tabs[0].grab_focus()

    def key(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.destroy()
            return True
        if event.keyval == Gdk.KEY_Left:
            self.tabs[self.page].grab_focus()
            return True
        if event.keyval == Gdk.KEY_Right and self.get_focus() in self.tabs:
            self.content.child_focus(Gtk.DirectionType.TAB_FORWARD)
            return True
        return False

    def dispose(self, *_):
        self.cancel.set()
        GLib.source_remove(self.timer)
        self.tv.modal = None
        if not self.tv.closed:
            self.tv.shade.hide()
            self.tv.gear.grab_focus()

    def select(self, page):
        if self.awaiting:
            return
        self.page, self.last = page, None
        self.title.set_text(SECTIONS[page])
        for i, button in enumerate(self.tabs):
            style(button, 'chosen', i == page)
        self.feedback.set_text(' ')
        self.clear()
        self.content.add(label('A consultar…', 'hint'))
        self.content.show_all()
        self.scroll.get_vadjustment().set_value(0)
        self.refresh()

    def clear(self):
        for widget in self.content.get_children():
            widget.destroy()

    def tick(self):
        if not self.awaiting and not self.loading and self.page in (0,1,3,4):
            self.refresh()
        return True

    def refresh(self, scan=False):
        self.revision += 1
        revision = self.revision
        self.loading = True
        probe = (system.connect, lambda: system.networks(scan), system.audio,
                 lambda: (system.displays(),), system.metrics, lambda: ())[self.page]

        def finish(data):
            if self.cancel.is_set() or revision != self.revision:
                return
            self.loading = False
            if data is None:
                self.clear()
                self.content.add(label('Não foi possível consultar o sistema.', 'hint'))
                self.last = None
            elif data != self.last:
                self.last = data
                self.clear()
                (self.connect_page, self.network_page, self.sound_page, self.picture_page,
                 self.system_page, self.power_page)[self.page](*data)
            self.content.show_all()
        self.tv.run_job(probe, finish, lambda: finish(None))

    def row(self, title, value):
        row = style(Gtk.Box(spacing=self.px(16)), 'pref-row')
        row.add(label(title, 'hint'))
        detail = label(value, 'pref-value')
        detail.set_ellipsize(3)
        detail.set_max_width_chars(36)
        row.pack_end(detail, False, False, 0)
        self.content.add(row)

    def button(self, text, callback):
        button = Gtk.Button(label=text)
        button.get_child().set_ellipsize(3)
        button.get_child().set_max_width_chars(44)
        button.connect('clicked', lambda _: callback())
        self.content.add(button)

    def action(self, request):
        if self.awaiting:
            return
        self.awaiting = True
        self.content.set_sensitive(False)
        self.feedback.set_text('A aguardar autorização do anfitrião por SSH · 2 min')
        def work():
            if not request_host(request, self.cancel) or self.cancel.is_set():
                return False
            if request.startswith(('sink ', 'volume ')):
                system.change_sound(request)
            return True
        def finish(done):
            if not self.cancel.is_set():
                self.awaiting = False
                self.content.set_sensitive(True)
                self.feedback.set_text('Pedido concluído.' if done else 'Pedido não autorizado, expirado ou sem resposta.')
                self.refresh()
        self.tv.run_job(work, finish, lambda: finish(False))

    def services(self, ready, published):
        self.row('Core · Ponte · TLS', 'Operacionais' if ready else 'Sem confirmação')
        self.row('Descoberta local', 'Publicador ativo' if published else 'Sem confirmação')

    def connect_page(self, ip, ready, published, png):
        box = Gtk.Box(spacing=self.px(24))
        self.content.add(box)
        if png:
            loader = GdkPixbuf.PixbufLoader.new_with_type('png')
            loader.write(png)
            loader.close()
            size = self.px(218)
            code = loader.get_pixbuf().scale_simple(size,size,GdkPixbuf.InterpType.NEAREST)
            box.add(Gtk.Image.new_from_pixbuf(code))
        copy = column()
        copy.set_valign(Gtk.Align.CENTER)
        copy.set_spacing(self.px(12))
        copy.add(label('LIGAR O TELEMÓVEL', 'eyebrow'))
        for step in (('Liga-te à mesma rede.', 'Abre o ADEGA Remote.', 'Escolhe “Ler QR Code”.') if png else
                     ('QR indisponível.', 'Confirma a rede do Acer.')):
            copy.add(label(step, 'deck'))
        box.add(copy)
        self.row('Endereço IP', ip or 'Sem ligação')
        self.services(ready, published)
        self.content.add(label('A ligação continua a exigir autorização.', 'hint'))

    def network_page(self, ip, devices, points, available):
        self.row('Endereço IP', ip or 'Sem ligação')
        self.row('Ethernet', devices.get('ethernet','Indisponível'))
        self.row('Wi-Fi', next((f'{name}   ·   {sig}%' for used, _, sig, name in points if used),
                               devices.get('wifi','Indisponível')))
        if available and 'wifi' in devices:
            self.button('Procurar redes Wi-Fi', lambda: self.refresh(True))
            self.content.add(label('Escolhe uma rede e pede autorização ao anfitrião.', 'hint'))
            for used, mac, sig, name in points:
                if not used:
                    self.button(f'{name}    ·    {sig}%    ·    {mac[-5:]}', lambda b=mac: self.action('wifi '+b))

    def sound_page(self, volume, sinks):
        self.row('Volume', f'{volume}%' if volume is not None else 'Indisponível')
        if volume is not None:
            for delta, text in ((-5,'Diminuir'),(5,'Aumentar')):
                target = min(100,max(0,volume+delta))
                if target != volume:
                    self.button(f'{text} para {target}%', lambda n=target: self.action('volume '+str(n)))
        self.content.add(label('SAÍDA DE SOM', 'eyebrow'))
        for index, name, active in sinks:
            if active:
                self.row('Ativa', name)
            else:
                self.button(f'{index} · {name}', lambda i=index: self.action('sink '+str(i)))

    def picture_page(self, screens):
        for screen, resolution in screens:
            self.row('Ecrã ativo', screen)
            self.row('Resolução', resolution.replace('x',' × '))
        if not screens:
            self.row('Ecrã ativo','Sem informação')

    def system_page(self, cpu, used, total, free, temp, services):
        old = self.previous_cpu
        self.previous_cpu = cpu
        load = 100*(1-(cpu[1]-old[1])/(cpu[0]-old[0])) if old and cpu[0]>old[0] else None
        self.row('CPU', 'A medir…' if load is None else f'{load:.0f}%')
        self.row('Memória',f'{used:.1f} de {total:.1f} GiB')
        self.row('Armazenamento',f'{free:.1f} GiB livres')
        self.row('Temperatura',f'{temp:.0f} °C' if temp else 'Sem sensor')
        self.services(*services)

    def power_page(self):
        self.content.add(label('Apenas o anfitrião pode confirmar estes pedidos.', 'hint'))
        self.button('Reiniciar o Acer', lambda: self.action('reboot'))
        self.button('Desligar o Acer', lambda: self.action('poweroff'))


def show_settings(tv):
    if not (tv.modal or tv.opening or tv.active_app or tv.maintenance_requested or tv.closed):
        tv.shade.show()
        tv.modal = Settings(tv)
