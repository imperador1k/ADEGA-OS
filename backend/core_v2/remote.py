"""Remote protocol preview: no OS effects, no input persistence."""
from .identity import ApiError

APPLICATIONS = frozenset({'spotify','youtube','kodi','steam','lutris','retroarch','rtp','radio'})
KEYS = frozenset({'Up','Down','Left','Right','Return','Escape','BackSpace','Tab','space'})


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def choice(value, options):
    return isinstance(value, str) and value in options


def validate_action(data):
    if not isinstance(data, dict) or set(data) != {'generation','action','args'}:
        raise ApiError(400,'INVALID_ACTION')
    g, action, a = data['generation'], data['action'], data['args']
    if not integer(g,1,2**63-1): raise ApiError(400,'INVALID_GENERATION')
    if not isinstance(action,str) or not isinstance(a,dict): raise ApiError(400,'INVALID_ACTION')
    if action == 'pointer.move':
        valid = set(a)=={'dx','dy'} and all(integer(a[k],-200,200) for k in ('dx','dy'))
    elif action == 'pointer.click':
        valid = set(a)=={'button','count'} and choice(a['button'],{'left','right'}) and integer(a['count'],1,2)
    elif action == 'pointer.scroll':
        valid = set(a)=={'steps'} and integer(a['steps'],-10,10) and a['steps']!=0
    elif action == 'keyboard.key':
        valid = set(a)=={'key'} and choice(a['key'],KEYS)
    elif action == 'keyboard.text':
        valid = set(a)=={'text'} and isinstance(a['text'],str) and 1<=len(a['text'])<=256 and a['text'].isprintable()
    elif action == 'app.launch':
        valid = set(a)=={'id'} and choice(a['id'],APPLICATIONS)
    elif action == 'audio.volume':
        valid = set(a)=={'delta'} and integer(a['delta'],-10,10) and a['delta']!=0
    elif action in ('audio.mute','app.home'):
        valid = not a
    elif action == 'media.transport':
        valid = set(a)=={'operation'} and choice(a['operation'],{'play_pause','previous','next'})
    else:
        raise ApiError(400,'UNKNOWN_ACTION')
    if not valid: raise ApiError(400,'INVALID_ACTION_ARGS')
    return g, action, a.copy()


class PreviewAdapter:
    def dispatch(self, action, args):
        """Intentionally inert. Never echoes or saves arguments."""
        return None


class RemoteEngine:
    def __init__(self, control, adapter=None):
        self.control = control
        self.adapter = PreviewAdapter() if adapter is None else adapter

    def execute(self, token, data):
        g, action, args = validate_action(data)
        # Serialize validation and bounded pilot dispatch with all lease mutations.
        # This is intentionally a small loopback pilot, not a high-rate input transport.
        with self.control.identity.transaction() as db:
            user, _, _ = self.control._require(db,token,g)
            if user['role'] not in ('OWNER','ADMIN'): raise ApiError(403,'FORBIDDEN')
            result = self.adapter.dispatch(action,args)
        if getattr(self.adapter, "mode", None) == "linux-pilot":
            return {"status":"accepted","mode":"linux-pilot","action":action,"generation":g,"executed":result == "dispatched", "dispatch":result}
        return {'status':'accepted','mode':'simulation','action':action,'generation':g,'executed':False}
