"""Auto contact me: a one-time offer made to a controller after they first connect to CPDLC.

"Do you want to send a contact me message to all aircraft currently in your airspace?"  If they say yes, a Contact Me command is queued for
every airborne aircraft that is inside the oceanic area they control and that no oceanic controller is tracking yet and that is more than 60 nm from leaving the airspace.  The controller's
EuroScope plugin types them one after another (the same "contactme" command the Contact Me button uses).  Asked once per web session.
"""
import logging
import math
import threading

import cpdlc as cpdlc_mod
import rcl_auto as rcl_auto_mod

log = logging.getLogger("vnaaats.contactall")

MAX_AIRCRAFT = 60              # never queue more than this in one go
GANDER_PREFIXES = ("CZQO", "CZQX")
SHANWICK_PREFIXES = ("EGGX",)
MIN_TO_EXIT_NM = 60            # an aircraft this close to leaving the airspace (or closer) is left out
ENTRY_NM = 40                  # "at the entry point": an aircraft that has come this far (or less) into the airspace by the border it entered through
SPLIT_LON = -30.0              # east of 30W is Shanwick's side of the area, west of it Gander's


SOUTH_LAT, NORTH_LAT = 45.0, 61.0     # the south and north boundary of the area, rounded: only for the distances shown to the controller

# The real airspace outlines, taken from the vNAAATS sector file (the GANDER OCA FIR and SHANWICK-OCA borders): (lat, lon) corners, west is negative.
# Contact Me used to be offered to every aircraft in a box from 43N to 72N and 53W to 15W, which includes New York, Reykjavik and Santa Maria oceanic.
GANDER_OCA = [(44.5, -49.99), (45.0, -51.0), (49.0, -51.0), (52.65, -53.74), (53.0, -54.0), (53.15, -54.16), (53.56, -54.6), (53.93, -55.0), (56.45, -58.32),
              (57.0, -59.0), (58.15, -60.05), (58.47, -60.35), (61.0, -63.0), (61.5, -63.0), (62.0, -63.0), (64.0, -63.0), (65.32, -63.0), (65.5, -60.0),
              (65.7, -58.39), (65.0, -57.75), (63.5, -55.83), (63.5, -39.0), (61.0, -30.0), (45.0, -30.0), (45.0, -40.0), (44.5, -40.0)]
SHANWICK_OCA = [(51.0, -15.0), (49.0, -15.0), (49.0, -14.0), (48.84, -12.0), (48.73, -10.5), (48.6, -9.0), (48.57, -8.75), (47.25, -8.75), (45.0, -8.75),
                (45.0, -13.0), (45.0, -30.0), (61.0, -30.0), (61.0, -10.0), (60.67, -10.0), (59.33, -10.0), (58.67, -10.0), (57.33, -10.0), (57.0, -10.0),
                (57.0, -15.0), (54.74, -15.0), (54.0, -15.0), (52.5, -15.0)]


def _inside(poly, lat, lon):
    """Point in polygon (ray to the east)."""
    c = False
    n = len(poly)
    for i in range(n):
        (la1, lo1), (la2, lo2) = poly[i], poly[(i + 1) % n]
        if (la1 > lat) != (la2 > lat) and lon < lo1 + (lat - la1) * (lo2 - lo1) / (la2 - la1):
            c = not c
    return c


def in_airspace(position, lat, lon):
    """Is this point inside the airspace this position controls: Gander for CZQO and CZQX, Shanwick for EGGX, either for any other position."""
    pos = (position or "").upper()
    if pos.startswith(GANDER_PREFIXES):
        return _inside(GANDER_OCA, lat, lon)
    if pos.startswith(SHANWICK_PREFIXES):
        return _inside(SHANWICK_OCA, lat, lon)
    return _inside(GANDER_OCA, lat, lon) or _inside(SHANWICK_OCA, lat, lon)


def edges(position, eastbound):
    """(entry edge lon, exit edge lon) for an aircraft in this position's airspace; None when its direction is unknown."""
    if eastbound is None:
        return None
    pos = (position or "").upper()
    if pos.startswith(GANDER_PREFIXES):
        west, east = rcl_auto_mod.OCA_WEST_LON, SPLIT_LON                    # Gander: 53W to 30W
    elif pos.startswith(SHANWICK_PREFIXES):
        west, east = SPLIT_LON, rcl_auto_mod.OCA_EAST_LON                    # Shanwick: 30W to 15W
    else:
        west, east = rcl_auto_mod.OCA_WEST_LON, rcl_auto_mod.OCA_EAST_LON
    return (west, east) if eastbound else (east, west)


def nm_along(lat, lon, edge):
    return abs(edge - lon) * 60.0 * math.cos(math.radians(lat))


def nm_to_exit(position, lat, lon, eastbound):
    """Rough distance in nm along the latitude to the edge this aircraft leaves the position's airspace by; None when its direction is unknown."""
    e = edges(position, eastbound)
    return None if e is None else nm_along(lat, lon, e[1])


def nm_inside_ahead(position, lat, lon, heading, limit=300, step=10):
    """How far (nm, to the nearest step) the aircraft carries on inside this position's airspace if it holds its heading: the real outline is walked
    along, so an aircraft that only clips a corner (the north-west of Gander's, over Baffin and Greenland) gets a short distance, whatever its
    longitude. Returns `limit` when it is still inside after that, None when the heading is not known."""
    if not isinstance(heading, (int, float)):
        return None
    brg = math.radians(float(heading) % 360)
    for d in range(step, limit + step, step):
        la = lat + math.degrees(math.cos(brg) * d / 3440.065)
        lo = lon + math.degrees(math.sin(brg) * d / 3440.065 / max(0.1, math.cos(math.radians((lat + la) / 2))))
        if not in_airspace(position, la, lo):
            return d - step
    return limit


def nm_to_ns(lat):
    """(nm, "N" or "S") to the nearest north or south boundary."""
    south, north = max(0.0, (lat - SOUTH_LAT) * 60.0), max(0.0, (NORTH_LAT - lat) * 60.0)
    return (round(south), "S") if south <= north else (round(north), "N")


class ContactAll:
    def __init__(self, queue, network, store, oceanic_prefixes):
        self.queue, self.network, self.store = queue, network, store
        self.prefixes = tuple(oceanic_prefixes)
        self.lock = threading.Lock()
        self.answered = {}                      # web session token -> "sent" / "skipped" / "none"

    def aircraft(self, position):
        """Callsigns of the aircraft currently inside this position's airspace, west to east."""
        return [a["callsign"] for a in self.candidates(position)]

    def entering(self, position):
        """Callsigns of the aircraft that have just entered this position's airspace (within ENTRY_NM of the border they came in by), west to east."""
        return [a["callsign"] for a in self.candidates(position) if a.get("fromEntryNm") is not None and a["fromEntryNm"] <= ENTRY_NM]

    def candidates(self, position):
        """The aircraft currently inside this position's airspace that can be offered Contact Me, west to east, each with its distances:
        {callsign, fromEntryNm (since the border it came in by), toExitNm, toNsNm and ns ("N"/"S": the nearest north or south boundary)}."""
        if not self.network:
            return []
        pos = (position or "").upper()
        with self.network.lock:
            where = dict(self.network.positions)
            pilots = dict(self.network.pilots)
        out = []
        for cs, p in where.items():
            try:
                lat, lon = float(p[0]), float(p[1])
            except (TypeError, ValueError, IndexError):
                continue
            if not in_airspace(pos, lat, lon):
                continue
            pilot = pilots.get(cs) or {}
            alt, gs = pilot.get("altitude"), pilot.get("groundspeed")
            if isinstance(alt, (int, float)) and alt < rcl_auto_mod.MIN_AIRBORNE_ALT:
                continue
            if isinstance(gs, (int, float)) and gs < rcl_auto_mod.MIN_GROUNDSPEED:
                continue
            rec = (self.store.get(cs) if self.store else None) or {}
            east = rec.get("direction") if isinstance(rec.get("direction"), bool) else None
            hdg = pilot.get("heading")
            if east is None and isinstance(hdg, (int, float)):
                east = 0 <= hdg % 360 < 180                      # no filed direction: go by the heading
            to_exit = nm_to_exit(pos, lat, lon, east)
            if to_exit is not None and to_exit <= MIN_TO_EXIT_NM:
                continue                                          # about to leave: not worth calling
            ahead = nm_inside_ahead(pos, lat, lon, hdg)
            if ahead is not None and ahead <= MIN_TO_EXIT_NM:
                continue                                          # only skimming a corner of the outline: it leaves within a minute or so on its heading
            by = str(rec.get("trackedBy", "")).upper()
            if by and by.startswith(self.prefixes + ("NATTRAK",)):
                continue                                  # an oceanic controller already has it
            ed = edges(pos, east)
            ns, side = nm_to_ns(lat)
            out.append((lon, {"callsign": cs, "fromEntryNm": round(nm_along(lat, lon, ed[0])) if ed else None,
                              "toExitNm": round(to_exit) if to_exit is not None else None, "toNsNm": ns, "ns": side, "lat": round(lat, 1), "lon": round(lon, 1)}))
        return [a for _, a in sorted(out, key=lambda x: x[0])][:MAX_AIRCRAFT]

    def status(self, token, position, cpdlc_on):
        """{"ask": True, "count": n, "callsigns": [...]} when the offer should be on the controller's screen now."""
        if not cpdlc_on or not token:
            return {"ask": False}
        with self.lock:
            if token in self.answered:
                return {"ask": False}
        cands = self.candidates(position)
        if not cands:
            with self.lock:
                self.answered[token] = "none"             # nobody to contact at the moment of connecting: no offer
            return {"ask": False}
        return {"ask": True, "count": len(cands), "callsigns": [c["callsign"] for c in cands], "aircraft": cands}

    def answer(self, token, position, by, send, chosen=None):
        """The controller's yes or no, with the aircraft they ticked (None = all of them). Returns the callsigns a Contact Me was queued for."""
        with self.lock:
            if token in self.answered:
                return []                                 # already answered: a second press does nothing
            self.answered[token] = "sent" if send else "skipped"
        if not send:
            return []
        calls = self.aircraft(position)
        if chosen is not None:
            wanted = {str(c).upper() for c in chosen}
            calls = [c for c in calls if c in wanted]         # only aircraft that are still eligible now
        text = cpdlc_mod.contact_me_text(self.network, position)
        for cs in calls:
            self.queue.add(position.upper(), "contactme", cs, {"text": text}, by=by[:60])
        log.info("Auto contact me: %s sent Contact Me to %d aircraft", position, len(calls))
        return calls

    def forget(self, token):
        with self.lock:
            self.answered.pop(token, None)
