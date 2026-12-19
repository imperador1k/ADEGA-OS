"""TV settings. Keep GTK updates on the main loop, probes off it."""
import threading
import time
from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
from . import system, smart_controls as smart, display_trial
from .approval import request_host
from .widgets import column, label, style
from .picker import Choice, style_popup
from . import telemetry, local, system_update

SECTIONS = ('ADEGA Connect', 'Rede e Internet', 'Som', 'Imagem', 'Estado do sistema', 'Energia', 'Personalização','Atualizações')


class Settings(Gtk.Dialog):
    def __init__(self, parent):
        super().__init__(transient_for=parent, modal=True, decorated=False, resizable=False)
        self.tv = parent
        self.px = px = parent.px
        self.set_title('Definições')
        self.picker = None
        style(self, 'preferences')
        self.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        self.set_default_size(px(1110), px(630))
        body = self.get_content_area()
        body.set_border_width(px(26))
        row = Gtk.Box(spacing=px(24))
        body.pack_start(row, True, True, 0)
        left = style(column(), 'pref-sidebar')
        left.set_spacing(px(6))
        left.set_size_request(px(242), -1)
        left.add(label('A D E G A', 'eyebrow'))
        left.add(label('Definições', 'pref-title'))
        self.tabs = []
        symbols = ('network-wireless-symbolic','network-workgroup-symbolic','audio-volume-high-symbolic',
                   'video-display-symbolic','utilities-system-monitor-symbolic','system-shutdown-symbolic','preferences-desktop-wallpaper-symbolic','software-update-available-symbolic')
        for i, text in enumerate(SECTIONS):
            tab = style(Gtk.Button(), 'pref-nav')
            item = Gtk.Box(spacing=px(10))
            item.add(Gtk.Image.new_from_icon_name(symbols[i], Gtk.IconSize.BUTTON))
            item.add(label(text, 'pref-tab'))
            tab.add(item)
            tab.get_accessible().set_name(text)
            tab.connect('clicked', lambda _, index=i: self.select(index))
            left.add(tab)
            self.tabs.append(tab)
        left.pack_end(label('ADEGA OS  /  SISTEMA', 'pref-footnote'), False, False, 0)
        row.add(left)
        row.add(Gtk.Separator())
        right = style(column(), 'pref-main')
        right.set_spacing(px(14))
        row.pack_start(right, True, True, 0)
        heading = Gtk.Box(spacing=px(12))
        self.title = label('', 'pref-title')
        heading.pack_start(self.title, True, True, 0)
        self.close_button = style(Gtk.Button(label='×'), 'pref-close')
        self.close_button.get_accessible().set_name('Fechar definições')
        self.close_button.set_tooltip_text('Fechar definições (Esc)')
        self.close_button.connect('clicked', lambda _: self.request_close())
        heading.pack_end(self.close_button, False, False, 0)
        right.add(heading)
        self.scroll = Gtk.ScrolledWindow()
        self.scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self.content = style(column(), 'pref-content')
        self.content.set_spacing(px(11))
        self.scroll.add(self.content)
        right.pack_start(self.scroll, True, True, 0)
        self.feedback = label(' ', 'connect-message')
        self.feedback.set_line_wrap(True)
        self.feedback.set_max_width_chars(55)
        right.add(self.feedback)
        self.connect('response', lambda *_: self.request_close())
        self.connect('destroy', self.dispose)
        self.connect('key-press-event', self.key)
        self.cancel = threading.Event()
        self.page = self.previous_cpu = self.last = None
        self.revision = 0
        self.awaiting = False
        self.loading = False
        self.display_busy = False
        self.trial = None
        self.sound_pending = {}
        self.sound_busy = self.sound_sync = False
        self.sound_timer = self.sound_epoch = 0
        self.last_scan = self.last_read = 0
        self.sync_radio = False
        self.timer = GLib.timeout_add_seconds(3, self.tick)
        self.select(0)
        self.show_all()
        self.tabs[0].grab_focus()

    def request_close(self):
        if self.picker is not None:
            self.picker.destroy()
        elif not self.display_busy:
            self.destroy()

    def key(self, widget, event):
        if event.keyval == Gdk.KEY_Escape:
            self.request_close()
            return True
        focus = self.get_focus()
        up,down=Gdk.KEY_Up,Gdk.KEY_Down
        if event.keyval in (Gdk.KEY_Page_Down,Gdk.KEY_Page_Up) or (focus==self.scroll and event.keyval in (up,down)):
            pos=self.scroll.get_vadjustment()
            pos.set_value(pos.get_value()+pos.get_page_size()*.72*(1 if event.keyval in (down,Gdk.KEY_Page_Down) else -1))
            return True
        if event.keyval == Gdk.KEY_Up and focus == self.tabs[0]:
            self.close_button.grab_focus()
            return True
        if event.keyval == Gdk.KEY_Down and focus == self.close_button:
            self.tabs[self.page].grab_focus()
            return True
        if event.keyval == Gdk.KEY_Left and not isinstance(focus, Gtk.Range):
            self.tabs[self.page].grab_focus()
            return True
        if event.keyval == Gdk.KEY_Right and self.get_focus() in self.tabs:
            if not self.content.child_focus(Gtk.DirectionType.TAB_FORWARD):
                self.scroll.set_can_focus(True)
                self.scroll.grab_focus()
            return True
        return False

    def dispose(self, *_):
        self.cancel.set()
        if self.picker is not None:
            self.picker.destroy()
        if self.sound_timer:
            GLib.source_remove(self.sound_timer)
            self.sound_timer = 0
        self.flush_sound()
        if self.trial is not None:
            self.trial.stdin.close()
            self.trial = None
        GLib.source_remove(self.timer)
        self.tv.modal = None
        if not self.tv.closed:
            self.tv.shade.hide()
            self.tv.gear.grab_focus()

    def select(self, page):
        if self.awaiting or self.picker is not None:
            return
        self.page, self.last = page, None
        self.update_label=None
        self.network_widgets = self.sound_widgets = self.power_widgets = None
        self.title.set_text(SECTIONS[page])
        self.tabs[page].grab_focus()
        for i, button in enumerate(self.tabs):
            style(button, 'chosen', i == page)
        self.feedback.set_text(' ')
        self.clear()
        self.content.add(label('A consultar…', 'hint'))
        self.content.show_all()
        self.scroll.get_vadjustment().set_value(0)
        self.refresh(scan=page == 1)

    def clear(self):
        for widget in self.content.get_children():
            widget.destroy()

    def tick(self):
        if self.picker is None and not self.awaiting and not self.loading and self.page in (0,1,2,3,4,5,7):
            if time.monotonic()-self.last_read < (10,8,2,5,3,14,10,5)[self.page]:
                return True
            if self.page != 2 or not (self.sound_pending or self.sound_busy):
                self.refresh(scan=self.page == 1 and time.monotonic()-self.last_scan >= 20)
        return True

    def refresh(self, scan=False):
        self.last_read = time.monotonic()
        self.revision += 1
        revision = self.revision
        self.loading = True
        if scan:
            self.last_scan = time.monotonic()
        epoch = self.sound_epoch
        probe = (telemetry.diagnostics, lambda: telemetry.network(scan), smart.audio,
                 lambda: (display_trial.query(),), system.metrics, lambda: (telemetry.battery(),), lambda: (), lambda:(system_update.request(),))[self.page]

        def finish(data):
            if self.cancel.is_set() or revision != self.revision:
                return
            self.loading = False
            if self.picker is not None:
                return
            if self.page == 2 and epoch != self.sound_epoch:
                return
            if data is None:
                self.network_widgets = self.sound_widgets = self.power_widgets = None
                self.clear()
                self.content.add(label('Não foi possível consultar o sistema.', 'hint'))
                self.last = None
            elif data != self.last:
                self.last = data
                if not ((self.page == 7 and self.update_label) or (self.page == 1 and self.network_widgets) or (self.page == 2 and self.sound_widgets) or (self.page == 5 and self.power_widgets)):
                    self.clear()
                (self.connect_page, self.network_page, self.sound_page, self.picture_page,
                 self.system_page, self.power_page, self.appearance_page, lambda data:system_update.page(self,data))[self.page](*data)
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
        return detail

    def facts(self,titles,values=()):
        grid=Gtk.Grid(column_homogeneous=True,column_spacing=self.px(18),row_spacing=self.px(7))
        self.content.add(grid)
        items=[]
        for i,title in enumerate(titles):
            pair=style(column(),'fact')
            pair.add(label(title,'fact-title'))
            text=label(values[i] if values else '','pref-value')
            text.set_ellipsize(3)
            text.set_max_width_chars(32)
            if values:
                text.set_tooltip_text(values[i])
            pair.add(text)
            grid.attach(pair,i%2,i//2,1,1)
            items.append(text)
        return items

    def button(self, text, callback):
        button = Gtk.Button(label=text)
        button.get_child().set_ellipsize(3)
        button.get_child().set_max_width_chars(44)
        button.connect('clicked', lambda _: callback())
        self.content.add(button)
        return button

    def action(self, request, password="", save=False):
        if self.awaiting:
            return
        self.awaiting = True
        self.content.set_sensitive(False)
        maintenance=request=='maintenance'
        self.feedback.set_text('Manutenção · confirma com adega-autorizar em 2 min.' if maintenance else 'A aplicar…')
        def work():
            if self.cancel.is_set():
                return False
            if maintenance:
                return request_host(request,self.cancel)
            try:
                return local.execute(request,password,save)
            except Exception:
                # Never propagate D-Bus messages containing connection properties.
                return False
        def finish(done):
            if not self.cancel.is_set():
                self.awaiting = False
                self.content.set_sensitive(True)
                self.tv.indicators.changed()
                if done and request == 'maintenance':
                    self.destroy()
                    self.tv.maintenance_requested = True
                    Gtk.main_quit()
                    return
                self.feedback.set_text('Pedido concluído.' if done else
                    'Confirma a rede e a palavra-passe.' if request.startswith('wifi ') else
                    'Só podes esquecer redes guardadas nesta sessão ADEGA.' if request.startswith('forget ') else
                    'Operação indisponível. Confirma a sessão local e as permissões.')
                self.refresh()
        self.tv.run_job(work, finish, lambda: finish(False))

    def services(self, ready, published):
        self.row('Core · Ponte · TLS', 'Operacionais' if ready else 'Sem confirmação')
        self.row('Descoberta local', 'Publicador ativo' if published else 'Sem confirmação')

    def connect_page(self, ip, ready, published, png, details, ios):
        cards = Gtk.Box(spacing=self.px(18))
        self.content.add(cards)

        def platform(title, code, instructions):
            card = style(column(), 'pref-row')
            card.set_spacing(self.px(8))
            card.add(label(title,'eyebrow'))
            if code:
                loader = GdkPixbuf.PixbufLoader.new_with_type('png')
                loader.write(code)
                loader.close()
                size = self.px(148)
                pix = loader.get_pixbuf()
                # Integer scaling preserves the QR modules and quiet zone.
                factor = max(1,size//pix.get_width())
                if pix.get_width()>size:
                    pix = pix.scale_simple(size,size,GdkPixbuf.InterpType.NEAREST)
                elif factor>1:
                    pix = pix.scale_simple(pix.get_width()*factor,pix.get_height()*factor,GdkPixbuf.InterpType.NEAREST)
                card.add(Gtk.Image.new_from_pixbuf(pix))
            else:
                placeholder = label('QR indisponível','hint')
                placeholder.set_size_request(-1,self.px(148))
                placeholder.set_xalign(.5)
                card.add(placeholder)
            for text in instructions:
                detail = label(text,'hint')
                detail.set_line_wrap(True)
                detail.set_max_width_chars(24)
                card.add(detail)
            cards.pack_start(card,True,True,0)

        platform('ANDROID',png,('Comando · pronto' if ready else 'Comando por confirmar', 'ADEGA Remote → Ler QR Code'))
        platform('IPHONE / IPAD',ios,('Safari · pronto no Acer' if ios else 'Entrada indisponível', 'Usa a Câmara na mesma rede.'))
        if details['dns']=='Aponta para IP público':
            warning=label('O nome da ADEGA aponta para um IP público. O iPhone precisa do endereço privado do Acer no DNS local.','connect-message')
            warning.set_line_wrap(True)
            warning.set_max_width_chars(58)
            self.content.add(warning)
        self.facts(('IPv4 local','DNS no Acer','HTTPS privado · 9445','Certificado público',
                    'Core e ponte','Descoberta automática','Remote Web','Party Engine'),
                   (ip or 'Sem ligação', details['dns'],details['https'],details['cert'],
                    details['core'],'Anúncio ativo' if published else 'Sem confirmação',
                    details['web'],details['party']))
        self.content.add(label('A resolução DNS no telemóvel pode ser diferente.','hint'))

    def confirm_network(self,request):
        if self.awaiting or self.picker:
            return
        box=Gtk.Dialog(transient_for=self,modal=True,decorated=False,destroy_with_parent=True)
        self.picker=box
        style_popup(box)
        body=box.get_content_area()
        body.set_border_width(self.px(26))
        body.set_spacing(self.px(14))
        verb=request.split()[0]
        title,ok={'poweroff':('Desligar o Acer?','Desligar'),'reboot':('Reiniciar o Acer?','Reiniciar'),
            'radio-off':('Desligar o Wi-Fi?','Desligar'),'forget':('Esquecer esta rede?','Esquecer'),
            'wifi':('Ligar à rede Wi-Fi','Ligar')}.get(verb,('Mudar a ligação?','Continuar'))
        body.add(label(title,'shelf'))
        if verb in ('poweroff','reboot'):
            detail='A sessão termina e as partidas em curso serão interrompidas.'
        else:
            detail='O comando e as partidas podem perder a ligação. Podes reativar o Wi-Fi aqui.'
        note=label(detail,'hint')
        note.set_line_wrap(True)
        note.set_max_width_chars(44)
        body.add(note)
        entry=save=None
        if verb=='wifi':
            point=self.points.get(request.split()[1])
            if not point:
                box.destroy()
                self.picker=None
                return
            body.add(label(point[3]+' · '+point[4],'hint'))
            if point[4]!='Aberta':
                entry=Gtk.Entry(visibility=False,input_purpose=Gtk.InputPurpose.PASSWORD)
                entry.set_placeholder_text('Palavra-passe da rede')
                entry.set_max_length(64)
                entry.get_accessible().set_name('Palavra-passe da rede')
                body.add(entry)
            save=Gtk.CheckButton(label='Guardar no NetworkManager para a próxima vez')
            body.add(save)
        if verb=='forget':
            body.add(label(self.forget.value.get_text(),'hint'))
        cancel=box.add_button('Cancelar',Gtk.ResponseType.CANCEL)
        box.add_button(ok,Gtk.ResponseType.OK)
        def respond(_,result):
            secret=entry.get_text() if entry else ''
            persist=save.get_active() if save else False
            if entry: entry.set_text('')
            box.destroy()
            if result==Gtk.ResponseType.OK and not self.cancel.is_set():
                if verb=='wifi': self.action(request,secret,persist)
                else: self.action(request)
        box.connect('destroy',lambda *_:setattr(self,'picker',None))
        box.connect('response',respond)
        box.show_all()
        cancel.grab_focus()

    def network_page(self, ip, devices, points, saved, radio, meta):
        if self.network_widgets is None:
            header=Gtk.Box(spacing=self.px(16))
            name=label('', 'network-name')
            name.set_max_width_chars(30)
            name.set_ellipsize(3)
            header.add(name)
            switch=Gtk.Switch(valign=Gtk.Align.CENTER)
            switch.get_accessible().set_name('Wi-Fi')
            def toggle(widget,enabled):
                if not self.sync_radio:
                    if enabled:
                        self.action('radio-on')
                    else:
                        self.confirm_network('radio-off')
                    self.sync_radio=True
                    widget.set_active(widget.get_state())
                    self.sync_radio=False
                return not self.sync_radio
            switch.connect('state-set',toggle)
            header.pack_end(switch,False,False,0)
            header.pack_end(label('Wi-Fi','hint'),False,False,0)
            self.content.add(header)
            info = self.facts(('Internet','Sinal Wi-Fi','Ligação principal','IPv4','Gateway','DNS','Velocidade da ligação','Ethernet'))
            actions=Gtk.Box(spacing=self.px(14),homogeneous=True)
            self.content.add(actions)
            scan=Gtk.Button(label='Procurar redes')
            scan.connect('clicked',lambda _:self.refresh(True))
            actions.add(scan)
            disconnect=Gtk.Button(label='Desligar desta rede')
            disconnect.connect('clicked',lambda _:self.confirm_network('disconnect '+self.wifi_device))
            actions.add(disconnect)
            disconnect.set_no_show_all(True)
            self.content.add(label('REDES GUARDADAS','eyebrow'))
            known=Choice(self,'Voltar a ligar',[],None,lambda uid:self.confirm_network('profile '+uid))
            self.content.add(known)
            self.forget=Choice(self,'Esquecer rede',[],None,lambda uid:self.confirm_network('forget '+uid))
            self.content.add(label('ESQUECER REDE','eyebrow'))
            self.content.add(self.forget)
            self.content.add(label('REDES DISPONÍVEIS','eyebrow'))
            listing = column()
            listing.set_spacing(self.px(7))
            self.content.add(listing)
            tip=label('Só as redes guardadas pela ADEGA podem ser esquecidas.','hint')
            tip.set_line_wrap(True)
            tip.set_max_width_chars(52)
            self.content.add(tip)
            self.network_widgets = (info, scan, listing, known, {},name,switch,disconnect)
        info, scan, listing, known, buttons,name,switch,disconnect = self.network_widgets
        self.wifi_device=meta['wifi']
        name.set_text(meta['title'])
        self.sync_radio=True
        switch.set_active(radio=='Ativo')
        switch.set_state(radio=='Ativo')
        self.sync_radio=False
        switch.set_sensitive(radio in ('Ativo','Desativado'))
        disconnect.get_child().show()
        disconnect.set_visible(bool(self.wifi_device))
        for widget,value in zip(info,(meta['internet'],meta['signal'],meta['route'],ip or '—',meta['gateway'],meta['dns'],meta['speed'],devices.get('ethernet','Indisponível'))):
            widget.set_text(value)
            widget.set_tooltip_text(value)
        scan.set_sensitive(radio=='Ativo')
        self.points={p[1]:p for p in points}
        self.forget.set_options(meta['profiles'])
        known.set_options(meta['profiles'])
        known.set_sensitive(bool(meta['profiles']) and radio=='Ativo')
        if not meta['profiles']:
            known.value.set_text('Nenhum perfil visível')
        if radio!='Ativo':
            points=[]
        visible = {mac for used,mac,_,_,_ in points if not used}
        for mac in tuple(buttons):
            if mac not in visible:
                if buttons[mac].is_focus():
                    scan.grab_focus()
                buttons.pop(mac).destroy()
        for used,mac,signal,name,security in points:
            if used:
                continue
            if mac not in buttons:
                button = Gtk.Button()
                button.connect('clicked',lambda _,b=mac:self.confirm_network('wifi '+b))
                listing.add(button)
                buttons[mac] = button
            buttons[mac].set_label(f'{name} · {signal}% · {security}')
            buttons[mac].get_child().set_ellipsize(3)
            buttons[mac].get_child().set_max_width_chars(43)
        listing.show_all()

    def queue_sound(self, kind, value):
        if self.sound_sync or self.cancel.is_set():
            return
        self.sound_epoch += 1
        self.sound_pending[kind] = value
        if self.sound_timer:
            GLib.source_remove(self.sound_timer)
        self.sound_timer = GLib.timeout_add(150, self.flush_sound)

    def flush_sound(self):
        self.sound_timer = 0
        if self.sound_busy or not self.sound_pending:
            return False
        pending, self.sound_pending = self.sound_pending, {}
        self.sound_busy = True
        def work():
            # Output first; subsequent volume and mute target the selected output.
            for kind in ('sink','volume','mute'):
                if kind in pending:
                    smart.change_audio(kind,pending[kind])
        def finish(ok):
            self.sound_busy = False
            self.tv.indicators.changed()
            if not self.cancel.is_set() and self.page == 2:
                self.feedback.set_text(' ' if ok else 'Não foi possível ajustar o áudio.')
                self.last = None
            if self.sound_pending and not self.sound_timer:
                self.flush_sound()
            elif not self.cancel.is_set() and self.page == 2 and not self.sound_pending and not self.sound_timer:
                self.refresh()
        self.tv.run_job(work, lambda _: finish(True), lambda: finish(False))
        return False

    def sound_page(self, volume, muted, sinks):
        if self.sound_widgets is None:
            value = self.row('Volume','')
            scale = style(Gtk.Scale.new_with_range(Gtk.Orientation.HORIZONTAL,0,100,1),'volume-scale')
            scale.set_draw_value(False)
            scale.set_hexpand(True)
            scale.set_size_request(-1,self.px(48))
            def move(widget):
                if not self.sound_sync:
                    target = round(widget.get_value())
                    value.set_text(f'{target}%')
                    self.queue_sound('volume',target)
            scale.connect('value-changed',move)
            self.content.add(scale)
            mute = Gtk.ToggleButton(label='Silenciar')
            def toggle(widget):
                if not self.sound_sync:
                    widget.set_label('Reativar som' if widget.get_active() else 'Silenciar')
                    self.queue_sound('mute',widget.get_active())
            mute.connect('toggled',toggle)
            self.content.add(mute)
            self.content.add(label('SAÍDA DE ÁUDIO','eyebrow'))
            output = Choice(self,'Saída de áudio',changed=lambda ident:self.queue_sound('sink',int(ident)))
            self.content.add(output)
            def test():
                from .afterhours import chime
                self.tv.run_job(lambda:chime([392,494,587,784]),lambda _:None)
            self.button('Testar som',test)
            self.content.add(label('A saída escolhida passa a ser a predefinida do sistema.', 'hint'))
            self.sound_widgets = (value,scale,mute,output,())
        value,scale,mute,output,previous = self.sound_widgets
        self.sound_sync = True
        try:
            value.set_text(f'{volume}%' if volume is not None else 'Indisponível')
            scale.set_sensitive(volume is not None)
            if volume is not None:
                scale.set_value(min(100,max(0,volume)))
            mute.set_sensitive(muted is not None)
            mute.set_active(bool(muted))
            mute.set_label('Reativar som' if muted else 'Silenciar')
            signature = tuple((index,name) for index,name,_ in sinks)
            if signature != previous:
                output.set_options(signature)
                self.sound_widgets = (value,scale,mute,output,signature)
            active = next((str(index) for index,_,used in sinks if used),None)
            if active:
                output.set_active_id(active)
            else:
                output.set_active_id(None)
            output.set_sensitive(bool(signature))
        finally:
            self.sound_sync = False

    def picture_page(self, screens):
        active = [name for name,info in screens.items() if info['active']]
        for name,info in screens.items():
            current = info['current']
            self.row(name + (' · principal' if info['primary'] else ''),
                     f'{current[0]} · {current[1]} Hz' if current else 'Ligado, inativo')
        if len(active)==1:
            for name,info in screens.items():
                if name not in active and info['modes']:
                    self.button('Experimentar '+name,lambda name=name:self.try_display(name,*screens[name]['modes'][0]))
        if len(active) != 1 or not screens[active[0]]['current']:
            self.content.add(label('A alteração de modo exige apenas um ecrã ativo. Configurações com vários ecrãs ficam para manutenção.', 'hint'))
            return
        output = active[0]
        self.content.add(label('RESOLUÇÃO E FREQUÊNCIA', 'eyebrow'))
        modes = screens[output]['modes']
        active = str(modes.index(screens[output]['current'])) if screens[output]['current'] in modes else None
        combo = Choice(self,'Resolução e frequência',
                       [(str(i),f'{mode} · {rate} Hz') for i,(mode,rate) in enumerate(modes)],active)
        self.content.add(combo)
        def apply():
            ident = combo.get_active_id()
            index = int(ident) if ident is not None else -1
            if 0 <= index < len(modes) and modes[index] != screens[output]['current']:
                self.try_display(output,*modes[index])
        style(self.button('Experimentar modo',apply),'pref-primary')
        self.content.add(label('O ecrã regressa ao modo anterior após 15 segundos sem confirmação. A alteração é apenas para esta sessão.', 'hint'))

    def try_display(self, output, mode, rate):
        if self.awaiting:
            return
        self.awaiting = self.display_busy = True
        self.content.set_sensitive(False)
        self.close_button.set_sensitive(False)
        self.feedback.set_text('A experimentar o modo de imagem…')
        def reset(message):
            if self.cancel.is_set():
                return
            self.awaiting = self.display_busy = False
            self.content.set_sensitive(True)
            self.close_button.set_sensitive(True)
            self.feedback.set_text(message)
            self.refresh()
        def started(child):
            if self.cancel.is_set():
                child.stdin.close()
                return
            self.trial = child
            box = Gtk.MessageDialog(transient_for=self, modal=True,
                      message_type=Gtk.MessageType.QUESTION, buttons=Gtk.ButtonsType.NONE,
                      text='Manter esta imagem?')
            style_popup(box)
            box.format_secondary_text('O modo anterior regressa automaticamente se não confirmares.')
            box.add_button('Reverter',Gtk.ResponseType.CANCEL)
            box.add_button('Manter',Gtk.ResponseType.OK)
            box.set_default_response(Gtk.ResponseType.CANCEL)
            deadline = time.monotonic()+14
            def expire():
                if child.poll() is not None or time.monotonic() >= deadline:
                    box.response(Gtk.ResponseType.CANCEL)
                    return False
                return True
            timer = GLib.timeout_add(250,expire)
            reply = box.run()
            if GLib.MainContext.default().find_source_by_id(timer):
                GLib.source_remove(timer)
            box.destroy()
            self.trial = None
            def finished(code):
                reset('Modo confirmado para esta sessão.' if code == 0 else
                      'Modo anterior restaurado.' if code == 2 else 'Não foi possível confirmar a recuperação.')
            self.tv.run_job(lambda: display_trial.finish_trial(child,reply==Gtk.ResponseType.OK),
                            finished,lambda:reset('Verifica a imagem ou regressa à sessão de manutenção.'))
        self.tv.run_job(lambda:display_trial.start_trial(output,mode,rate),started,
                        lambda:reset('Não foi possível experimentar este modo.'))

    def appearance_page(self):
        current = self.tv.appearance
        self.content.add(label('CENÁRIO DO INÍCIO', 'eyebrow'))
        scene = Choice(self,'Cenário do início',
                       zip(smart.SCENES,('Sala','Cinema','Música','Xadrez')),current['scene'])
        self.content.add(scene)
        self.content.add(label('MODO AMBIENTE', 'eyebrow'))
        ambient = Choice(self,'Modo ambiente',
                         [(str(delay),f'{delay} minutos' if delay else 'Desativado') for delay in smart.DELAYS],
                         str(current['ambient']))
        self.content.add(ambient)
        reduced = Gtk.CheckButton(label='Reduzir animações')
        reduced.set_active(current['reduced'])
        self.content.add(reduced)
        def apply():
            value = {'scene':scene.get_active_id(),'ambient':int(ambient.get_active_id() or 0),
                     'reduced':reduced.get_active()}
            try:
                smart.save_appearance(value)
                self.tv.apply_appearance(value)
                self.feedback.set_text('Preferências guardadas.')
            except OSError:
                self.feedback.set_text('Não foi possível guardar as preferências.')
        style(self.button('Aplicar preferências',apply),'pref-primary')

    def system_page(self, cpu, used, total, free, temp, services):
        old = self.previous_cpu
        self.previous_cpu = cpu
        load = 100*(1-(cpu[1]-old[1])/(cpu[0]-old[0])) if old and cpu[0]>old[0] else None
        self.row('CPU', 'A medir…' if load is None else f'{load:.0f}%')
        self.row('Memória',f'{used:.1f} de {total:.1f} GiB')
        self.row('Armazenamento',f'{free:.1f} GiB livres')
        self.row('Temperatura',f'{temp:.0f} °C' if temp else 'Sem sensor')
        self.services(*services)

    def power_page(self,data):
        if self.power_widgets is None:
            title=label('', 'power-level')
            self.content.add(title)
            charge=style(Gtk.ProgressBar(),'charge')
            charge.set_no_show_all(True)
            self.content.add(charge)
            fields=self.facts(('Estado','Corrente elétrica','Autonomia estimada',
                                             'Capacidade de carga','Capacidade de origem','Saúde estimada'))
            self.content.add(label('Só a saída para manutenção exige o anfitrião.', 'hint'))
            self.button('Reiniciar o Acer', lambda: self.confirm_network('reboot'))
            self.button('Desligar o Acer', lambda: self.confirm_network('poweroff'))
            self.button('Terminar sessão ADEGA', self.maintenance)
            self.power_widgets=title,charge,fields
        title,charge,fields=self.power_widgets
        pct=data.get('pct')
        title.set_text(f'{pct}%' if pct is not None else 'Alimentação')
        charge.set_visible(pct is not None)
        charge.set_fraction((pct or 0)/100)
        ac={True:'Ligada',False:'Desligada',None:'Sem dados'}[data['ac']]
        for widget,value in zip(fields,[data['state'],ac]+[data.get(k,'—') for k in ('left','full','design','health')]):
            widget.set_text(value)

    def maintenance(self):
        self.action('maintenance')


def show_settings(tv):
    if not (tv.modal or tv.opening or tv.active_app or tv.maintenance_requested or tv.closed):
        tv.shade.show()
        tv.modal = Settings(tv)
