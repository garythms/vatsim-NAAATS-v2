/*
 * Defines the objects used in the app
 * Created by Andrew Ogden
 */
export type VoiceMap = { route: [string, number, number][]; report: { pos: string; lat: number; lon: number; act: string } | null; now: [number, number] | null; next: string };

export type Aircraft = {
  Callsign: string;
  Type: string;
  AssignedLevel: number;
  AssignedMach: number;
  Track: string;
  Route: string[];
  RouteEtas: string[];
  Departure: string;
  Arrival: string;
  Etd: string;
  Selcal: string;
  Datalink: boolean;
  SectorID: string;
  Direction: boolean;
  IsEquipped: boolean;
  TrackedBy: string;
  State: string;
  Relevant: boolean;
  TargetMode: number;
  LastUpdated: number;
  VoiceModePlan?: string; // what the flight plan remarks say
  VoiceModeSet?: boolean; // a controller changed it by hand
  VoiceMode?: string; // "text" = /T/ text only, "receive" = /R/ receive only (from the VATSIM flight plan remarks), "" = voice
  Comm: { kind: string; by: string; freq: string } | null; // who the pilot is tuned to on VATSIM: oceanic / domestic controller or UNICOM
  Scratch: string; // scratchpad note (same as the EuroScope scratchpad)
  Manual: boolean; // added by hand on the FDD (stays on the display)
  ContactMeFirst?: number; // ms: when the first .contactme was sent (0 = never)
  ContactMeAt?: number; // ms: when a .contactme was sent from the FDD (0 = never)
  NtSent: boolean; // natTrak reminder sent to the pilot (red star) - false once they request or an oceanic controller tracks
  Cpdlc: boolean; // connected to the CPDLC station
  HandoffTo?: string;                                           // the controller it was handed to, who has not accepted yet (the handoff prompt stays away)
  HandoffHeld?: { target: string; since: number } | null;     // the CPDLC contact message waits for this controller to accept the handoff
  Handoff?: { facility: string; fix: string; nm: number; name: string; soon: boolean; controller: string; frequency: string; code?: string; unicom: boolean; online?: { callsign: string; code: string; frequency: string }[] } | null; // next boundary, distance and who is online to take it
  DistNm: number | null; // nm from the pilot to the nearest route fix (VATSIM feed), null if unknown
  Offline: boolean | null; // true = the VATSIM feed is working and this pilot is not on it
  Entry: string; // first and last named/lat-lon point of the route in flight order (before any display reversal)
  Exit: string;
  EntryEta: number; // minutes since midnight at the first route point, -1 if unknown
  UpdatedBy: string; // who last changed level / Mach / track / SELCAL / route (position + name, or plugin callsign)
  UpdatedAt: number; // epoch ms, 0 if unknown
  History: { at: string; by: string; changes: Record<string, [any, any]> }[];
  IsConc: boolean; // Concorde
  VoiceNext: number; // route fixes before this index are behind its last voice report
  VoiceNextFix: string; // the next route fix ahead of the last voice report
  VoiceMap: VoiceMap | null; // route, last report and calculated position, for the map in the position report window
  VoiceFrom: number; // fixes before this index were already passed when it was first tracked: no report is expected for them
  VoiceReports: boolean; // reports by voice, controllers type its times in: always Concorde, or any flight a controller switched on
  PosFixes: string[]; // route fixes in flight order (position report rows)
  PosCalc: string[]; // calculated times for those fixes, same order
  PosReports: Record<string, { est: string; act: string; by: string; at: string }>;
  Source?: string; // 'plugin' = posted by a controller, 'vatsim' = filed flight plan from the VATSIM data feed
};

export type NatTrakData = {
  callsign: string;
  status: string;
  nat: string;
  fix: string;
  level: number;
  mach: number;
  estimating_time: string;
  clearance_issued: string;
  cleared_by?: string; // only if natTrak says who processed it
  extra_info: string;
}

export type Waypoint = {
  name: string;
  latitude: number;
  longitude: number;
};

export enum TrackDirection {
  Unknown = 0,
  Westbound = 1,
  Eastbound = 2,
}

export type NatTrack = {
  Identifier: string;
  TMI: string;
  Route: Waypoint[];
  FlightLevels: number[];
  Direction: number;
  ValidTo: number;
  ValidFrom: number;
  Supersonic?: boolean; // Concorde track (SM, SN, SO, SP)
  Tango?: boolean; // Shanwick Tango route (T9, T290, T213, T13, T16)
  TangoDir?: string; // "north" | "south" | "both"
  BlockLevel?: string; // e.g. FL470-600
  Use?: string; // e.g. westbound only
};
