#include "pch.h"
#include "AcTargets.h"
#include "Utils.h"
#include "ConflictDetection.h"
#include "MenuBar.h"
#include "Logger.h"

// Slow-draw warnings: only draws of 15 ms or more are worth a log line, and one aircraft is logged at most once a minute (a busy session
// used to write hundreds of 4 ms lines, which cost time and buried the real problems). The draw thread is the only caller.
static bool ShouldLogSlowDraw(const string& callsign, const char* kind, double ms) {
	if (ms < 15.0) return false;
	static map<string, clock_t> last;
	string key = callsign + "|" + kind;
	clock_t now = clock();
	auto it = last.find(key);
	if (it != last.end() && (double)(now - it->second) / (double)CLOCKS_PER_SEC < 60.0) return false;
	last[key] = now;
	if (last.size() > 2000) last.clear();
	return true;
}


using namespace Colours;

clock_t CAcTargets::twoSecondTimer = clock();
clock_t CAcTargets::fiveSecondTimer = clock();
string CAcTargets::SearchedAircraft = "";
string CAcTargets::OpenTrackingDialog = "";
map<string, bool> CAcTargets::ButtonStates;
map<string, pair<POINT, clock_t>> CAcTargets::CallsignPoints;

void CAcTargets::Initialise() {
	// Initialise button states
	ButtonStates["Co-ord"] = false;
	ButtonStates["Track"] = false;
	ButtonStates["Release"] = false;
	ButtonStates["Accept"] = false;
	ButtonStates["Refuse"] = false;
}

CPosition CAcTargets::DisplayPosition(CAircraftFlightPlan* fp, CFlightPlan& flightPlan, CPosition live, bool* overdue) {
	if (overdue) *overdue = false;
	if (!fp || !fp->VoiceReports) return live;
	// Only while a controller (anyone) has the aircraft: until then it moves with the real position
	bool tracked = flightPlan.GetTrackingControllerIsMe() || string(flightPlan.GetTrackingControllerCallsign()) != "";
	if (!tracked) return live;
	if (fp->VpOverdue) {
		if (overdue) *overdue = true;
		CPosition p; p.m_Latitude = fp->VpOverLat; p.m_Longitude = fp->VpOverLon;
		return p;
	}
	if (fp->VpLast) {
		CPosition p; p.m_Latitude = fp->VpLastLat; p.m_Longitude = fp->VpLastLon;
		return p;
	}
	return live; // no report entered yet: nothing to calculate from
}

// Where the pilot last reported (a green diamond with "POSITION 1432") and the direct line from there to the next fix on the route, which is the line the
// tag follows. Only for voice position report aircraft that I am tracking.
void CAcTargets::RenderVoiceReport(Graphics* g, CDC* dc, CRadarScreen* screen, CAircraftFlightPlan* acFP, CFlightPlan& fp) {
	if (!acFP || !acFP->VoiceReports || !acFP->VpRpt || !fp.IsValid() || !fp.GetTrackingControllerIsMe()) return;
	int sDC = dc->SaveDC();
	g->SetSmoothingMode(SmoothingModeAntiAlias);
	Color col(255, 74, 222, 128);
	CPosition rp; rp.m_Latitude = acFP->VpRptLat; rp.m_Longitude = acFP->VpRptLon;
	POINT r = screen->ConvertCoordFromPositionToPixel(rp);
	if (acFP->VpHasNext) {
		CPosition np; np.m_Latitude = acFP->VpNextLat; np.m_Longitude = acFP->VpNextLon;
		POINT n = screen->ConvertCoordFromPositionToPixel(np);
		Pen dash(col, 1);
		dash.SetDashStyle(DashStyleDash);
		g->DrawLine(&dash, r.x, r.y, n.x, n.y);
	}
	Point diamond[4] = { Point(r.x, r.y - 5), Point(r.x + 5, r.y), Point(r.x, r.y + 5), Point(r.x - 5, r.y) };
	SolidBrush brush(col);
	g->FillPolygon(&brush, diamond, 4);
	FontSelector::SelectMonoFont(12, dc);
	dc->SetTextColor(RGB(74, 222, 128));
	dc->SetTextAlign(TA_LEFT);
	dc->TextOutA(r.x + 8, r.y + 6, acFP->VpRptText.c_str());
	dc->RestoreDC(sDC);
}

void CAcTargets::RenderTarget(Graphics* g, CDC* dc, CRadarScreen* screen, CRadarTarget* target, bool tagsOn, map<int, CWinButton>* toggleData, bool halo, bool ptl, CSTCAStatus* status) {
	// 2 second timer
	double twoSecT = (double)(clock() - twoSecondTimer) / ((double)CLOCKS_PER_SEC);

	// Performance timer
	double functionClock = clock();

	// Get the aircraft's position and heading
	POINT acPoint = screen->ConvertCoordFromPositionToPixel(target->GetPosition().GetPosition());

	// Callsign
	string cs = target->GetCallsign();

	// Flight plan
	CFlightPlan fp = screen->GetPlugIn()->FlightPlanSelect(cs.c_str());
	CAircraftFlightPlan* acFP = CDataHandler::GetFlightData(cs);

	// Voice position report aircraft: while tracked, drawn at the position calculated from the last report (held at the next fix, flashing, when a report is overdue); green while nobody tracks them
	bool voiceOverdue = false;
	CPosition shownPos = DisplayPosition(acFP, fp, target->GetPosition().GetPosition(), &voiceOverdue);
	acPoint = screen->ConvertCoordFromPositionToPixel(shownPos);
	bool voiceGreen = acFP->VoiceReports && !(fp.GetTrackingControllerIsMe() || string(fp.GetTrackingControllerCallsign()) != "");

	// Radar flags	
	acFP->TargetMode = CUtils::GetTargetMode(target->GetPosition().GetRadarFlags());
	CRadarTargetMode targetMode = acFP->TargetMode;

	// Check if there is an active handoff to client 
	bool isHandoffToMe = string(fp.GetHandoffTargetControllerCallsign()) == string(screen->GetPlugIn()->ControllerMyself().GetCallsign());

	// Aircraft position
	CPosition position = target->GetPosition().GetPosition();

	// After UNICOM + logoff the server asks for the tag to be released
	if (acFP->ReleaseRequested) {
		acFP->ReleaseRequested = false;
		if (fp.GetTrackingControllerIsMe()) fp.EndTracking();
	}

	// Save context for later
	int sDC = dc->SaveDC();

	// Define brushes and a container for the target
	SolidBrush orangeBrush(TargetOrange);
	SolidBrush blueBrush(TargetBlue);
	SolidBrush yellowBrush(WarningYellow);
	SolidBrush redBrush(CriticalRed);
	SolidBrush whiteBrush(TextWhite);
	SolidBrush greenBrush(VoiceGreen);
	Pen greenPen(&greenBrush, 1.5);
	Pen bluePen(&blueBrush, 1.5);
	Pen orangePen(&orangeBrush, 1.5);
	Pen whitePen(&whiteBrush, 1.5);
	Pen redPen(&redBrush, 1.5);
	Pen yellowPen(&yellowBrush, 1.5);
	GraphicsContainer gContainer;

	// Begin drawing
	gContainer = g->BeginContainer();

	// Set text colour
	COLORREF textColour = TargetBlue.ToCOLORREF(); // Default colour
	if (status->ConflictStatus == CConflictStatus::CRITICAL) {
		// Critical conflict status, so flash callsign white and red
		if (twoSecT >= 1.1) {
			textColour = TextWhite.ToCOLORREF();
		}
		else {
			textColour = CriticalRed.ToCOLORREF();
		}
	}
	else if (status->ConflictStatus == CConflictStatus::WARNING) {
		// Warning status, turn tag yellow
		textColour = WarningYellow.ToCOLORREF();
	}
	else {
		// Check jurisdiction
		if (!fp.GetTrackingControllerIsMe()) {
			// Callsign blue, no critical conflict
			textColour = TargetBlue.ToCOLORREF();

			// Orange if observer
			if (!screen->GetPlugIn()->ControllerMyself().IsController()) {
				if (position.m_Longitude > -70 && position.m_Longitude < -5)
					textColour = TargetOrange.ToCOLORREF();
				if (position.m_Latitude < 80 && position.m_Longitude < -35)
					textColour = TargetOrange.ToCOLORREF();
			}
		}
		else {
			// No conflict or only warning, tag orange
			textColour = TargetOrange.ToCOLORREF();
		}
	}

	// Draw the tracking controller
	FontSelector::SelectMonoFont(12, dc);
	dc->SetTextColor(textColour);
	dc->SetTextAlign(TA_CENTER);
	string line;
	if (tagsOn) {
		line = string(fp.GetTrackingControllerId()) != "" ? string(fp.GetTrackingControllerId()) : "";
		dc->TextOutA(acPoint.x, acPoint.y - 20, line.c_str());
	}

	// Anti aliasing
	g->SetSmoothingMode(SmoothingModeAntiAlias);

	// TODO: Abstract this from this method
	// We change the target based on state
	// Set middle
	g->TranslateTransform(acPoint.x, acPoint.y, MatrixOrderAppend);
	// Every target is drawn as a jet aircraft icon pointing along its heading, like the real system.
	// Filled = cleared or tracked by a controller, outline only = neither. Colour: critical (flashing) / warning / handoff to me / mine / not mine.
	{
		g->RotateTransform(target->GetPosition().GetReportedHeadingTrueNorth());

		// This is the aircraft icon
		Point points[19] = {
			Point(0,-8),
			Point(-1,-7),
			Point(-1,-2),
			Point(-8,3),
			Point(-8,4),
			Point(-1,2),
			Point(-1,7),
			Point(-4,9),
			Point(-4,10),
			Point(0,9),
			Point(4,10),
			Point(4,9),
			Point(1,7),
			Point(1,2),
			Point(8,4),
			Point(8,3),
			Point(1,-2),
			Point(1,-7),
			Point(0,-8)
		};

		// Pick the colour
		SolidBrush* iconBrush = &blueBrush;
		Pen* iconPen = &bluePen;
		if (voiceGreen) {
			// Voice position report aircraft nobody is tracking: green, moving
			iconBrush = &greenBrush;
			iconPen = &greenPen;
		}
		else if (status->ConflictStatus == CConflictStatus::CRITICAL) {
			// Critical conflict status, so flash white and red
			bool white = twoSecT >= 1.1;
			iconBrush = white ? &whiteBrush : &redBrush;
			iconPen = white ? &whitePen : &redPen;
		}
		else if (status->ConflictStatus == CConflictStatus::WARNING) {
			iconBrush = &yellowBrush;
			iconPen = &yellowPen;
		}
		else if (isHandoffToMe) {
			iconBrush = &whiteBrush;
			iconPen = &whitePen;
		}
		else if (fp.GetTrackingControllerIsMe()) {
			iconBrush = &orangeBrush;
			iconPen = &orangePen;
		}

		// A voice position report is overdue: flash the symbol white
		if (voiceOverdue && twoSecT >= 1.1) {
			iconBrush = &whiteBrush;
			iconPen = &whitePen;
		}

		// Solid when cleared, or whenever any controller is tracking the aircraft (clearance or not)
		bool isTracked = fp.GetTrackingControllerIsMe() || string(fp.GetTrackingControllerCallsign()) != "";
		if (acFP->IsCleared || isTracked) {
			g->FillPolygon(iconBrush, points, 19);
		}
		else {
			g->DrawPolygon(iconPen, points, 19);
		}

		// Cleanup
		g->EndContainer(gContainer);
	}

	// Check if leader lines are selected
	if (ptl) {
		// Get ptl value
		int val = toggleData->at(CMenuBar::BTN_PTL).Cycle;

		// Leader minutes
		int min = 0;

		// Switch
		switch (val) {
		case 0:
			min = 5;
			break;
		case 1:
			min = 10;
			break;
		case 2:
			min = 15;
			break;
		case 3:
			min = 20;
			break;
		case 4:
			min = 25;
			break;
		case 5:
			min = 30;
			break;
		case 6:
			min = 60;
			break;
		}

		// Get aircraft point at that time
		int distance = CUtils::GetDistanceSpeedTime(target->GetPosition().GetReportedGS(), min * 60);
		POINT ptlPoint = screen->ConvertCoordFromPositionToPixel(CUtils::GetPointDistanceBearing(shownPos, distance, target->GetPosition().GetReportedHeadingTrueNorth()));

		// Draw leader
		Pen pen(Colours::TargetOrange, 1);
		Pen pen2(Colours::TargetBlue, 1);
		if (fp.GetTrackingControllerIsMe())
			g->DrawLine(&pen, acPoint.x, acPoint.y, ptlPoint.x, ptlPoint.y);
		else
			g->DrawLine(&pen2, acPoint.x, acPoint.y, ptlPoint.x, ptlPoint.y);

		// Cleanup
	}

	// Draw halos
	if (halo) {
		// Get ptl value
		int val = toggleData->at(CMenuBar::BTN_HALO).Cycle;

		// Leader miles (actually metres but whatever, the function converts)
		int dist = 0;

		// Switch
		switch (val) {
		case 0:
			dist = 9260; // 5 nautical miles in metres
			break;
		case 1:
			dist = 18520; // 10nm
			break;
		case 2:
			dist = 27780; // 15nm
			break;
		case 3:
			dist = 37040; // 20nm
			break;
		case 4:
			dist = 46300; // 25nm
			break;
		case 5:
			dist = 55560; // 30nm
			break;
		case 6:
			dist = 111120; // 60nm
			break;
		case 7:
			dist = 185200; // 100nm
			break;
		}

		// Get aircraft point at that time
		//int distance = CUtils::GetDistanceSpeedTime(target->GetGS(), min * 60);
		POINT haloPoint = screen->ConvertCoordFromPositionToPixel(CUtils::GetPointDistanceBearing(shownPos, dist, target->GetPosition().GetReportedHeadingTrueNorth()));

		// Get distance
		int radius = CUtils::GetDistanceBetweenPoints(acPoint, haloPoint);

		// Draw halo
		Rect temp(acPoint.x - radius, acPoint.y - radius, radius * 2, radius * 2);
		// Draw leader
		Pen pen(Colours::TargetOrange, 1);
		Pen pen2(Colours::TargetBlue, 1);
		if (fp.GetTrackingControllerIsMe())
			g->DrawEllipse(&pen, temp);
		else
			g->DrawEllipse(&pen2, temp);
		

		// Cleanup
	}
	
	// Restore context
	dc->RestoreDC(sDC);

	// Voice position report: plot the last report (not for aircraft I am not tracking, to keep the radar clear)
	RenderVoiceReport(g, dc, screen, acFP, fp);

	// Deallocate

	// Compute render time and store it
	clock_t t = clock();
	double lastRenderTimeMs = (t - functionClock) / (CLOCKS_PER_SEC / 1000);

	// Log if the draw was slow (15 ms or more, once a minute per aircraft)
	if (ShouldLogSlowDraw(target->GetCallsign(), "TARGET", lastRenderTimeMs)) {
		CLogger::Log(CLogType::WARN, "TARGET render time was >= 15ms. Time elapsed: " + to_string((int)round(lastRenderTimeMs)) + "ms.", target->GetCallsign());
	}
}

POINT CAcTargets::RenderTag(Graphics* g, CDC* dc, CRadarScreen* screen, CRadarTarget* target, pair<bool, POINT>* tagPosition, bool direction, CSTCAStatus* status, string asel) {	
	// 2 second timer
	double twoSecT = (double)(clock() - twoSecondTimer) / ((double)CLOCKS_PER_SEC);

	// Performance timer
	double functionClock = clock();

	// Get the aircraft's position and flight plan
	POINT acPoint = screen->ConvertCoordFromPositionToPixel(target->GetPosition().GetPosition());
	CFlightPlan acFP = screen->GetPlugIn()->FlightPlanSelect(target->GetCallsign());
	CAircraftFlightPlan fp;
	CDataHandler::GetFlightData(acFP.GetCallsign(), fp);
	string scratchNote = CDataHandler::SyncScratch(acFP); // scratchpad note (kept in step with the FDD)
	double dataDoneClock = clock(); // end of the data part (EuroScope lookups, flight data copy, scratchpad sync); the rest is drawing

	// Voice position report aircraft: the tag goes with the symbol (see RenderTarget)
	bool voiceOverdue = false;
	CPosition shownPos = DisplayPosition(&fp, acFP, target->GetPosition().GetPosition(), &voiceOverdue);
	acPoint = screen->ConvertCoordFromPositionToPixel(shownPos);
	bool voiceGreen = fp.VoiceReports && !(acFP.GetTrackingControllerIsMe() || string(acFP.GetTrackingControllerCallsign()) != "");

	// Callsign as shown on the tag: [BAW123] when the aircraft is connected to CPDLC
	string csText = string(acFP.GetCallsign());
	if (fp.CpdlcConnected) csText = "[" + csText + "]";
	if (fp.VoiceMode == "text") csText += " /t"; // text only: cannot hear or speak on voice
	else if (fp.VoiceMode == "receive") csText += " /r"; // receive only: hears voice, replies by text
	string csTagText = csText + (fp.NtSent ? "*" : ""); // width of the callsign plus the natTrak star, for the tag line

	// Check if there is an active handoff to client controller
	bool isHandoffToMe = string(acFP.GetHandoffTargetControllerCallsign()) == string(screen->GetPlugIn()->ControllerMyself().GetCallsign());

	// Save context for later
	int sDC = dc->SaveDC();

	// Aircraft position
	CPosition position = shownPos;

	// Tag rectangle
	CRect tagRect;
	try { // Temporary
		int tagOffsetX = tagPosition->second.x;
		int tagOffsetY = tagPosition->second.y;
		if (tagOffsetX == 0 && tagOffsetY == 0) { // default point, we need to set it
			if (tagPosition->first == true) {
				// Detailed

				if (direction) {
					tagRect = CRect(acPoint.x - 112, acPoint.y + 10, acPoint.x - 25, acPoint.y + 42);
				}
				else {
					tagRect = CRect(acPoint.x + 40, acPoint.y - 25, acPoint.x + 127, acPoint.y + 8);
				}
			}
			else {
				// Not detailed
				if (direction) {
					tagRect = CRect(acPoint.x - 112, acPoint.y + 10, acPoint.x - 25, acPoint.y + 42);
				}
				else {
					tagRect = CRect(acPoint.x + 40, acPoint.y - 25, acPoint.x + 127, acPoint.y + 8);
				}
			}
		}
		else {
			if (tagPosition->first == true) {
				// Detailed
				tagRect = CRect(acPoint.x + tagOffsetX, acPoint.y + tagOffsetY, (acPoint.x + tagOffsetX) + 88, (acPoint.y + tagOffsetY) + 33);
			}
			else {
				// Not Detailed
				tagRect = CRect(acPoint.x + tagOffsetX, acPoint.y + tagOffsetY, (acPoint.x + tagOffsetX) + 88, (acPoint.y + tagOffsetY) + 33);
			}
		}

		// Pick text colour
		COLORREF textColour = TargetBlue.ToCOLORREF();; // Default colour
		if (status->ConflictStatus == CConflictStatus::CRITICAL) {
			// Critical conflict status, so flash callsign white and red
			if (twoSecT >= 1.1) {
				textColour = TextWhite.ToCOLORREF();
			}
			else {
				textColour = CriticalRed.ToCOLORREF();
			}
		}
		else if (status->ConflictStatus == CConflictStatus::WARNING) {
			// Check jurisdiction
			if (acFP.GetTrackingControllerIsMe()) {
				textColour = WarningYellow.ToCOLORREF();
			}
		}
		else {
			// Check jurisdiction
			if (!acFP.GetTrackingControllerIsMe()) {
				// Callsign blue, no critical conflict
				textColour = TargetBlue.ToCOLORREF();

				// Orange if observer
				if (!screen->GetPlugIn()->ControllerMyself().IsController()) {
					if (position.m_Longitude > -70 && position.m_Longitude < -5)
						textColour = TargetOrange.ToCOLORREF();
					if (position.m_Latitude < 80 && position.m_Longitude < -35)
						textColour = TargetOrange.ToCOLORREF();
				}
			}
			else {
				// No conflict or only warning, tag orange
				textColour = TargetOrange.ToCOLORREF();
			}
		}

		// Voice position report aircraft: green while nobody tracks them, flashing white when a report is overdue
		if (voiceGreen) textColour = VoiceGreen.ToCOLORREF();
		if (voiceOverdue && twoSecT >= 1.1) textColour = TextWhite.ToCOLORREF();

		// Pick font for callsign
		FontSelector::SelectATCFont(16, dc);
		dc->SetTextColor(textColour);
		dc->SetTextAlign(TA_LEFT);
		string text;

		// Offsets
		int offsetX = 2;
		int offsetY = 0;

		// Callsign handoff initiated
		if (string(acFP.GetHandoffTargetControllerCallsign()).length() != 0) {
			if (acFP.GetTrackingControllerIsMe())				
				dc->SetTextColor(TextWhite.ToCOLORREF());
		}

		// Draw purple callsign if not cleared yet and 15 minutes out or already in airspace
		if (!fp.IsCleared && acFP.GetSectorEntryMinutes() < 15 && acFP.GetSectorEntryMinutes() > -1) {
			dc->SetTextColor(NoClearance.ToCOLORREF());
		}

		// Callsign
		text = csText;
		dc->TextOutA(tagRect.left + 1, tagRect.top, text.c_str());
		// Red star: natTrak reminder was sent to the pilot
		if (fp.NtSent) {
			COLORREF oldColour = dc->SetTextColor(RGB(255, 0, 0));
			dc->TextOutA(tagRect.left + 1 + dc->GetTextExtent(csText.c_str()).cx, tagRect.top, "*");
			dc->SetTextColor(oldColour);
		}
		offsetY += 15;

		// Orange if observer
		if (!screen->GetPlugIn()->ControllerMyself().IsController()) {
			if (position.m_Longitude > -70 && position.m_Longitude < -5)
				textColour = TargetOrange.ToCOLORREF();
			if (position.m_Latitude < 80 && position.m_Longitude < -35)
				textColour = TargetOrange.ToCOLORREF();
		}

		// Conflict
		if (status->ConflictStatus == CConflictStatus::CRITICAL) { // Deselect white
			// Critical conflict status, so turn tag red
			textColour = CriticalRed.ToCOLORREF();
		}

		// Handoff
		if (isHandoffToMe) {
			textColour = TextWhite.ToCOLORREF();
		}		

		FontSelector::SelectMonoFont(12, dc);
		dc->SetTextColor(textColour);
		int actualFl = target->GetPosition().GetFlightLevel() / 100;
		text = to_string(actualFl);
		// A cleared level that differs from where the aircraft is (e.g. a CPDLC climb): show it too, 390^400 climbing, 400v380 descending
		int clearedFl = fp.IsValid ? atoi(fp.FlightLevel.c_str()) : 0;
		if (fp.IsValid && fp.IsCleared && clearedFl >= 10 && abs(clearedFl - actualFl) >= 2)
			text += string(clearedFl > actualFl ? "^" : "v") + to_string(clearedFl);
		dc->TextOutA(tagRect.left, tagRect.top + offsetY, text.c_str());
		int levelWidth = (int)dc->GetTextExtent(text.c_str()).cx;
		// A level the pilot asked for by CPDLC and nobody has answered yet: shown after the level, e.g. "350 ?370", flashing slowly yellow/white
		// (the same slow 2.2 s cycle as the other flashing tags) so it is noticed
		COLORREF requestColour = twoSecT >= 1.1 ? RGB(255, 255, 255) : RGB(255, 255, 0);
		if (fp.ReqLevel >= 10 && fp.ReqLevel != actualFl && fp.ReqLevel != clearedFl) {
			string req = "?" + to_string(fp.ReqLevel);
			COLORREF oldColour = dc->SetTextColor(requestColour);
			dc->TextOutA(tagRect.left + levelWidth + 4, tagRect.top + offsetY, req.c_str());
			dc->SetTextColor(oldColour);
			levelWidth += 4 + (int)dc->GetTextExtent(req.c_str()).cx;
		}
		offsetX += max(50, levelWidth + 8);

		// Speed: once a controller is tracking the aircraft and a Mach number has been entered, show the assigned Mach (M84);
		// otherwise show the ground speed in knots (N485)
		int gs = target->GetPosition().GetReportedGS();
		text = "N" + to_string(gs);
		bool isTrackedByAnyone = acFP.GetTrackingControllerIsMe() || string(acFP.GetTrackingControllerCallsign()) != "";
		if (fp.IsValid && isTrackedByAnyone && !fp.Mach.empty() && isdigit((unsigned char)fp.Mach[0]) && atoi(fp.Mach.c_str()) > 0) {
			text = "M" + to_string(atoi(fp.Mach.c_str()));   // M79 / M81, as on the original radar
		}

		dc->TextOutA(tagRect.left + offsetX, tagRect.top + offsetY, text.c_str());
		// A Mach number the pilot asked for by CPDLC and nobody has answered yet: "?M85" after the speed, flashing like the level request
		if (fp.ReqMach >= 50 && fp.ReqMach <= 99 && fp.ReqMach != atoi(fp.Mach.c_str())) {
			int speedWidth = (int)dc->GetTextExtent(text.c_str()).cx;
			string reqM = "?M" + to_string(fp.ReqMach);
			COLORREF oldColour = dc->SetTextColor(requestColour);
			dc->TextOutA(tagRect.left + offsetX + speedWidth + 4, tagRect.top + offsetY, reqM.c_str());
			dc->SetTextColor(oldColour);
		}
		offsetX = 2;

		// Handoff initiated
		if (isHandoffToMe) {
			offsetY += 15;
			text = "H/O";
			dc->TextOutA(tagRect.right - dc->GetTextExtent("H/O").cx - 12, tagRect.top + offsetY, text.c_str());
			offsetY += 15;
		}
		else {
			offsetY += 30;
		}

		// Are they equipped?
		if (!fp.IsEquipped) {
			// Offset
			offsetY -= 15;
			text = "*";
			dc->TextOutA(tagRect.left + offsetX, tagRect.top + offsetY, text.c_str());
			offsetY += 13;
		}

		if (tagPosition->first == true) {
			// Aircraft type
			text = acFP.GetFlightPlanData().GetAircraftFPType();
			dc->TextOutA(tagRect.left + offsetX, tagRect.top + offsetY, text.c_str());
			offsetX += 50;

			// Destination
			text = acFP.GetFlightPlanData().GetDestination();
			dc->TextOutA(tagRect.left + offsetX, tagRect.top + offsetY, text.c_str());

			tagRect.bottom += 25;
		}

		// Scratchpad note under the tag
		if (!scratchNote.empty()) {
			dc->SetTextColor(textColour);
			dc->TextOutA(tagRect.left + 2, tagRect.bottom + 1, scratchNote.c_str());
		}

		// Draw box if they are the asel
		if (acFP.GetCallsign() == asel) {
			// Draw purple box if not cleared yet and 15 minutes out or already in airspace
			if (!fp.IsCleared && (acFP.GetSectorEntryMinutes() < 15 && acFP.GetSectorEntryMinutes() > -1)) {
				dc->Draw3dRect(tagRect, NoClearance.ToCOLORREF(), NoClearance.ToCOLORREF());
			} else {
				dc->Draw3dRect(tagRect, textColour, textColour);
			}	
		}
				
		// Contact Me sent from the FDD: yellow outline round the tag, red after 20 minutes if nobody is tracking the aircraft.
		// Same rule as the FDD strip: gone once someone tracks it, and after 4 hours.
		if (fp.IsValid && fp.ContactMeAt > 0) {
			double cmAgeMin = difftime(time(NULL), (time_t)fp.ContactMeAt) / 60.0;
			bool cmTracked = acFP.GetTrackingControllerIsMe() || string(acFP.GetTrackingControllerCallsign()) != "";
			if (cmAgeMin >= 0 && cmAgeMin <= 240 && !cmTracked) {
				COLORREF cmColour = cmAgeMin < 20.0 ? WarningYellow.ToCOLORREF() : CriticalRed.ToCOLORREF();
				CRect cmOuter(tagRect);
				cmOuter.InflateRect(2, 2);
				CRect cmInner(tagRect);
				cmInner.InflateRect(3, 3);
				dc->Draw3dRect(cmOuter, cmColour, cmColour);
				dc->Draw3dRect(cmInner, cmColour, cmColour);
			}
		}

		/// Tag line
		CSize txtExtent = dc->GetTextExtent(csTagText.c_str()); // Get callsign length

		// Pen
		CPen pen(PS_SOLID, 1, textColour);
		SolidBrush white(TextWhite);
		dc->SelectObject(pen);
		int tagMiddle = tagRect.left + ((tagRect.right - tagRect.left) / 2);

		// Dog leg
		if ((tagRect.left + txtExtent.cx + 5) < acPoint.x) {
			dc->MoveTo({ tagRect.left + txtExtent.cx + 2, tagRect.top + 8 });

			// Position
			if ((tagRect.right - (tagRect.right - acPoint.x)) > (tagRect.left + txtExtent.cx + 5)) {
				if ((tagRect.right - (tagRect.right - acPoint.x)) < tagRect.right + 5) {
					dc->LineTo({ tagRect.right - (tagRect.right - acPoint.x), tagRect.top + 8 });
					// Draw cleared dot TODO enhance this
					/*Rect temp(tagRect.right - (tagRect.right - acPoint.x), tagRect.top + 8, 
						tagRect.right - (tagRect.right - acPoint.x) + 1, tagRect.top + 9);
					if (!fp.IsCleared && !(acFP.GetSectorExitMinutes() > 15 || acFP.GetSectorExitMinutes() == -1))
						g->FillEllipse(&white, temp);*/
				}
				else {
					// Draw cleared dot TODO enhance this
					/*Rect temp(tagRect.right + 5, tagRect.top + 8,
						tagRect.right + 6, tagRect.top + 9);
					if (!fp.IsCleared && !(acFP.GetSectorExitMinutes() > 15 || acFP.GetSectorExitMinutes() == -1))
						g->FillEllipse(&white, temp);*/
					dc->LineTo({ tagRect.right + 5, tagRect.top + 8 });
				}
				dc->LineTo({ acPoint.x, acPoint.y });
			}
		}
		else { // Line to target
			dc->MoveTo({ tagRect.left - 2, tagRect.top + 8 });

			// Position
			if (tagRect.left - (tagRect.left - acPoint.x) - (txtExtent.cx + 2) > tagRect.left - 10) {
				dc->LineTo({ tagRect.left - (tagRect.left - acPoint.x) - (txtExtent.cx + 2), tagRect.top + 8 });
				// Draw cleared dot TODO enhance this
				/*Rect temp(tagRect.left - (tagRect.left - acPoint.x) - (txtExtent.cx + 2), tagRect.top + 8, 
					tagRect.left - (tagRect.left - acPoint.x) - (txtExtent.cx + 2) + 1, tagRect.top + 9);
				if (!fp.IsCleared && !(acFP.GetSectorExitMinutes() > 15 || acFP.GetSectorExitMinutes() == -1))
					g->FillEllipse(&white, temp);*/
			}
			else {
				// Draw cleared dot TODO enhance this
				/*Rect temp(tagRect.left - 10, tagRect.top + 8,
					tagRect.left - 9, tagRect.top + 9);
				if (!fp.IsCleared && !(acFP.GetSectorExitMinutes() > 15 || acFP.GetSectorExitMinutes() == -1))
					g->FillEllipse(&white, temp);*/
				dc->LineTo({ tagRect.left - 10, tagRect.top + 8 });
			}
			dc->LineTo(acPoint);
		}

		// Create screen object for tag
		screen->AddScreenObject(SCREEN_TAG, acFP.GetCallsign(), tagRect, true, (string(acFP.GetPilotName()) + " - " + string(acFP.GetFlightPlanData().GetRoute())).c_str());

		// Now create screen object for callsign
		CRect callsignRect(tagRect.left, tagRect.top, tagRect.left + dc->GetTextExtent(csTagText.c_str()).cx, tagRect.top + dc->GetTextExtent(csTagText.c_str()).cy);
		CallsignPoints[string(acFP.GetCallsign())] = { POINT{ callsignRect.CenterPoint().x, callsignRect.CenterPoint().y }, clock() };
		screen->AddScreenObject(SCREEN_TAG_CS, acFP.GetCallsign(), callsignRect, true, (string(acFP.GetPilotName()) + " - " + string(acFP.GetFlightPlanData().GetRoute())).c_str());

		// Restore context
		dc->RestoreDC(sDC);

		// Clean up
		DeleteObject(pen);

		// Compute render time and store it
		clock_t t = clock();
		double lastRenderTimeMs = (t - functionClock) / (CLOCKS_PER_SEC / 1000);

		// Log if the draw was slow (15 ms or more, once a minute per aircraft)
		if (ShouldLogSlowDraw(target->GetCallsign(), "TAG", lastRenderTimeMs)) {
			CLogger::Log(CLogType::WARN, "TAG render time was >= 15ms. Elapsed: " + to_string((int)round(lastRenderTimeMs)) + "ms (data " + to_string((int)round((dataDoneClock - functionClock) / (CLOCKS_PER_SEC / 1000))) + "ms, drawing " + to_string((int)round((clock() - dataDoneClock) / (CLOCKS_PER_SEC / 1000))) + "ms).", target->GetCallsign());
		}

		return { tagRect.left, tagRect.top };		
	}
	catch (exception &e) {
		// Log inside EuroScope
		screen->GetPlugIn()->DisplayUserMessage("vNAAATS", "Error", string(string(e.what())).c_str(), true, true, true, true, true);

		// Clogger
		CLogger::Log(CLogType::ERR, string(string(e.what())), "CAcTargets::RenderTag()");

		return { tagRect.left, tagRect.top };
	}
}

void CAcTargets::RenderCoordTagItem(CDC* dc, CRadarScreen* screen, string callsign, POINT tagPosition) {
	// Save context for later
	int sDC = dc->SaveDC();

	// Get flight plan
	CFlightPlan fp = screen->GetPlugIn()->FlightPlanSelect(callsign.c_str());

	// Box to draw
	CRect coordBox;

	// State
	int dialogState; // 0 = not tracked, 1 = tracked by me, 2 = tracked by someone else, 3 = handoff initiated

	// Get tracking status
	if (fp.GetTrackingControllerId() == "") { // If not being tracked
		dialogState = 0;
		coordBox = CRect(tagPosition.x, tagPosition.y, tagPosition.x + 75, tagPosition.y + 40);
	}
	else if (fp.GetTrackingControllerIsMe()) { // If being tracked by me
		dialogState = 1;
		coordBox = CRect(tagPosition.x, tagPosition.y, tagPosition.x + 75, tagPosition.y + 40);
	}
	else if (fp.GetTrackingControllerId() != "") { // If being tracked by someone else
		dialogState = 2;
		coordBox = CRect(tagPosition.x, tagPosition.y, tagPosition.x + 75, tagPosition.y + 23);
	}
	else if (fp.GetHandoffTargetControllerCallsign() == screen->GetPlugIn()->ControllerMyself().GetCallsign()) {
		dialogState = 3;
		coordBox = CRect(tagPosition.x, tagPosition.y, tagPosition.x + 75, tagPosition.y + 58);
	}
	
	// Fill rectangle
	dc->FillSolidRect(coordBox, ScreenBlue.ToCOLORREF());
	dc->Draw3dRect(coordBox, BevelDark.ToCOLORREF(), BevelLight.ToCOLORREF());
	InflateRect(coordBox, -1, -1);
	dc->Draw3dRect(coordBox, BevelDark.ToCOLORREF(), BevelLight.ToCOLORREF());

	// Draw buttons
	FontSelector::SelectMonoFont(12, dc);
	dc->SetTextColor(TextWhite.ToCOLORREF());
	
	// Check the state & draw buttons
	CRect textRect;
	switch (dialogState) {
		case 0:
			textRect = CRect(coordBox.left, coordBox.top + 2, coordBox.right, coordBox.top + dc->GetTextExtent("Track").cy + 2);
			if (ButtonStates.at("Track")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 5, "Track");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Track", textRect, true, "");

			textRect = CRect(coordBox.left, coordBox.top + 21, coordBox.right, coordBox.top + 21 + dc->GetTextExtent("Co-ord").cy + 2);
			if (ButtonStates.at("Co-ord")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 23, "Co-ord");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Co-ord", textRect, true, "");
			break;
		case 1:
			textRect = CRect(coordBox.left, coordBox.top + 2, coordBox.right, coordBox.top + dc->GetTextExtent("Release").cy + 2);
			if (ButtonStates.at("Release")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 5, "Release");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Release", textRect, true, "");			

			textRect = CRect(coordBox.left, coordBox.top + 21, coordBox.right, coordBox.top + 21 + dc->GetTextExtent("Co-ord").cy + 2);
			if (ButtonStates.at("Co-ord")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 23, "Co-ord");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Co-ord", textRect, true, "");
			break;
		case 2:
			textRect = CRect(coordBox.left, coordBox.top + 2, coordBox.right, coordBox.top + dc->GetTextExtent("Co-ord").cy + 2);
			if (ButtonStates.at("Co-ord")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 5, "Co-ord");			
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Co-ord", textRect, true, "");
			break;
		case 3:
			textRect = CRect(coordBox.left, coordBox.top + 2, coordBox.right, coordBox.top + dc->GetTextExtent("Accept").cy + 2);
			if (ButtonStates.at("Accept")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 5, "Accept");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Accept", textRect, true, "");

			textRect = CRect(coordBox.left, coordBox.top + 21, coordBox.right, coordBox.top + 21 + dc->GetTextExtent("Refuse").cy + 2);
			if (ButtonStates.at("Refuse")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 23, "Refuse");
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Refuse", textRect, true, "");

			textRect = CRect(coordBox.left, coordBox.top + 39, coordBox.right, coordBox.top + 39 + dc->GetTextExtent("Co-ord").cy + 2);
			if (ButtonStates.at("Co-ord")) {
				dc->FillSolidRect(coordBox, ButtonPressed.ToCOLORREF());
			}
			dc->TextOutA(coordBox.left + 4, coordBox.top + 41, "Co-ord");			
			screen->AddScreenObject(SCREEN_TAG_CS_BTN, "Co-ord", textRect, true, "");
	}

	// Restore context
	dc->RestoreDC(sDC);
}

void CAcTargets::RenderSelectionHalo(Graphics* g, CRadarScreen* screen, CRadarTarget* target) {
	// Brush
	SolidBrush white(TextWhite);

	POINT acPoint = screen->ConvertCoordFromPositionToPixel(target->GetPosition().GetPosition());

	// Anti aliasing
	g->SetSmoothingMode(SmoothingModeAntiAlias);

	// Draw halo
	Rect temp(acPoint.x - 50, acPoint.y - 50, 50 * 2, 50 * 2);
	Pen pen(&white, 1);
	g->DrawEllipse(&pen, temp);

	// Cleanup
}
