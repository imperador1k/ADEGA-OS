"""Read-only, credential-free view of the local game. No external URL arguments."""
import array
import threading
from .picker import Choice
import http.client
import json
import math
import socket
import ssl
import subprocess
import time
from functools import lru_cache

from gi.repository import Gdk, GdkPixbuf, GLib, Gtk
from . import system
from .web_connect import HOST, PORT, URL
from .widgets import column, label, style

CARD=('After Hours','ADEGA Originals','arch','#492814','#815537','#efcf8e',None)


@lru_cache(maxsize=3)
def qr(pin):
    if not pin or len(pin)!=6 or not pin.isascii() or not pin.isdigit():
        return b''
    return system.command(system.QR,'-t','PNG','-s','10','-m','4','-o','-',URL+'after/#'+pin,binary=True)


def read_screen(command=None,*,display=True):
    ip=system.current_ip()
    if not system.endpoint(ip):
        return None
    with socket.create_connection((ip,PORT),timeout=2) as raw:
        with ssl.create_default_context().wrap_socket(raw,server_hostname=HOST) as tls:
            body=json.dumps(command).encode() if command else b''
            path='POST /api/party/tv' if command else 'GET /api/party/screen'
            headers=(f'{path} HTTP/1.1\r\nHost: {HOST}:{PORT}\r\nOrigin: https://{HOST}:{PORT}\r\n'
                     f'Content-Type: application/json\r\nContent-Length: {len(body)}\r\nConnection: close\r\n\r\n')
            if display and not command:
                headers=headers.replace('Connection: close','X-Adega-Display: tv\r\nConnection: close')
            tls.sendall(headers.encode()+body)
            with http.client.HTTPResponse(tls) as response:
                response.begin()
                if command:
                    return json.loads(response.read(65536)).get('message','Confirma no telemóvel em Anfitrião · Gerir sala.' if response.status==200 else 'Pedido recusado.')
                if response.status!=200:
                    return None
                data=json.loads(response.read(65536))
                return data,qr(data.get('pin'))


def chime(notes):
    samples=array.array('h')
    for f in notes:
        if f not in (392,494,587,698,784):
            return
        for n in range(4800):
            samples.append(int(6800*math.sin(math.tau*f*n/24000)*min(n/160,1)*(1-n/4800)))
    try:
        subprocess.run(['/usr/bin/paplay','--raw','--format=s16le','--rate=24000','--channels=1'],
                       input=samples.tobytes(),stderr=subprocess.DEVNULL,timeout=4)
    except (OSError,subprocess.SubprocessError):
        pass


class Wheel(Gtk.Fixed):
    """A ring of player initials with a fixed pointer. No embedded browser or video."""
    def __init__(self,px,names,target):
        super().__init__()
        self.set_halign(Gtk.Align.CENTER)
        self.set_size_request(px(340),px(340))
        self.px=px
        self.names=names
        self.target=names.index(target)
        self.markers=[]
        for i,name in enumerate(names):
            marker=label(name[:1].upper(),'marker')
            marker.set_size_request(px(32),px(32))
            marker.set_xalign(.5)
            self.put(marker,0,0)
            self.markers.append(marker)
        self.pointer=label('▼','eyebrow')
        self.put(self.pointer,px(161),0)
        self.spin(0)

    def spin(self,left):
        n=len(self.names)
        steps=left*left*.24*n-self.target
        for i,marker in enumerate(self.markers):
            angle=math.tau*(i+steps)/n
            self.move(marker,self.px(154+129*math.sin(angle)),self.px(154-129*math.cos(angle)))
            style(marker,'winner',(i+round(steps))%n==0)


class Television(Gtk.Window):
    def __init__(self,parent):
        super().__init__(transient_for=parent,modal=True,decorated=False,title='ADEGA After Hours')
        self.tv=parent
        self.px=parent.px
        self.picker=None
        self.awaiting=False
        self.cancel=threading.Event()
        px=parent.px
        self.last=self.wheel=None
        self.dead=self.waiting=False
        self.ends=0
        self.duration=0
        self.mute=False
        self.reduced=parent.appearance['reduced']
        self.set_default_size(*parent.dimensions)
        root=style(style(column(),'scene'),'Gaming')
        self.add(root)
        layout=style(column(),'night')
        root.pack_start(layout,True,True,0)
        layout.set_spacing(px(14))
        header=Gtk.Box(spacing=px(14))
        header.pack_start(label('ADEGA   /   ORIGINALS','eyebrow'),True,True,0)
        self.clock=label('','time')
        header.add(self.clock)
        for text,action in [('Som ligado',self.sound),('Movimento',self.motion),('Voltar',lambda _:self.destroy())]:
            b=Gtk.Button(label=text)
            b.connect('clicked',action)
            header.add(b)
        layout.add(header)
        self.bar=Gtk.ProgressBar()
        layout.add(self.bar)
        self.stack=Gtk.Stack(transition_duration=320,homogeneous=False)
        layout.pack_start(self.stack,True,True,0)
        self.note=label('A ligar à sala…','deck')
        layout.add(self.note)
        self.connect('destroy',self.close_view)
        self.connect('key-press-event',self.key)
        self.fullscreen()
        self.show_all()
        self.refresh()
        self.timer=GLib.timeout_add(850,self.refresh)
        self.animation=GLib.timeout_add(100,self.frame)

    def motion(self,b):
        self.reduced=not self.reduced
        b.set_label('Sem animações' if self.reduced else 'Movimento')

    def sound(self,b):
        self.mute=not self.mute
        b.set_label('Silêncio' if self.mute else 'Som ligado')

    def key(self,_,event):
        if event.keyval==Gdk.KEY_Escape:
            self.destroy()
            return True
        return False

    def close_view(self,*_):
        self.dead=True
        self.cancel.set()
        for timer in (self.timer,self.animation):
            GLib.source_remove(timer)
        self.tv.modal=None
        if not self.tv.closed:
            self.tv.focus_card()

    def frame(self):
        if self.duration:
            left=max(0,self.ends-time.monotonic())
            self.clock.set_text(f'{math.ceil(left):02d} s')
            self.bar.set_fraction(min(1,left/self.duration))
            if self.wheel:
                self.wheel.spin(0 if self.reduced else left)
        return True

    def propose(self,command):
        if self.awaiting or self.dead:
            return
        self.awaiting=True
        self.note.set_text('A enviar o pedido…')
        def done(message=None):
            self.awaiting=False
            if not self.dead:
                self.note.set_text(message or 'Sem confirmação. Consulta o telemóvel.')
        self.tv.run_job(lambda:read_screen(command),done,done)

    def setup(self,page,meta):
        grid=Gtk.Grid(column_spacing=self.px(24),row_spacing=self.px(9))
        grid.set_halign(Gtk.Align.CENTER)
        page.add(grid)
        def row(n,title,items,default):
            grid.attach(label(title,'deck'),0,n,1,1)
            choice=Choice(self,title,items,default)
            grid.attach(choice,1,n,1,1)
            return choice.get_active_id
        game=row(0,'Jogo',meta['games'].items(),'quiz')
        rounds=row(1,'Rondas',[(x,str(x)) for x in (1,3,5,8,12)],3)
        category=row(2,'Categoria',[(v,v) for v in ['Todas',*meta['categories']]],'Todas')
        diff=row(3,'Dificuldade',[(v,v) for v in ('Todas','Fácil','Médio','Difícil')],'Todas')
        team=row(4,'Modo',[('0','Individual'),('1','Equipas')],'0')
        create=Gtk.Button(label='Criar sala')
        create.connect('clicked',lambda _:self.propose(dict(command='create',game=game(),
            rounds=int(rounds()),category=category(),difficulty=diff(),teams=team()=='1')))
        grid.attach(create,0,5,2,1)

    def refresh(self):
        if not self.waiting:
            self.waiting=True
            def safe():
                try:
                    return read_screen()
                except (OSError,ValueError,http.client.HTTPException):
                    return None
            self.tv.run_job(safe,self.render,lambda:self.render(None))
        return True

    def render(self,payload):
        self.waiting=False
        if self.dead:
            return
        data,png=payload or ({'phase':'offline'},b'')
        phase=data['phase']
        players=data.get('players',[])
        key=(phase,data.get('room'),data.get('step'),tuple(p.get('online') for p in players) if phase=='lobby' else (),data.get('proposal'))
        if self.last==key:
            return
        if self.picker is not None:
            self.picker.destroy()
        self.last=key
        self.wheel=None
        self.clock.set_text('')
        self.duration=data.get('duration',0) if data.get('end') else 0
        self.ends=time.monotonic()+data.get('end',0)-data.get('now',0)
        self.bar.set_fraction(0)
        px=self.tv.px
        page=column()
        page.set_valign(Gtk.Align.CENTER)
        page.set_spacing(px(17))
        def line(value,css='deck',container=page):
            w=label(value,css)
            w.set_line_wrap(True)
            w.set_line_wrap_mode(2)
            w.set_max_width_chars(52)
            container.add(w)
            return w
        self.note.set_text('Abre o ADEGA Remote no telemóvel e escolhe After Hours.')
        if phase in ('idle','offline'):
            line('After Hours','headline')
            line('A sala está à tua espera.' if payload else 'À espera do serviço de jogos…','question')
            self.note.set_text('Anfitrião · Abre uma sala no ADEGA Remote.' if payload else 'Confirma a rede local e o serviço Remote Web.')
        elif phase=='lobby':
            line(data.get('group','After Hours') if data.get('group','Amigos')!='Amigos' else 'After Hours','question')
            self.note.set_text('Lê o QR da sala ou usa o PIN no ADEGA Remote. Escolhe uma alcunha e uma mascote.')
            if data.get('guide'):
                line(data['guide']['rule'],'deck')
            row=Gtk.Box(spacing=px(54))
            page.add(row)
            if png:
                loader=GdkPixbuf.PixbufLoader.new_with_type('png')
                loader.write(png)
                loader.close()
                size=px(310)
                row.add(Gtk.Image.new_from_pixbuf(loader.get_pixbuf().scale_simple(size,size,GdkPixbuf.InterpType.NEAREST)))
            side=column()
            side.set_spacing(px(10))
            row.add(side)
            line('PIN DA SALA    /    '+data['title'].upper(),'eyebrow',side)
            line(data['pin'][:3]+'  '+data['pin'][3:],'headline',side)
            line(f'{len(players)} à mesa    ·    '+str(data['rounds'])+(' ronda' if data['rounds']==1 else ' rondas'),'deck',side)
            if players:
                grid=Gtk.Grid(column_homogeneous=True,column_spacing=px(12),row_spacing=px(5))
                page.add(grid)
                for i,p in enumerate(players):
                    w=label(('○ ' if p.get('online') is False else '')+p['avatar']+'  '+p['name'],'player')
                    w.set_ellipsize(3)
                    w.set_max_width_chars(19)
                    grid.attach(w,i%5,i//5,1,1)
        elif phase=='paused':
            line('Pausa','headline')
            line('A ronda continua quando o anfitrião retomar.','deck')
            self.note.set_text('Mantém a sala aberta no telemóvel.')
        else:
            line(data['title'].upper()+f"    /    {data['round']:02d} DE {data['rounds']:02d}",'eyebrow')
            if phase in ('result','podium'):
                result=data.get('result',{})
                ranking=data['ranking']
                line(result.get('title','O pódio da noite'),'question')
                if result.get('note'):
                    line(result['note'])
                bars=result.get('bars',[])
                if bars:
                    grid=Gtk.Grid(column_homogeneous=True,column_spacing=px(30),row_spacing=px(9))
                    page.add(grid)
                    for i,(name,count) in enumerate(sorted(bars,key=lambda x:-x[1])[:9]):
                        item=column()
                        t=label(f'{count}   ·   {name}','deck')
                        t.set_max_width_chars(26)
                        t.set_ellipsize(3)
                        item.add(t)
                        meter=Gtk.ProgressBar()
                        meter.set_fraction(count/max(1,len(players)))
                        item.add(meter)
                        grid.attach(item,i%3,i//3,1,1)
                podium=Gtk.Box(homogeneous=True,spacing=px(16))
                page.add(podium)
                for i,p in enumerate(ranking[:3]):
                    place=next(j for j,x in enumerate(ranking,1) if x['score']==p['score'])
                    w=label(f"{place:02d}   {p['name']}\n{p['score']} pts",'podium')
                    w.set_ellipsize(3)
                    w.set_max_width_chars(19)
                    podium.add(w)
                self.note.set_text('Até à próxima noite.' if phase=='podium' else 'Classificação provisória   ·   A próxima ronda está nas mãos do anfitrião.')
            else:
                if phase=='spin':
                    names=['Equipa Ouro','Equipa Cobre'] if data['category']=='Equipas' else [p['name'] for p in players]
                    self.wheel=Wheel(px,names,data['actor'])
                    page.add(self.wheel)
                else:
                    if data.get('actor'):
                        line('✦    '+data['actor'],'shelf')
                    line(data['prompt'],'question')
                if data.get('roles'):
                    line('   /   '.join(data['roles']))
                options=data['options']
                if len(options)<=6:
                    grid=Gtk.Grid(column_homogeneous=True,column_spacing=px(20),row_spacing=px(16))
                    page.add(grid)
                    for i,v in enumerate(options):
                        t=label(chr(65+i)+'    '+v,'option')
                        t.set_max_width_chars(30)
                        t.set_ellipsize(3)
                        grid.attach(t,i%2,i//2,1,1)
                self.note.set_text({'clues':'À vez, deem uma pista sem dizer a palavra.',
                    'defence':'Defesa e acusação, têm a palavra.','spin':'A sorte vai decidir…',
                    'perform':'É a tua vez!','judge':'O anfitrião decide.','vote':'Vota em segredo no telemóvel.',
                    'discuss':'Discutam antes de votar.','write':'Escreve uma resposta anónima.'}.get(phase,'Responde no teu telemóvel.'))
        if data.get('proposal'):
            self.note.set_text('Confirma no telemóvel · After Hours → Anfitrião · 45 s para responder')
        elif phase=='idle' and data.get('games'):
            self.setup(page,data)
            self.note.set_text('Escolhe o jogo e confirma a abertura no telemóvel.')
        elif phase not in ('idle','offline'):
            buttons=Gtk.Box(spacing=px(14))
            buttons.set_halign(Gtk.Align.CENTER)
            page.add(buttons)
            def action(title,cmd):
                b=Gtk.Button(label=title)
                b.connect('clicked',lambda _:self.propose(dict(command=cmd,room=data['room'],step=data['step'])))
                buttons.add(b)
            if phase=='judge':
                action('Conseguiram','accept')
            if phase=='podium':
                action('Revanche','replay')
            elif phase=='paused':
                action('Retomar','resume')
            else:
                action('Começar' if phase=='lobby' else 'Avançar','next')
            if phase not in ('lobby','result','podium','paused'):
                action('Pausa','pause')
                action('Saltar','skip')
            action('Terminar','close')
        if not self.mute and phase not in ('idle','offline'):
            self.tv.run_job(lambda:chime(data.get('notes',[392,494,587,784] if phase in ('result','podium') else [494,587])),lambda _:None)
        scroll=Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER,Gtk.PolicyType.AUTOMATIC)
        scroll.add(page)
        self.stack.set_transition_type(Gtk.StackTransitionType.NONE if self.reduced else Gtk.StackTransitionType.CROSSFADE)
        old=self.stack.get_visible_child()
        self.stack.add(scroll)
        scroll.show_all()
        self.stack.set_visible_child(scroll)
        if old:
            GLib.timeout_add(410,lambda:(old.destroy(),False)[1])
        self.frame()


def open_tv(tv):
    if not (tv.active_app or tv.modal or tv.opening or tv.closed or tv.maintenance_requested):
        tv.modal=Television(tv)
