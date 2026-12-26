#!/usr/bin/env python3
"""Dedicated single-client tmux for the Mi A2's default interactive chat."""
import fcntl
import shutil
import shlex
import os
from pathlib import Path
import stat
import subprocess as sp
import sys

APP = sys.argv[1] + '-warm' if len(sys.argv) > 1 else ''
HOME = Path.home()
UID = os.getuid()
RUNTIME = Path('/run/user') / str(UID)
ROOT = RUNTIME / ('mobile-cli-' + APP)
SOCKET = ROOT / 'socket'
CONFIG = ROOT / 'tmux.conf'
TMUX = ['/usr/bin/tmux', '-S', str(SOCKET), '-f', str(CONFIG)]
TARGETS = {'hermes-warm': 'hermes', 'pi-warm': 'pi'}
OPTIONS = """set -s exit-empty on
set -s exit-unattached off
set -s set-clipboard off
set -g status off
set -g default-terminal tmux-256color
set -g update-environment ''
set -g destroy-unattached off
set -g history-limit 2000
set -g mouse off
set -g remain-on-exit off
set -s escape-time 20
unbind-key -a -T prefix
bind-key -n C-g detach-client
bind-key g send-keys C-g
bind-key C-b send-prefix
"""

def require(ok, message):
    if not ok:
        raise SystemExit(message)

def private(path):
    info = path.lstat()
    require(stat.S_ISDIR(info.st_mode) and info.st_uid == UID and not info.st_mode & 0o077,
            'Unsafe runtime directory.')

def main():
    require(UID != 0 and APP in TARGETS, 'Usage as a regular user: warm_chat.py {hermes,pi} [status]')
    require(sys.argv[2:] in ([], ['status']), 'Usage: warm_chat.py {hermes,pi} [status]')
    status = bool(sys.argv[2:])
    if not status:
        require(sys.stdin.isatty() and sys.stdout.isatty(), 'Run from an interactive SSH terminal.')
        require(not os.getenv('TMUX') and not os.getenv('ZELLIJ'), 'Use a terminal outside a multiplexer.')
        require(Path.cwd() == HOME, 'Run from your home directory. For projects use the regular CLI.')
        require(not os.getenv('HERMES_PROFILE') and os.getenv('HERMES_HOME', str(HOME/'.hermes')) == str(HOME/'.hermes')
                and os.getenv('PI_CODING_AGENT_DIR', str(HOME/'.pi/agent')) == str(HOME/'.pi/agent'),
                'Default profile only. Use the regular CLI for custom profiles.')
    os.umask(0o077)
    require(HOME.is_absolute() and HOME.is_dir(), 'Missing home directory.')
    private(RUNTIME)
    if status and not ROOT.exists():
        print("stopped")
        return
    ROOT.mkdir(mode=0o700, exist_ok=True)
    private(ROOT)
    if not status:
        lock = os.open(ROOT/'lock', os.O_RDWR|os.O_NOFOLLOW|os.O_CREAT, 0o600)
        try:
            fcntl.flock(lock, fcntl.LOCK_EX|fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit('Already attached. Press Ctrl+G in the other terminal first.')
    env = {key:os.environ[key] for key in ('TERM','COLORTERM','LANG','LC_CTYPE','LC_ALL','TZ',
            'USER','HOME','LOGNAME','SHELL','DBUS_SESSION_BUS_ADDRESS') if key in os.environ}
    env.update(XDG_RUNTIME_DIR=str(RUNTIME), PATH=str(HOME/'.local/bin')+':'+str(HOME/'.npm-global/bin')+
               ':/usr/local/bin:/usr/bin:/bin:/usr/sbin:/sbin')
    env.setdefault('TERM','xterm-256color')
    def inspect():
        if not os.path.lexists(SOCKET):
            return 'stopped'
        st = SOCKET.lstat()
        require(stat.S_ISSOCK(st.st_mode) and st.st_uid == UID, 'Unexpected socket.')
        r = sp.run(TMUX+['-N','list-sessions','-F','#{session_name}:#{session_attached}:#{session_windows}'],
                   env=env,cwd=HOME,capture_output=True,text=True,timeout=4)
        if r.returncode and ('no server running' in r.stderr or 'Connection refused' in r.stderr or 'No such file' in r.stderr):
            return 'stopped'
        require(r.returncode==0 and r.stdout.strip() in (APP+':0:1', APP+':1:1'), 'Unexpected session state.')
        return 'detached' if r.stdout.strip()==APP+':0:1' else 'attached'
    state = inspect()
    if status:
        print(state)
        return
    require(state!='attached', 'Already attached. Press Ctrl+G in the other terminal first.')
    if state=='stopped':
        exe = shutil.which(TARGETS[APP], path=env['PATH'])
        require(exe and Path(exe).is_absolute(), 'Install the CLI in the documented search path.')
        tmp = ROOT / ("config." + str(os.getpid()))
        with tmp.open('x') as out:
            out.write(OPTIONS)
        tmp.replace(CONFIG)
        cols,rows = os.get_terminal_size(0)
        cmd=['/usr/bin/systemd-run','--user','--scope','--quiet','--collect','--']+TMUX+[
            'new-session','-d','-x',str(cols or 100),'-y',str(rows or 30),'-s',APP,'-c',str(HOME),
            'exec '+shlex.quote(exe)]
        require(sp.call(cmd,env=env,cwd=HOME)==0 and inspect()=='detached','Startup failed.')
    try:
        sys.exit(sp.call(TMUX+['attach-session','-E','-t','='+APP],env=env,cwd=HOME))
    except KeyboardInterrupt:
        raise SystemExit(130)

if __name__=='__main__':
    main()
