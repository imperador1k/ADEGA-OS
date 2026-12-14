"""Native GTK widgets, including non-blocking kiosk dialogs."""
from gi.repository import Gdk, Gtk
from .theme import set_image


def style(widget, css, active=True):
    context = widget.get_style_context()
    if active:
        context.add_class(css)
    else:
        context.remove_class(css)
    return widget


def label(text, css):
    return style(Gtk.Label(label=text, xalign=0), css)


def column():
    return Gtk.Box(orientation=Gtk.Orientation.VERTICAL)


def tile(key, data, tall):
    name, description = data[:2]
    button = style(style(Gtk.Button(), 'tile'), key)
    button.get_accessible().set_name(name)
    button.get_accessible().set_description(description)
    content = column() if tall else Gtk.Box()
    text = column()
    text.set_valign(Gtk.Align.CENTER)
    text.add(label(name, 'name'))
    button.detail = label(description, 'desc')
    text.add(button.detail)
    content.pack_start(text, True, True, 0)
    button.picture = Gtk.Image()
    button.picture.set_valign(Gtk.Align.CENTER)
    if tall:
        style(button, 'poster')
        content.set_valign(Gtk.Align.CENTER)
        content.pack_start(button.picture, False, False, 0)
        content.reorder_child(button.picture, 0)
        for child in text.get_children():
            child.set_xalign(.5)
    else:
        content.pack_end(button.picture, False, False, 0)
    button.add(content)
    return button


def dialog(parent, title, detail, maintenance, respond):
    box = Gtk.Dialog(transient_for=parent, modal=True, resizable=False, decorated=False)
    box.set_title(title)
    style(box, 'adega-dialog')
    content = box.get_content_area()
    content.set_border_width(parent.px(32))
    content.set_spacing(parent.px(14))
    content.add(label('ADEGA   /   ' + ('MANUTENÇÃO' if maintenance else 'AVISO'), 'eyebrow'))
    content.add(label(title, 'heading'))
    body = label(detail, 'body')
    body.set_line_wrap(True)
    body.set_max_width_chars(47)
    content.add(body)
    buttons = Gtk.Box(spacing=parent.px(12), margin_top=parent.px(13))
    content.add(buttons)
    cancel = Gtk.Button(label='Cancelar' if maintenance else 'Voltar à ADEGA')
    cancel.connect('clicked', lambda *_: box.response(Gtk.ResponseType.CANCEL))
    buttons.add(cancel)
    if maintenance:
        confirm = Gtk.Button(label='Terminar sessão')
        confirm.connect('clicked', lambda *_: box.response(Gtk.ResponseType.OK))
        buttons.add(confirm)

        def steer(widget, event):
            if event.keyval in (Gdk.KEY_Left, Gdk.KEY_Right):
                (cancel if event.keyval == Gdk.KEY_Left else confirm).grab_focus()
                return True
            return False
        box.connect('key-press-event', steer)
    box.connect('response', respond)
    box.show_all()
    cancel.grab_focus()
    return box
