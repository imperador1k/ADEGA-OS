"""Opt-in X11 pilot. All subprocess arguments come from validated operations.
No shell, sudo, arbitrary commands, or held input across requests.
"""
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from .identity import ApiError
from .remote import validate_action

APPS = {
    'spotify': ('flatpak', 'run', 'com.spotify.Client'),
    'kodi': ('kodi',), 'steam': ('steam', '-bigpicture'),
    'youtube': ('firefox', '--new-window', 'https://www.youtube.com/'),
    'lutris': ('lutris',), 'retroarch': ('retroarch',),
    'rtp': ('firefox', '--new-window', 'https://www.rtp.pt/play/direto'),
    'radio': ('firefox', '--new-window', 'https://www.rtp.pt/play/direto/antena1'),
}
MEDIA = {'play_pause':'XF86AudioPlay', 'previous':'XF86AudioPrev', 'next':'XF86AudioNext'}

class LinuxAdapter:
    mode = 'linux-pilot'
    def __init__(self, run=subprocess.run, spawn=subprocess.Popen):
        self.run = run
        self.spawn = spawn

    def _run(self, argv, *, allow_no_match=False):
        try:
            result = self.run(list(argv), shell=False, stdin=subprocess.DEVNULL,
                              stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                              text=True, timeout=1.5, check=False,
                              env={**os.environ, 'LC_ALL':'C.UTF-8'})
        except (OSError, subprocess.TimeoutExpired):
            raise ApiError(503, 'ADAPTER_UNAVAILABLE') from None
        if result.returncode and not (allow_no_match and result.returncode == 1):
            raise ApiError(503, 'ACTION_FAILED')
        return result.stdout

    def preflight(self):
        if sys.platform != 'linux' or os.geteuid() == 0 or not os.environ.get('DISPLAY'):
            raise ApiError(503, 'X11_SESSION_REQUIRED')
        if not all(shutil.which(x) for x in ('xdotool','pactl')):
            raise ApiError(503, 'ADAPTER_DEPENDENCY_MISSING')
        self._run(('xdotool','getmouselocation'))
        self._run(('pactl','get-sink-volume','@DEFAULT_SINK@'))

    def _launch(self, argv):
        try:
            self.spawn(list(argv), shell=False, stdin=subprocess.DEVNULL,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                       start_new_session=True)
        except OSError:
            raise ApiError(503, 'APPLICATION_UNAVAILABLE') from None
        # Process creation is not confirmation of successful application startup.
        return 'launched'

    def dispatch(self, action, args):
        # Defence in depth for local callers too.
        _, action, a = validate_action({'generation':1,'action':action,'args':args})
        if action == 'pointer.move':
            self._run(('xdotool','mousemove_relative','--',str(a['dx']),str(a['dy'])))
        elif action == 'pointer.click':
            self._run(('xdotool','click','--repeat',str(a['count']),'--delay','80', '1' if a['button']=='left' else '3'))
        elif action == 'pointer.scroll':
            self._run(('xdotool','click','--repeat',str(abs(a['steps'])),'--delay','20','4' if a['steps']>0 else '5'))
        elif action == 'keyboard.key':
            self._run(('xdotool','key',a['key']))
        elif action == 'keyboard.text':
            # Pilot uses argv; never type passwords here. No server logging of text.
            self._run(('xdotool','type','--delay','0','--',a['text']))
        elif action == 'media.transport':
            self._run(('xdotool','key',MEDIA[a['operation']]))
        elif action == 'audio.mute':
            self._run(('pactl','set-sink-mute','@DEFAULT_SINK@','toggle'))
        elif action == 'audio.volume':
            out = self._run(('pactl','get-sink-volume','@DEFAULT_SINK@'))
            values = [int(x) for x in re.findall(r'(\d+)%',out)]
            if not values: raise ApiError(503,'AUDIO_STATE_UNAVAILABLE')
            volume = max(0,min(100,max(values)+a['delta']))
            self._run(('pactl','set-sink-volume','@DEFAULT_SINK@',f'{volume}%'))
        elif action == 'app.launch':
            return self._launch(APPS[a['id']])
        elif action == 'app.home':
            out = self._run(('xdotool','search','--onlyvisible','--name','^ADEGA 2[.]0$'),allow_no_match=True)
            windows = out.split()
            if windows:
                if not all(re.fullmatch(r'[0-9]+',w) for w in windows): raise ApiError(503,'ACTION_FAILED')
                self._run(('xdotool','windowactivate',windows[-1]))
            else:
                launcher=Path.home()/'adega2'/'main.py'
                if not launcher.is_file(): raise ApiError(503,'APPLICATION_UNAVAILABLE')
                return self._launch(("/usr/bin/python",str(launcher)))
        return 'dispatched'
