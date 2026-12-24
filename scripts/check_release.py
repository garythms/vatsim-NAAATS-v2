#!/usr/bin/env python3
"""Release checks. python3 scripts/check_release.py [--release] [--base origin/master]

--release  (used on a pull request or push to server-and-squawk): everything that makes a release real must agree:
             * VatsimNAAATS/Constants.h PLUGIN_VERSION equals pluginversion.txt (the file decides which GitHub release FDD for Windows downloads the plugin from)
             * web/CHANGELOG.md has no "## Unreleased" section left (scripts/release.py renames it) and its first section is the display version in web/src/config.json
             * SERVER_VERSION, the display version and the plugin version look like 1.2.3
--base REF  (used on a pull request to master): when code changed (web/src, server/*.py, VatsimNAAATS/*.cpp|h) web/CHANGELOG.md must have changed too.
             Put "No changelog" in the pull request description (env PR_BODY) when a change really needs no entry.
Exit status 1 and a plain message when something is wrong.
"""
import argparse, json, os, re, subprocess, sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
def read(*p):
    with open(os.path.join(ROOT, *p), encoding="utf-8") as f: return f.read()

def release_checks():
    bad = []
    m = re.search(r'const string PLUGIN_VERSION = "([^"]*)"', read("VatsimNAAATS", "Constants.h"))
    plugin = m.group(1) if m else ""
    txt = read("pluginversion.txt").strip()
    if plugin != txt:
        bad.append("The plugin version in VatsimNAAATS/Constants.h is %s but pluginversion.txt says %s. FDD for Windows downloads the plugin from the GitHub release named in pluginversion.txt, so the new plugin would never reach controllers. Run: python3 scripts/release.py --server X --display Y --plugin %s" % (plugin or "?", txt, plugin or "Z"))
    m = re.search(r'^SERVER_VERSION = "([^"]*)"', read("server", "vnaaats_server.py"), re.M)
    server = m.group(1) if m else ""
    display = json.loads(read("web", "src", "config.json")).get("version", "")
    for name, v in (("plugin", plugin), ("server", server), ("display", display)):
        if not re.fullmatch(r"\d+\.\d+\.\d+", v): bad.append("The %s version %r is not like 2.8.0 (a test build cannot be released)." % (name, v))
    log = read("web", "CHANGELOG.md")
    if re.search(r"^## Unreleased", log, re.M):
        bad.append("web/CHANGELOG.md still has a '## Unreleased' section. Run scripts/release.py to give it the release version and date.")
    first = re.search(r"^## (\S+)", log, re.M)
    if not first or first.group(1) != display:
        bad.append("The first section of web/CHANGELOG.md is %r but web/src/config.json says the display version is %r." % (first.group(1) if first else None, display))
    return bad

def changelog_check(base):
    out = subprocess.run(["git", "diff", "--name-only", base + "...HEAD"], cwd=ROOT, capture_output=True, text=True)
    if out.returncode != 0: return ["Could not compare with %s: %s" % (base, out.stderr.strip())]
    files = out.stdout.split()
    code = [f for f in files if (f.startswith("web/src/") or re.fullmatch(r"server/[^/]+\.py", f) or re.fullmatch(r"VatsimNAAATS/[^/]+\.(cpp|h)", f)) and f != "web/src/config.json"]
    if code and "web/CHANGELOG.md" not in files and "no changelog" not in os.environ.get("PR_BODY", "").lower():
        return ["This change touches the display, server or plugin (%s%s) but web/CHANGELOG.md was not changed. Add a line under '## Unreleased' (start it with 'Plugin:' for plugin changes), or write 'No changelog' in the pull request description." % (", ".join(code[:3]), ", ..." if len(code) > 3 else "")]
    return []

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--release", action="store_true"); ap.add_argument("--base")
    a = ap.parse_args()
    bad = []
    if a.release: bad += release_checks()
    if a.base: bad += changelog_check(a.base)
    if not a.release and not a.base: sys.exit("Nothing to check: use --release and/or --base REF")
    for b in bad: print("ERROR:", b)
    if bad: sys.exit(1)
    print("Release checks passed.")
main()
