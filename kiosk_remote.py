"""Execute desktop effects only in the kiosk launcher process, not in the core."""
from concurrent.futures import Future
import os
import pwd
import threading
from backend.core_v2.identity import ApiError
from backend.core_v2.linux_adapter import LinuxAdapter
from backend.core_v2.kiosk_bridge import KioskAgent


def make_dispatch(window, apps, idle_add, local):
    def dispatch(action,args):
        if window.maintenance_requested:
            raise ApiError(503,'ADAPTER_UNAVAILABLE')
        if action not in ('app.launch','app.home'):
            return local.dispatch(action,args)
        finished = threading.Event()
        cancelled = threading.Event()
        result = []
        pending = []

        def started(request):
            if not request.cancelled() and request.result():
                result.append('launched')
            finished.set()

        def apply():
            try:
                if cancelled.is_set() or window.maintenance_requested:
                    return False
                if action == 'app.launch':
                    if window.active_app is not None:
                        raise ApiError(409,'APP_ALREADY_OPEN')
                    name, *_, argv = apps[args['id']]
                    request = window.launch(None,name,argv)
                    if isinstance(request, Future):
                        pending.append(request)
                        request.add_done_callback(started)
                        if cancelled.is_set():
                            request.cancel()
                        return False
                    if window.active_app is None:
                        raise ApiError(503,'APPLICATION_UNAVAILABLE')
                    result.append('launched')
                else:
                    if window.active_app is not None or getattr(window, 'opening', None):
                        window.return_to_adega()
                    else:
                        if hasattr(window, 'wake'):
                            window.wake()
                        window.fullscreen()
                        window.present()
                    result.append('dispatched')
            except (ApiError, OSError, KeyError, RuntimeError):
                pass
            finally:
                if not pending:
                    finished.set()
            return False
        idle_add(apply)
        if not finished.wait(2.5):
            cancelled.set()
            if pending:
                pending[0].cancel()
        if not result:
            raise ApiError(503,'ACTION_FAILED')
        return result[0]
    return dispatch


def start(window, apps, idle_add):
    if os.getuid() != pwd.getpwnam('adega-kiosk').pw_uid or not os.environ.get('DISPLAY'):
        raise RuntimeError('Kiosk graphical session required')
    local = LinuxAdapter()
    local.preflight()
    return KioskAgent(make_dispatch(window,apps,idle_add,local)).start()
