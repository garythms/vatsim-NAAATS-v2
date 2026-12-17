"""Auto contact me: a one-time offer made to a controller after they first connect to CPDLC.

"Do you want to send a contact me message to all aircraft currently in your airspace?"  If they say yes, a Contact Me command is queued for
every airborne aircraft that is inside the oceanic area they control and that no oceanic controller is tracking yet and that is more than 60 nm from leaving the airspace.  The controller's
EuroScope plugin types them one after another (the same "contactme" command the Contact Me button uses).  Asked once per web session.
"""
import logging
import math
import threading

import rcl_auto as rcl_auto_mod

log = logging.getLogger("vnaaats.contactall")

MAX_AIRCRAFT = 60              # never queue more than this in one go
GANDER_PREFIXES = ("CZQO", "CZQX")
SHANWICK_PREFIXES = ("EGGX",)
MIN_TO_EXIT_NM = 60            # an aircraft this close to leaving the airspace (or closer) is left out
SPLIT_LON = -30.0              # east of 30W is Shanwick's side of the area, west of it Gander's


SOUTH_LAT, NORTH_LAT = 45.0, 61.0     # the south and north boundary of the area, rounded: only for the distances shown to the controller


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
            if rcl_auto_mod.oca_state((lat, lon), None) != "inside":
                continue
            if pos.startswith(GANDER_PREFIXES) and lon > SPLIT_LON:
                continue
            if pos.startswith(SHANWICK_PREFIXES) and lon <= SPLIT_LON:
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
        for cs in calls:
            self.queue.add(position.upper(), "contactme", cs, {"text": ".contactme"}, by=by[:60])
        log.info("Auto contact me: %s sent Contact Me to %d aircraft", position, len(calls))
        return calls

    def forget(self, token):
        with self.lock:
            self.answered.pop(token, None)
