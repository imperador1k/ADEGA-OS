"""Non-privileged, fixed verbs only. Never accept a command, URL or file name."""
import json, os, pwd, socket, struct, time
from pathlib import Path
from gi.repository import GLib, Gtk
from .widgets import label

ROOT=Path('/opt/adega-update/runtime')
def request(action='status',candidate=''):
    if action not in ('status','check','install','defer','fetch'):raise ValueError
    try:
        with socket.socket(socket.AF_UNIX) as s:
            s.settimeout(2)
            s.connect(str(ROOT/'updates.sock'))
            if struct.unpack('3i',s.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=pwd.getpwnam('imperador1k').pw_uid:
                raise ValueError
            s.sendall(json.dumps(dict(action=action,candidate=candidate)).encode())
            return json.loads(s.makefile('rb').readline(32768))
    except Exception:
        return {'summary':'Atualizador indisponível. Confirma a instalação do serviço.'}

def watch(window):
    if not (ROOT/'current').is_symlink():return
    started=Path(__file__).resolve().parents[2].name
    window.update_input=time.monotonic()
    def activity(*args):
        window.update_input=time.monotonic()
        return False
    window.connect('event',activity)
    server=socket.socket(socket.AF_UNIX)
    server.bind('\0adega-update-gtk')
    server.listen(4)
    server.setblocking(False)
    def ready(*_):
        try:
            with server.accept()[0] as c:
                c.settimeout(.05)
                if struct.unpack('3i',c.getsockopt(socket.SOL_SOCKET,socket.SO_PEERCRED,12))[1]!=pwd.getpwnam('imperador1k').pw_uid:return True
                modal=window.modal
                safe=not (window.active_app or window.opening or window.closed or window.maintenance_requested or
                    modal and (getattr(modal,'page',None)!=7 or getattr(modal,'picker',None)))
                idle=not modal and time.monotonic()-window.update_input>900
                c.sendall(json.dumps(dict(safe=bool(safe),idle=idle,version=started)).encode())
        except OSError:pass
        return True
    def reload_tv(*_):
        try:
            if (ROOT/'reload').read_text()==os.readlink(ROOT/'current')!=started and not window.active_app:
                Gtk.main_quit()
        except OSError:pass
        return True
    window.timers.extend([GLib.io_add_watch(server.fileno(),GLib.IO_IN,ready),GLib.timeout_add_seconds(2,reload_tv)])
    window.connect('destroy',lambda *_:server.close())

def page(dialog,data):
    if dialog.update_label is None:
        dialog.content.add(label('ADEGA Update','shelf'))
        dialog.update_label=label('','deck')
        dialog.update_label.set_line_wrap(True)
        dialog.update_label.set_max_width_chars(47)
        dialog.content.add(dialog.update_label)
        def run(action):
            candidate=dialog.update_candidate
            dialog.feedback.set_text('A enviar pedido…')
            dialog.tv.run_job(lambda:request(action,candidate),lambda *_:dialog.refresh())
        def pair(a,b):
            row=Gtk.Box(homogeneous=True,spacing=dialog.px(12))
            dialog.content.add(row)
            result=[]
            for title,verb in (a,b):
                button=Gtk.Button(label=title)
                button.connect('clicked',lambda _,v=verb:run(v))
                row.add(button)
                result.append(button)
            return result
        _,dialog.transfer=pair(('Procurar atualizações','check'),('Transferir','fetch'))
        dialog.apply_now,dialog.later=pair(('Atualizar agora','install'),('Atualizar mais tarde','defer'))
        dialog.details=Gtk.Button(label='Novidades e histórico')
        def toggle(button):
            dialog.show_history=not getattr(dialog,'show_history',False)
            button.set_label('Voltar ao resumo' if dialog.show_history else 'Novidades e histórico')
            dialog.refresh()
        dialog.details.connect('clicked',toggle)
        dialog.content.add(dialog.details)
        dialog.content.add(label('Canal e recuperação no Perfil do proprietário.','hint'))
    dialog.update_candidate=data.get('candidate','')
    dialog.apply_now.set_sensitive(bool(dialog.update_candidate))
    dialog.later.set_sensitive(bool(dialog.update_candidate))
    dialog.transfer.set_sensitive(data.get('status')=='OFFER')
    def date(k):return time.strftime('%d/%m %H:%M',time.localtime(data[k])) if data.get(k) else '—'
    info=f"\nÚltima consulta · {date('last')}    Próxima · {date('next')}\nPacote · {data.get('size',0)/1048576:.1f} MiB   Livre · {data.get('free',0)/1073741824:.1f} GiB"
    lines=data['summary'].splitlines()
    if getattr(dialog,'show_history',False):
        detail='\n'.join(lines[2:]) or 'Ainda não há novidades ou operações registadas.'
        dialog.update_label.set_text(detail[:280])
    else:
        dialog.update_label.set_text('\n'.join(lines[:2])+info)
    dialog.feedback.set_text('')
