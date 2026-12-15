"""ADEGA selection rows and modal option lists; no native combo popups."""
from gi.repository import Gdk, Gtk
from .widgets import column, label, style


def style_popup(box):
    """Style the real dialog and its content, not the structural children."""
    box.set_name('adega-popup')
    style(box,'adega-picker')
    style(box.get_content_area(),'picker-surface')
    style(box.get_action_area(),'picker-surface')
    return box


class Choice(Gtk.Button):
    def __init__(self, owner, title, options=(), active=None, changed=None):
        super().__init__()
        self.owner, self.title, self.changed = owner, title, changed
        self.options = ()
        self.active = None
        style(self, 'choice-row')
        row = Gtk.Box(spacing=owner.px(12))
        self.value = label('', 'choice-value')
        self.value.set_ellipsize(3)
        self.value.set_max_width_chars(40)
        row.pack_start(self.value, True, True, 0)
        row.pack_end(label('›','choice-arrow'), False, False, 0)
        self.add(row)
        self.connect('clicked', self.open)
        self.set_options(options)
        self.set_active_id(active)

    def set_options(self, options):
        self.options = tuple((str(key),str(name)) for key,name in options)
        self.set_active_id(self.active)
        self.set_sensitive(bool(self.options))

    def set_active_id(self, active):
        names = dict(self.options)
        active = str(active) if active is not None else None
        self.active = active if active in names else None
        name = names.get(self.active,'Selecionar' if names else 'Indisponível')
        self.value.set_text(name)
        self.get_accessible().set_name(self.title + ': ' + name)

    def get_active_id(self):
        return self.active

    def open(self, *_):
        owner = self.owner
        if owner.picker is not None or owner.awaiting or not self.options or owner.cancel.is_set():
            return
        box = Gtk.Dialog(transient_for=owner, modal=True, decorated=False,
                         resizable=False, destroy_with_parent=True)
        box.set_title(self.title)
        box.set_position(Gtk.WindowPosition.CENTER_ON_PARENT)
        box.set_default_size(owner.px(530), -1)
        style_popup(box)
        owner.picker = box
        surface = box.get_content_area()
        surface.set_border_width(0)
        body = column()
        body.set_border_width(owner.px(24))
        body.set_spacing(owner.px(12))
        surface.pack_start(body,True,True,0)
        heading = Gtk.Box(spacing=owner.px(10))
        heading.pack_start(label(self.title,'picker-title'),True,True,0)
        close = style(Gtk.Button(label='×'),'pref-close')
        close.get_accessible().set_name('Cancelar seleção')
        heading.pack_end(close,False,False,0)
        body.add(heading)
        body.add(label('Seleciona uma opção', 'hint'))
        scroll = style(Gtk.ScrolledWindow(),'picker-scroll')
        scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        scroll.set_min_content_height(owner.px(min(len(self.options),5)*48+8))
        choices = style(column(),'picker-list')
        choices.set_spacing(owner.px(5))
        scroll.add(choices)
        style(scroll.get_child(),'picker-viewport')
        body.add(scroll)
        buttons = []
        selected = None

        def dismiss(*_):
            box.destroy()

        def choose(button, key):
            if key not in dict(self.options) or owner.cancel.is_set():
                dismiss()
                return
            self.set_active_id(key)
            dismiss()
            if self.changed is not None and not owner.cancel.is_set():
                self.changed(key)

        for key, name in self.options:
            button = style(Gtk.Button(),'picker-option')
            row = Gtk.Box(spacing=owner.px(12))
            value = label(name,'choice-value')
            value.set_line_wrap(True)
            value.set_max_width_chars(40)
            row.pack_start(value,True,True,0)
            row.pack_end(label('✓' if key == self.active else '','picker-check'),False,False,0)
            button.add(row)
            button.get_accessible().set_name(name + (' · selecionado' if key == self.active else ''))
            style(button,'chosen',key == self.active)
            button.connect('clicked',choose,key)
            choices.add(button)
            buttons.append(button)
            if key == self.active:
                selected = button

        def destroyed(*_):
            if owner.picker is box:
                owner.picker = None
            if not owner.cancel.is_set() and self.get_parent() is not None:
                self.grab_focus()

        def keypress(widget,event):
            if event.keyval == Gdk.KEY_Escape:
                dismiss()
                return True
            if event.keyval in (Gdk.KEY_Up,Gdk.KEY_Down):
                focus = box.get_focus()
                if focus in buttons:
                    index = buttons.index(focus)
                    if event.keyval == Gdk.KEY_Up and index == 0:
                        close.grab_focus()
                    else:
                        buttons[max(0,min(len(buttons)-1,index + (1 if event.keyval == Gdk.KEY_Down else -1)))].grab_focus()
                else:
                    (selected or buttons[0]).grab_focus()
                return True
            return False

        close.connect('clicked',dismiss)
        box.connect('response',dismiss)
        box.connect('destroy',destroyed)
        box.connect('key-press-event',keypress)
        box.show_all()
        (selected or buttons[0]).grab_focus()
