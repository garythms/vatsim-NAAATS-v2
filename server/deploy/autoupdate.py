#!/usr/bin/env python3
"""Keeps the vNAAATS server up to date by itself.

Every few minutes (vnaaats-autoupdate.timer) this asks GitHub whether the "server-latest" release has a new package. If it has, it
downloads it and runs the same deploy steps as the manual command (deploy/setup.sh), then checks /health. If the server does not come
back, the previous copy of /opt/vnaaats is put back. Nothing connects to the server from outside: it only makes web requests out.

Switch it off:  add VNAAATS_AUTOUPDATE=off to /etc/vnaaats.env   (or: systemctl disable --now vnaaats-autoupdate.timer)
Look at what it did:  journalctl -u vnaaats-autoupdate -n 50     or    cat /var/lib/vnaaats/autoupdate.log
"""
import fcntl
import json
import os
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request

REPO = os.environ.get("VNAAATS_UPDATE_REPO", "garythms/vatsim-NAAATS-v2")
TAG = os.environ.get("VNAAATS_UPDATE_TAG", "server-latest")
ASSET = "vnaaats-server.tar.gz"
APP = "/opt/vnaaats"
STATE_DIR = "/var/lib/vnaaats"
STATE = os.path.join(STATE_DIR, "autoupdate.json")
LOG = os.path.join(STATE_DIR, "autoupdate.log")
ROLLBACK = os.path.join(STATE_DIR, "rollback")
HEALTH = os.environ.get("VNAAATS_HEALTH_URL", "http://127.0.0.1:8080/health")
HEALTH_WAIT_SECONDS = 45


def say(msg):
    line = "%s  %s" % (time.strftime("%Y-%m-%d %H:%M:%S"), msg)
    print(line, flush=True)
    try:
        with open(LOG, "a") as f:
            f.write(line + "\n")
        if os.path.getsize(LOG) > 200_000:                       # keep the log short
            with open(LOG) as f:
                tail = f.readlines()[-400:]
            with open(LOG, "w") as f:
                f.writelines(tail)
    except OSError:
        pass


def env_value(key, path="/etc/vnaaats.env"):
    try:
        for line in open(path):
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


def fetch_release(url=None):
    """(signature, download url) of the package on the release, or (None, None) when it cannot be found."""
    url = url or "https://api.github.com/repos/%s/releases/tags/%s" % (REPO, TAG)
    req = urllib.request.Request(url, headers={"Accept": "application/vnd.github+json", "User-Agent": "vnaaats-autoupdate"})
    with urllib.request.urlopen(req, timeout=30) as r:
        data = json.loads(r.read().decode("utf-8"))
    for a in data.get("assets") or []:
        if a.get("name") == ASSET:
            return "%s:%s:%s" % (a.get("id"), a.get("updated_at"), a.get("size")), a.get("browser_download_url")
    return None, None


def load_state():
    try:
        return json.load(open(STATE))
    except (OSError, ValueError):
        return {}


def save_state(st):
    os.makedirs(STATE_DIR, exist_ok=True)
    tmp = STATE + ".tmp"
    with open(tmp, "w") as f:
        json.dump(st, f)
    os.replace(tmp, STATE)


def wanted(sig, state):
    """True when this package should be deployed: it is not the one already running, and not one that already failed."""
    if not sig:
        return False
    return sig != state.get("deployed") and sig != state.get("failed")


def healthy(wait=HEALTH_WAIT_SECONDS, url=HEALTH, sleep=time.sleep, opener=None):
    opener = opener or (lambda u: urllib.request.urlopen(u, timeout=5).read())
    end = time.time() + wait
    while True:
        try:
            opener(url)                                              # any answer with HTTP 200 counts
            return True
        except Exception:
            pass
        if time.time() >= end:
            return False
        sleep(3)


def snapshot():
    """Copy what is running now (code and web files, not the big videos), so it can be put back."""
    os.makedirs(ROLLBACK, exist_ok=True)
    dest = os.path.join(ROLLBACK, "opt-vnaaats.tar.gz")
    skip = (".mp4", ".mov", ".webm")
    with tarfile.open(dest, "w:gz") as t:
        t.add(APP, arcname="vnaaats", filter=lambda ti: None if ti.name.lower().endswith(skip) else ti)
    return dest


def restore(snap):
    """Put the saved files back over the new ones (files only the new version added are left; they do no harm), then restart."""
    with tarfile.open(snap) as t:
        t.extractall(os.path.dirname(APP) or "/")
    subprocess.run(["chown", "-R", "vnaaats:vnaaats", APP], check=False)
    subprocess.run(["systemctl", "restart", "vnaaats"], check=False)


MIN_FREE_BYTES = 1_200_000_000       # the package, its unpacked copy and the rollback copy need about this much


def deploy(sig, url):
    work_root = os.path.join(STATE_DIR, "work")                    # on the big disk, not /tmp (which can be small or in memory)
    os.makedirs(work_root, exist_ok=True)
    free = shutil.disk_usage(work_root).free
    if free < MIN_FREE_BYTES:
        raise RuntimeError("not enough free disk space for an update (%d MB free, %d MB needed): clear space with df -h and journalctl --vacuum-size=100M" % (free // 1_000_000, MIN_FREE_BYTES // 1_000_000))
    work = tempfile.mkdtemp(prefix="vnaaats-update-", dir=work_root)
    try:
        pkg = os.path.join(work, ASSET)
        req = urllib.request.Request(url, headers={"User-Agent": "vnaaats-autoupdate"})
        with urllib.request.urlopen(req, timeout=120) as r, open(pkg, "wb") as f:
            shutil.copyfileobj(r, f)
        with tarfile.open(pkg) as t:
            names = t.getnames()
            if not any(n.endswith("deploy/setup.sh") for n in names) or any(n.startswith("/") or ".." in n.split("/") for n in names):
                raise RuntimeError("the downloaded package does not look right")
            t.extractall(work)
        setup = os.path.join(work, "vnaaats-server", "deploy", "setup.sh")
        snap = snapshot()
        say("deploying %s" % sig)
        res = subprocess.run(["bash", setup], cwd=work, capture_output=True, text=True, timeout=900)
        tail = (res.stdout + res.stderr).strip().splitlines()[-6:]
        if res.returncode != 0 or not healthy():
            say("the new version did not come up (setup exit %s): %s" % (res.returncode, " | ".join(tail)[-400:]))
            restore(snap)
            ok = healthy()
            say("previous version put back: %s" % ("running" if ok else "NOT answering - run: journalctl -u vnaaats -n 50"))
            return False
        say("deployed, server is answering")
        return True
    finally:
        shutil.rmtree(work, ignore_errors=True)


def main():
    if env_value("VNAAATS_AUTOUPDATE").lower() == "off":
        return 0
    os.makedirs(STATE_DIR, exist_ok=True)
    lock = open(os.path.join(STATE_DIR, "autoupdate.lock"), "w")
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except OSError:
        return 0                                                   # another update is running
    try:
        sig, url = fetch_release()
    except Exception as e:
        say("could not ask GitHub: %s" % e)
        return 0
    st = load_state()
    if sig and "deployed" not in st:                               # first run: what is on the release is what was just installed by hand
        st["deployed"], st["at"] = sig, int(time.time())
        save_state(st)
        say("automatic updates are on; current release noted (%s), newer ones will be deployed" % sig)
        return 0
    if not wanted(sig, st):
        return 0
    try:
        ok = deploy(sig, url)
    except Exception as e:                                         # a download, disk or package problem: say so in the log instead of failing silently
        say("update failed before the server was touched or after it was restored: %s: %s" % (type(e).__name__, e))
        ok = False
    if ok:
        st["deployed"], st["failed"] = sig, None
    else:
        st["failed"] = sig                                         # not tried again until a newer package is built
    st["at"] = int(time.time())
    save_state(st)
    return 0


if __name__ == "__main__":
    sys.exit(main())
