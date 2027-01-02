#pragma once
#include "EuroScopePlugIn.h"
#include <vector>
#include "Constants.h"
#include "Utils.h"
#include "Structures.h"
#include "RoutesHelper.h"
#include "DataHandler.h"
#include "Styles.h"
#include <gdiplus.h>
#include <map>

using namespace std;
using namespace Colours;
using namespace Gdiplus;
using namespace EuroScopePlugIn;

class CConflictDetection
{
	public:
		// PIV
		static vector<CAircraftStatus> PIVLocations1;
		static vector<CAircraftStatus> PIVLocations2;
		static vector<CRoutePosition> PIVRoute1;
		static vector<CRoutePosition> PIVRoute2;
		static vector<CSepStatus> PIVSeparationStatuses;
		static map<string, int>* aircraftOnScreen;

		// STCA
		static vector<CSTCAStatus> CurrentSTCA;

		// Range Bearing Line tool
		static void RBLTool(CDC* dc, Graphics* g, CRadarScreen* screen, string target1, string target2);

		// Separation vector tool
		static void SepTool(CDC* dc, Graphics* g, CRadarScreen* screen, string targetA, string targetB);

		// Path Intercept Vector tool
		static void PIVTool(CRadarScreen* screen, string targetA, string targetB);

		// Path Intercept Vector tool
		static void RenderPIV(CDC* dc, Graphics* g, CRadarScreen* screen, string targetA, string targetB);
		static void RenderConflictHighlight(CDC* dc, Graphics* g, CRadarScreen* screen, const string& selected); // draws where an alert between the selected aircraft and another will happen
		static string BuildConflictReport(CRadarScreen* screen); // the alerts that involve an aircraft I am tracking, as text for the server / FDD

		// STCA (run every 10s)
		static void CheckSTCA(CRadarScreen* screen, CRadarTarget* target, map<string, int>* onScreenAircraft);

		// Probe tool
		static bool ProbeTool(CRadarScreen* screen, string callsign, map<string, vector<CSepStatus>>* statuses, CAircraftFlightPlan* copy = nullptr);

	private: 
		// Separation values
		// Required vertical separation minus a 200 ft allowance: real altitudes wobble (FL350 / FL340 can measure 960 ft apart)
		static const int SEPV_LOW = 800;       // 1000 ft RVSM
		static const int SEPV_HIGH = 1700;     // 2000 ft above FL410
		static const int SEPV_SUPERSONIC = 3700; // 4000 ft supersonic / Concorde
		static const int SEPLAT_NONREDUCED = 60; // NM
		static const int SEPLAT_REDUCED = 15; // NM, equipped pairs: lateral minimum
		static const int SEPLAT_REDUCED_WARN = 17; // NM, equipped pairs: a warning while the lateral gap is this or less (critical below SEPLAT_REDUCED)
		static const int SEPLON_REDUCED = 15; // NM, equipped pairs: longitudinal minimum, whatever the angle between the tracks
		static const int SEPLON_REDUCED_UNDER45 = 15; // NM, the same 15 NM (no separate figure for tracks under 45 degrees apart)
		static const int SEPLON_REDUCED_WARNMARGIN = 2; // NM, warning from this far above the minimum down to it (17 NM or less, critical below 15)
		static const int SEPLON_NONRED_SAME_WARN = 15; // Minutes
		static const int SEPLON_NONRED_SAME = 10; // Minutes
		static const int SEPLON_NONRED_X_WARN = 20; // Minutes
		static const int SEPLON_NONRED_X = 15; // Minutes (non-ADS-B crossing tracks)
		static const int SEPLON_OPP_WARN = 20; // Minutes to meet, opposite direction (warning)
		static const int SEPLON_OPP = 15; // Minutes to meet, opposite direction (vertical separation needed by then)
		static const int RVSM_CEILING = 41100; // FL410 plus 100 ft for altimeter readings

		// Detect a conflict status between two aircraft (current or future)
		static CSepStatus DetectStatus(CRadarScreen* screen, CAircraftStatus* aircraftA, CAircraftStatus* aircraftB);

		// Get an aircraft's status along its route
		static vector<CAircraftStatus> GetStatusesAlongRoute(CRadarScreen* screen, string callsign, int groundSpeed, int altitude, int pivID);

		// Get statuses along the route points
		static vector<CAircraftStatus> GetStatusesAlongRoutePoints(CRadarScreen* screen, string callsign, int groundSpeed, int altitude);

		// Mach number technique
		static int MachNumberTechnique(CRadarScreen* screen, CAircraftStatus* aircraftA, CAircraftStatus* aircraftB, string point);
};

