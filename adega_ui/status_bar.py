"""Non-interactive readouts share the existing clock and settings focus target."""
import time
from gi.repository import Gio, GLib, Gtk
from . import telemetry
from .widgets import label, style


class StatusBar(Gtk.Box):
    def __init__(self, tv):
        super().__init__(valign=Gtk.Align.CENTER)
        self.tv=tv
        self.busy=False
        self.warned=False
        self.last=-100
        self.debounce=0
        self.items=[]
        for title in ('Wi-Fi','Ethernet','Volume','Bateria','Corrente'):
            box=style(Gtk.Box(valign=Gtk.Align.CENTER),'readout')
            icon=Gtk.Image()
            text=label('', 'reading')
            box.add(icon)
            box.add(text)
            box.set_no_show_all(True)
            box.get_accessible().set_name(title)
            self.add(box)
            self.items.append((box,icon,text))
        self.monitor=Gio.NetworkMonitor.get_default()
        self.handler=self.monitor.connect('network-changed',self.changed)
        self.connect('destroy',self.close)
        self.alert=style(label('', 'notice'),'low-power')
        self.alert.set_halign(Gtk.Align.END)
        self.alert.set_valign(Gtk.Align.START)
        self.alert.set_no_show_all(True)
        tv.root.add_overlay(self.alert)
        tv.root.set_overlay_pass_through(self.alert,True)
        self.hide_timer=0

    def close(self,*_):
        self.monitor.disconnect(self.handler)
        for timer in (self.debounce,self.hide_timer):
            if timer:
                GLib.source_remove(timer)

    def resize(self):
        self.set_spacing(self.tv.px(10))
        self.alert.set_margin_top(self.tv.px(94))
        self.alert.set_margin_end(self.tv.px(72))
        for box,icon,_ in self.items:
            box.set_spacing(self.tv.px(4))
            icon.set_pixel_size(self.tv.px(19))

    def changed(self,*_):
        if not self.debounce:
            self.debounce=GLib.timeout_add(850,self.event)

    def event(self):
        self.debounce=0
        self.refresh(True)
        return False

    def refresh(self,force=False):
        if self.busy or self.tv.closed or (not force and time.monotonic()-self.last<10):
            return
        self.busy=True
        self.last=time.monotonic()
        self.tv.run_job(telemetry.indicators,self.update,self.update)

    def update(self,data=None):
        self.busy=False
        if not data or self.tv.closed:
            return
        power,signal,wired,radio,volume,muted=data
        def put(index,symbol,value='',visible=True):
            box,icon,text=self.items[index]
            if visible:
                if icon.get_property('icon-name')!=symbol:
                    icon.set_from_icon_name(symbol,Gtk.IconSize.MENU)
                if text.get_text()!=value:
                    text.set_text(value)
                icon.show()
                text.set_visible(bool(value))
            box.set_visible(visible)
        strength=('excellent' if signal>=75 else 'good' if signal>=50 else 'ok' if signal>=25 else 'weak') if signal is not None else 'none'
        put(0,'network-wireless-disabled-symbolic' if radio=='disabled' else 'network-wireless-signal-'+strength+'-symbolic',
            f'{signal}%' if signal is not None else '–' if radio=='enabled' else '?' if radio!='disabled' else '')
        put(1,'network-wired-symbolic','',wired)
        put(2,'audio-volume-muted-symbolic' if muted else 'audio-volume-high-symbolic',
            '' if muted else f'{volume}%' if volume is not None else '–')
        pct=power.get('pct')
        if pct is not None:
            level='level-'+str(min(90 if power['state']=='A carregar' else 100,pct//10*10))
            charging='-charging' if power['state']=='A carregar' else ''
            put(3,'battery-'+level+charging+'-symbolic',f'{pct}%')
        else:
            put(3,'battery-missing-symbolic','–',power['state']!='Sem bateria')
        put(4,'ac-adapter-symbolic','',power['ac'] is True)
        warn=telemetry.low(power,self.warned)
        if not warn:
            self.alert.hide()
        if warn and not self.warned and not (self.tv.active_app or self.tv.opening or self.tv.modal):
            self.alert.set_text(f'Bateria a {pct}% · Liga o Acer à corrente.')
            self.alert.show()
            def hide():
                self.alert.hide()
                self.hide_timer=0
                return False
            if self.hide_timer:
                GLib.source_remove(self.hide_timer)
            self.hide_timer=GLib.timeout_add_seconds(8,hide)
        self.warned=warn and (self.warned or self.alert.get_visible())
