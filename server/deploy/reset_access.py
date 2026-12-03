#!/usr/bin/env python3
"""Make everyone's vNAAATS access run out now, so every controller has to sign in with VATSIM again (run on the server, as root).

    python3 /opt/vnaaats/deploy/reset_access.py          shows how many would be reset
    python3 /opt/vnaaats/deploy/reset_access.py --yes    does it

Access is not withdrawn: it only runs out. The next VATSIM sign-in (the rating / roster check) makes a fresh one, and FDD for
Windows saves it into vnaaats.cfg by itself. Do this only once the update that does that is out; until a controller has signed in
again, their plugin cannot send flight data. People whose access was withdrawn on purpose stay withdrawn.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
for d in (os.path.join(HERE, ".."), "/opt/vnaaats"):
    if os.path.exists(os.path.join(d, "members.py")):
        sys.path.insert(0, d)
        break
import members as members_mod
from vnaaats_server import FlightStore


def main(argv):
    db = os.environ.get("VNAAATS_DB", "/var/lib/vnaaats/vnaaats.db")
    members = members_mod.MemberKeys(FlightStore(db))
    live = [m for m in members.listing() if not m["revoked"] and not m["expired"]]
    print("%d people have access now." % len(live))
    if "--yes" not in argv:
        print("Nothing changed. Run again with --yes to make all of it run out.")
        return 0
    print("%d reset. Everyone signs in with VATSIM again." % members.expire_all())
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
