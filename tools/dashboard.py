#!/usr/bin/python3
"""Read-only, fixed-size console dashboard. No camera, mic, input or network listener."""
import argparse
import datetime as dt
import ipaddress
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

WIDTH, HEIGHT, INTERVAL = 33, 33, 30
SAFE_PATH = '/usr/sbin:/usr/bin:/sbin:/bin'
UPDATE_REPORT = Path('/var/lib/mi-a2-update-check/latest.json')


def text(value, maximum=WIDTH):
    """Only printable ASCII can reach the screen; input never supplies controls."""
    if not isinstance(value, (str, int, float)) or isinstance(value, bool):
        return 'unknown'
    return ''.join(c for c in str(value) if 32 <= ord(c) <= 126)[:maximum]


def number(value, minimum=0, maximum=float('inf')):
    if isinstance(value, bool) or not isinstance(value, (str, int, float)):
        return None
    try:
        result = float(value)
        return result if math.isfinite(result) and minimum <= result <= maximum else None
    except (ValueError, OverflowError):
        return None


def mapping(value):
    return value if isinstance(value, dict) else {}


def read(path, limit=4096):
    try:
        with Path(path).open('rb') as stream:
            data = stream.read(limit + 1)
        return data.decode('ascii', errors='replace').strip() if len(data) <= limit else None
    except (OSError, ValueError):
        return None


def command(arguments):
    executable = shutil.which(arguments[0], path=SAFE_PATH)
    if not executable:
        return None
    try:
        result = subprocess.run([executable, *arguments[1:]], stdin=subprocess.DEVNULL,
                                stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                text=True, timeout=2,
                                env={'PATH': SAFE_PATH, 'LC_ALL': 'C'})
        return result.stdout[:16384] if result.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired, UnicodeError):
        return None


def battery():
    # Discover supply names, but read only these explicit kernel attributes.
    try:
        supplies = sorted(Path('/sys/class/power_supply').iterdir())[:16]
    except OSError:
        return {}
    matches = [p for p in supplies if read(p / 'type') == 'Battery']
    if len(matches) != 1:
        return {}  # Do not guess which battery or sensor is intended.
    return {name: read(matches[0] / name) for name in ('capacity', 'status', 'temp')}


def valid_ip(value):
    try:
        return str(ipaddress.IPv4Address(value)) if isinstance(value, str) else 'unknown'
    except ipaddress.AddressValueError:
        return 'unknown'


def interface(name):
    assert name in ('wlan0', 'usb0')
    root = Path('/sys/class/net') / name
    value = {key: read(root / key) for key in ('operstate', 'carrier')}
    output = command(['ip', '-f', 'inet', 'addr', 'show', 'dev', name])
    addresses = re.findall(r'\binet\s+([0-9.]+)/[0-9]+\b', output or '')
    value['ip'] = valid_ip(addresses[0]) if len(addresses) == 1 else 'unknown'
    return value


def gateway():
    output = command(['systemctl', 'show', 'hermes-gateway.service',
                      '--property=ActiveState,SubState,NRestarts'])
    result = {}
    for line in (output or '').splitlines():
        key, separator, value = line.partition('=')
        if separator and key in ('ActiveState', 'SubState', 'NRestarts'):
            result[key] = value
    return result


def update_report():
    raw = read(UPDATE_REPORT, 262144)
    try:
        report = mapping(json.loads(raw)) if raw else {}
    except (ValueError, RecursionError):
        return {}
    # Never propagate APK output, URLs, errors, prompts or unknown report fields.
    return {key: report.get(key) for key in ('check_completed', 'checked_at')}


def disk_usage(stat):
    return {'available_bytes': stat.f_bavail * stat.f_frsize,
            'total_bytes': stat.f_blocks * stat.f_frsize}


def collect():
    try:
        disk = disk_usage(os.statvfs('/'))
    except OSError:
        disk = {}
    return {'timestamp': dt.datetime.now(dt.timezone.utc).isoformat(),
            'uptime': read('/proc/uptime'), 'meminfo': read('/proc/meminfo', 65536),
            'loadavg': read('/proc/loadavg'), 'disk': disk, 'battery': battery(),
            'wlan0': interface('wlan0'), 'usb0': interface('usb0'),
            'gateway': gateway(), 'update': update_report()}


def clock(value):
    try:
        parsed = dt.datetime.fromisoformat(value) if isinstance(value, str) else None
        if parsed is None or parsed.tzinfo is None:
            return None, 'unknown'
        try:
            return parsed.astimezone(ZoneInfo('UTC')), 'UTC'
        except ZoneInfoNotFoundError:
            return parsed.astimezone(dt.timezone.utc), 'UTC'
    except (ValueError, OverflowError):
        return None, 'unknown'


def human_bytes(value):
    value = number(value)
    return f'{value / 1073741824:.1f}' if value is not None else '?'


def uptime(value):
    first = value.split()[0] if isinstance(value, str) and value.split() else value
    seconds = number(first, maximum=3155760000)
    if seconds is None:
        return 'unknown'
    minutes = int(seconds) // 60
    return f'{minutes // 1440}d {(minutes // 60) % 24:02}h {minutes % 60:02}m'


def ram(value):
    entries = {}
    for line in (value.splitlines() if isinstance(value, str) else []):
        match = re.fullmatch(r'(MemTotal|MemAvailable):\s+([0-9]+)\s+kB', line.strip())
        if match:
            amount = number(match[2], maximum=1099511627776)
            if amount is not None:
                entries[match[1]] = int(amount) * 1024
    if not entries.get('MemTotal') or 'MemAvailable' not in entries:
        return 'unknown'
    if entries['MemAvailable'] > entries['MemTotal']:
        return 'unknown'
    return f"{human_bytes(entries['MemAvailable'])}/{human_bytes(entries['MemTotal'])} GiB"


def link(value):
    value = mapping(value)
    if value.get('carrier') == '1' and value.get('operstate') == 'up':
        return 'up'
    if value.get('carrier') == '0' or value.get('operstate') == 'down':
        return 'down'
    return 'unknown'


def render(data):
    data = mapping(data)
    now, zone = clock(data.get('timestamp'))
    date = now.strftime('%Y-%m-%d %H:%M:%S') if now else 'unknown'
    updated = now.strftime('%H:%M:%S') if now else 'unknown'
    b = mapping(data.get('battery'))
    capacity = number(b.get('capacity'), maximum=100)
    percent = f'{capacity:.0f}%' if capacity is not None else 'unknown'
    status = {'Charging': 'charging', 'Discharging': 'discharging', 'Full': 'full',
              'Not charging': 'not charging', 'Unknown': 'unknown'}.get(b.get('status'), 'unknown') if isinstance(b.get('status'), str) else 'unknown'
    temp = number(b.get('temp'), minimum=-1000, maximum=2000)
    temperature = f'{temp / 10:.1f} C' if temp is not None else 'unknown'
    load = data.get('loadavg')
    loads = load.split()[:3] if isinstance(load, str) else []
    load_text = ' '.join(f'{number(v):.2f}' for v in loads) if len(loads) == 3 and all(number(v, maximum=1000000) is not None for v in loads) else 'unknown'
    d = mapping(data.get('disk'))
    available, total = number(d.get('available_bytes')), number(d.get('total_bytes'))
    disk = f'{human_bytes(available)}/{human_bytes(total)} GiB' if available is not None and total is not None and 0 < total and available <= total else 'unknown'
    g = mapping(data.get('gateway'))
    active = g.get('ActiveState') if g.get('ActiveState') in ('active', 'inactive', 'failed', 'activating', 'deactivating', 'reloading') else 'unknown'
    sub = g.get('SubState') if g.get('SubState') in ('running', 'dead', 'failed', 'start', 'start-pre', 'start-post', 'stop', 'stop-sigterm', 'auto-restart', 'exited') else 'unknown'
    restarts = number(g.get('NRestarts'), maximum=4294967295)
    restart_text = str(int(restarts)) if restarts is not None and restarts.is_integer() else 'unknown'
    u = mapping(data.get('update'))
    result = 'completed' if u.get('check_completed') is True else 'failed' if u.get('check_completed') is False else 'unknown'
    checked, check_zone = clock(u.get('checked_at'))
    checked_text = checked.strftime('%Y-%m-%d %H:%M') + ' ' + check_zone if checked else 'unknown'
    lines = ['HERMES MI A2', date, 'Clock: ' + zone, '-' * WIDTH,
             'Uptime: ' + uptime(data.get('uptime')), 'Load: ' + load_text,
             'RAM avail: ' + ram(data.get('meminfo')), 'Disk avail: ' + disk, '',
             f'Battery: {percent} {status}', 'Battery temp: ' + temperature, '',
             'WiFi carrier: ' + link(data.get('wlan0')),
             'WiFi IP: ' + valid_ip(mapping(data.get('wlan0')).get('ip')),
             'USB carrier: ' + link(data.get('usb0')),
             'USB IP: ' + valid_ip(mapping(data.get('usb0')).get('ip')),
             'Link != Internet / model check', '-' * WIDTH, 'Hermes service',
             f'State: {active} / {sub}', 'Service restarts: ' + restart_text,
             'Model/Telegram: not checked', '', 'Linux update check',
             'Result: ' + result, 'At: ' + checked_text, '', 'Read-only view',
             f'Refresh: {INTERVAL}s', 'Updated: ' + updated + ' ' + zone,
             'No buttons or touch needed', 'Check tty1 for login',
             'Missing data = unknown']
    return '\n'.join(text(line).ljust(WIDTH) for line in lines[:HEIGHT]) + '\n'


def real_tty2():
    try:
        return sys.platform.startswith('linux') and sys.stdout.isatty() and os.ttyname(sys.stdout.fileno()) == '/dev/tty2'
    except OSError:
        return False


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--once', action='store_true', help='Print one plain-text frame and exit')
    parser.add_argument('--fixture', type=Path, help='Read synthetic offline JSON instead of live telemetry')
    parser.add_argument('--redraw', action='store_true', help='Refresh the real Linux tty2 console every 30 seconds')
    args = parser.parse_args()
    if args.redraw and (args.fixture or args.once or not real_tty2()):
        print('Redraw requires the real Linux /dev/tty2 and live mode.', file=sys.stderr)
        return 2
    fixture = None
    if args.fixture:
        try:
            raw = read(args.fixture, 65536)
            fixture = json.loads(raw) if raw else None
            if not isinstance(fixture, dict):
                raise ValueError
        except (OSError, ValueError, RecursionError):
            print('Invalid dashboard fixture.', file=sys.stderr)
            return 2
    try:
        deadline = time.monotonic()
        while True:
            frame = render(fixture if fixture is not None else collect())
            # No trailing newline on the last real console row: avoid scrolling.
            sys.stdout.write(('\x1b[H\x1b[2J' + frame.rstrip('\n')) if args.redraw else frame)
            sys.stdout.flush()
            if not args.redraw:
                return 0
            deadline += INTERVAL
            current = time.monotonic()
            if deadline <= current:
                deadline = current + INTERVAL
            time.sleep(deadline - current)
    except KeyboardInterrupt:
        return 0
    except Exception:
        # Never leak exception values, paths, process output or tracebacks.
        print('Dashboard unavailable.', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
