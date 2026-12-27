"""Walks a new driver's way on a virtual phone and keeps a picture of every step."""
import pathlib
import re
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

OUT = pathlib.Path('out')
OUT.mkdir(exist_ok=True)
LIVE = pathlib.Path('../live')
URL = 'https://yahooyahoo99.github.io/download/'
PKG = 'app.sabbaq.driver'
NAME = '^سباق$|^Sabbaq$'
MARKS = re.compile('[ً-ْ‎‏⁦-⁩]')
count = 0


def adb(*a, t=60):
    try:
        return subprocess.run(['adb', *a], capture_output=True, timeout=t).stdout.decode('utf-8', 'replace')
    except subprocess.TimeoutExpired:
        return ''


def sh(c, t=60):
    return adb('shell', c, t=t)


def say(*a):
    line = ' '.join(map(str, a))
    print(line, flush=True)
    with open(OUT / 'log.txt', 'a', encoding='utf-8') as f:
        f.write(line + '\n')


def nodes():
    sh('rm -f /sdcard/u.xml; uiautomator dump /sdcard/u.xml')
    try:
        root = ET.fromstring(adb('exec-out', 'cat', '/sdcard/u.xml'))
    except ET.ParseError:
        return []
    out = []
    for n in root.iter('node'):
        b = list(map(int, re.findall(r'-?\d+', n.get('bounds', '0'))))
        if len(b) != 4:
            continue
        t = MARKS.sub('', n.get('text') or n.get('content-desc') or '').strip()
        out.append(dict(t=t, x=(b[0] + b[2]) // 2, y=(b[1] + b[3]) // 2, cls=n.get('class', ''), pkg=n.get('package', ''),
                        on=n.get('checked') == 'true', ok=n.get('checkable') == 'true'))
    return out


def shot(name):
    global count
    count += 1
    png = subprocess.run(['adb', 'exec-out', 'screencap', '-p'], capture_output=True, timeout=60).stdout
    (OUT / f'{count:02d}-{name}.png').write_bytes(png)
    say('SHOT', count, name, '|', ' / '.join(n['t'] for n in nodes() if n['t'])[:700])
    live(f'{count:02d}-{name}.png')


def live(name):
    """Sends the picture out at once, so a wrong screen is seen while the phone still runs."""
    if not LIVE.exists():
        return
    shutil.copy(OUT / name, LIVE / name)
    shutil.copy(OUT / 'log.txt', LIVE / 'log.txt')
    subprocess.run('git add -A && git commit -qm shot && git push -qf origin HEAD', shell=True, cwd=LIVE, timeout=60)


def must(ok, what):
    """A step that did not reach its screen ends the walk there."""
    say('OK' if ok else 'STOP', what)
    if not ok:
        shot('stop')
        sys.exit(1)


def find(pattern, wait=15):
    end = time.time() + wait
    while time.time() < end:
        for n in nodes():
            if n['t'] and re.search(pattern, n['t']):
                return n
        time.sleep(1)
    return None


def press(n, hold=False):
    x, y = n['x'], n['y']
    sh(f'input swipe {x} {y} {x} {y} 1100' if hold else f'input tap {x} {y}')


def tap(pattern, wait=15, hold=False):
    n = find(pattern, wait)
    say('TAP', pattern, '->', n and n['t'])
    if not n:
        return False
    press(n, hold)
    time.sleep(3)
    return True


def switch(wait=8):
    end = time.time() + wait
    while time.time() < end:
        s = [n for n in nodes() if n['ok'] or 'Switch' in n['cls']]
        if s:
            say('SWITCH was', s[0]['on'])
            press(s[0])
            time.sleep(3)
            return True
        time.sleep(1)
    say('SWITCH none')
    return False


def accessibility(name):
    sh('am force-stop com.android.settings; am start -a android.settings.ACCESSIBILITY_SETTINGS')
    time.sleep(4)
    for _ in range(4):
        if find(NAME, 3):
            break
        sh('input swipe 540 1700 540 700 400')
        time.sleep(1)
    here = tap(NAME, 5)
    shot(name)
    return here


# Preparation: nothing of this belongs to the film.
adb('root')
time.sleep(4)
adb('wait-for-device')
sh('setprop persist.sys.locale ar-SA; settings put system system_locales ar-SA; setprop ctl.restart zygote')
time.sleep(50)
for _ in range(40):
    if sh('getprop sys.boot_completed').strip() == '1' and 'launcher' in sh('dumpsys window | grep mCurrentFocus').lower():
        break
    time.sleep(3)
sh('echo "chrome --disable-fre --no-first-run --no-default-browser-check" > /data/local/tmp/chrome-command-line')
sh('am set-debug-app --persistent com.android.chrome')
sh('settings put system screen_off_timeout 1800000; svc power stayon true')
say('ANDROID', sh('getprop ro.build.version.release').strip(), sh('getprop persist.sys.locale').strip(),
    sh('getprop ro.product.cpu.abilist').strip())
say('CHROME', sh('dumpsys package com.android.chrome | grep versionName | head -1').strip())
sh('input keyevent 3')
time.sleep(3)
shot('home')

# 1. Download and install from Chrome.
sh(f'am start -a android.intent.action.VIEW -d {URL} com.android.chrome')
time.sleep(12)
tap('شكرا$|No thanks', 6)
shot('page')
must(tap('تحميل سباق', 20), 'download button')
shot('after-download-tap')
# Each question with the app that asks it: the download page itself speaks of «install» and «settings».
CHROME, SYSTEM = 'chrome', 'packageinstaller|settings|gms|vending'
STEPS = [('no-thanks', CHROME, 'شكرا$|No thanks'), ('anyway', CHROME, '^(التنزيل|تنزيل) على أي حال$|^(Download|Install) anyway$'),
         ('open', CHROME, '^فتح$|^فتح الملف$|^Open$'), ('protect', SYSTEM, '^قبول$|^Accept$'),
         ('details', SYSTEM, 'مزيد من التفاصيل|More details'), ('install-anyway', SYSTEM, '^(التثبيت|تثبيت) على أي حال$|^Install anyway$'),
         ('settings', SYSTEM, '^الإعدادات$|^Settings$'), ('install', SYSTEM, '^تثبيت$|^التثبيت$|^Install$')]
end = time.time() + 300
idle = 0
while time.time() < end and PKG not in sh('pm list packages ' + PKG):
    here = nodes()
    if any('settings' in n['pkg'] and re.search('السماح من هذا المصدر|Allow from this source', n['t']) for n in here):
        shot('allow-source')
        switch()
        sh('input keyevent 4')
        time.sleep(3)
        shot('back-from-source')
        continue
    for name, app, p in STEPS:
        hit = next((n for n in here if n['t'] and re.search(app, n['pkg']) and re.search(p, n['t'])), None)
        if hit:
            shot('before-' + name)
            press(hit)
            time.sleep(5)
            idle = 0
            break
    else:
        time.sleep(3)
        idle += 1
        if idle % 6 == 0:
            sh('cmd statusbar expand-notifications')
            time.sleep(3)
            shot('notifications')
            tap('sabbaq-2', 4)
time.sleep(5)
shot('installed')
say('INSTALLED', PKG in sh('pm list packages ' + PKG),
    sh(f'dumpsys package {PKG} | grep -E "versionName|installerPackageName|packageSource|primaryCpuAbi"'))
must(PKG in sh('pm list packages ' + PKG), 'installed')
if not tap('^فتح$|^Open$', 5):
    sh(f'monkey -p {PKG} -c android.intent.category.LAUNCHER 1')
time.sleep(20)
shot('sabbaq-open')
say('RUNNING', sh('pidof ' + PKG).strip() or 'NO')
must(sh('pidof ' + PKG).strip(), 'sabbaq running')
say('CRASH', adb('logcat', '-d', '-b', 'crash')[-2500:])

# 2. The refusal.
must(accessibility('a11y-first'), 'sabbaq in accessibility')
shot('refused')
tap('^حسنا$|^موافق$|^إغلاق$|^OK$|^Close$', 4)

# 3. The short way: hold the icon, App info, three dots, allow.
sh('input keyevent 3')
time.sleep(3)
sh('input swipe 540 1900 540 500 300')
time.sleep(3)
shot('drawer')
tap(NAME, 8, hold=True)
shot('icon-held')
if not tap('معلومات التطبيق|App info', 6):
    sh(f'am start -a android.settings.APPLICATION_DETAILS_SETTINGS -d package:{PKG}')
    time.sleep(4)
shot('app-info')
tap('خيارات إضافية|المزيد|More options', 8)
shot('three-dots')
must(tap('السماح بالإعدادات|restricted settings', 6), 'allow restricted settings')
shot('allowed')

# 4. The permission itself.
if accessibility('a11y-second'):
    switch()
shot('consent')
tap('^السماح$|^سماح$|^Allow$', 6)
shot('on')
service = sh('settings get secure enabled_accessibility_services').strip()
say('SERVICE', service)
must(PKG in service, 'accessibility on')
