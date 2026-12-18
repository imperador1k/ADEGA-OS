#!/usr/bin/env python3
"""Single active XRandR output trial; revert on timeout or lost parent pipe."""
import os
import re
import select
import subprocess
import sys

XRANDR = '/usr/bin/xrandr'
OUTPUT = re.compile(r'^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}$')
MODE = re.compile(r'^[0-9]{2,5}x[0-9]{2,5}$')
RATE = re.compile(r'^([0-9]{1,4}(?:\.[0-9]{1,3})?)([*+]*)$')

def parse(text):
    result = {}
    output = None
    for line in text.splitlines():
        if line and not line[0].isspace():
            match = re.match(r'^(\S+) connected\b(.*)',line)
            output = match[1] if match and OUTPUT.fullmatch(match[1]) else None
            if output:
                result[output] = {'active': bool(re.search(r'\b\d+x\d+[+-]\d+[+-]\d+',match[2])),
                                  'primary': bool(re.search(r'\bprimary\b',match[2])),
                                  'current': None, 'modes': []}
        elif output:
            parts = line.split()
            if not parts or not MODE.fullmatch(parts[0]):
                continue
            for raw in parts[1:]:
                rate = RATE.fullmatch(raw)
                if rate and 1 <= float(rate[1]) <= 1000:
                    item = (parts[0],rate[1])
                    result[output]['modes'].append(item)
                    if '*' in rate[2]:
                        result[output]['current'] = item
    return result

def run(*args):
    return subprocess.run([XRANDR,*args], check=True, timeout=5, text=True,
                          stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                          env={**os.environ,'LC_ALL':'C'}).stdout

def query():
    return parse(run('--query'))

def select_mode(screens, output, mode, rate):
    active = [name for name, info in screens.items() if info['active']]
    if active != [output] or not screens[output]['current']:
        raise ValueError('É necessário apenas um ecrã ativo.')
    if (mode,rate) not in screens[output]['modes']:
        raise ValueError('Modo não anunciado pelo ecrã.')
    return screens[output]['current']

def set_mode(output, mode, rate):
    run('--output',output,'--mode',mode,'--rate',rate)

def trial(output, mode, rate):
    if os.geteuid() == 0:
        raise PermissionError('Executar na sessão gráfica, sem sudo.')
    screens=query()
    active=[name for name,info in screens.items() if info['active']]
    if len(active)!=1 or output not in screens or not screens[active[0]]['current']:
        raise ValueError('É necessário um ecrã ativo.')
    previous=active[0]
    if (mode,rate) not in screens[output]['modes']:
        raise ValueError('Modo inválido.')
    before=screens[previous]['current']
    keep = False
    try:
        if previous==output:
            set_mode(output,mode,rate)
        else:
            run('--output',output,'--mode',mode,'--rate',rate,'--primary','--output',previous,'--off')
        actual = query().get(output,{}).get('current')
        if actual != (mode,rate):
            raise ValueError('O ecrã não confirmou o modo solicitado.')
        print('READY',flush=True)
        if select.select([sys.stdin],[],[],15)[0]:
            keep = sys.stdin.readline(32).strip() == 'KEEP'
    finally:
        if not keep:
            if previous==output:
                set_mode(output,*before)
            elif previous in query():
                run('--output',previous,'--mode',before[0],'--rate',before[1],'--primary','--output',output,'--off')
    return 0 if keep else 2

def start_trial(output, mode, rate):
    child = subprocess.Popen([sys.executable,'-I','-B',__file__,output,mode,rate],
                             stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                             stderr=subprocess.DEVNULL)
    try:
        if not select.select([child.stdout],[],[],12)[0] or child.stdout.readline(32) != b'READY\n':
            raise RuntimeError('Não foi possível aplicar o modo.')
        return child
    except Exception:
        child.stdin.close()
        # The independent process receives EOF and restores the previous mode.
        try:
            child.wait(timeout=20)
        except subprocess.TimeoutExpired:
            pass
        raise

def finish_trial(child, keep):
    try:
        if keep and child.poll() is None:
            child.stdin.write(b'KEEP\n')
            child.stdin.flush()
    except BrokenPipeError:
        pass
    finally:
        child.stdin.close()
        child.stdout.close()
    return child.wait(timeout=20)

if __name__ == '__main__':
    try:
        if len(sys.argv) != 4:
            raise ValueError('Argumentos inválidos.')
        sys.exit(trial(*sys.argv[1:]))
    except (OSError, ValueError, subprocess.SubprocessError):
        sys.exit(3)
