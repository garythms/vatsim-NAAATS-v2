#pragma once
#include "EuroScopePlugIn.h"
#include <string>
#include <vector>
#include <iostream>
#include <fstream>
#include <windows.h>
#include "Utils.h"

using namespace std;
using namespace EuroScopePlugIn;

class CLogger
{
	public:
		// Web requests made by the plugin since EuroScope started (written next to the handle count in the resource line, to show whether handles grow with requests)
		static volatile long WebRequests;
		// Log a message
		static void Log(CLogType type, string text, string invokedBy = "");

		// Log to chat
		static void DebugLog(CRadarScreen* screen, string text);

		static void LogAircraftDebugInfo(string text);

		// Generate the log file
		static void InstantiateLogFile();

		// Crash catcher: when EuroScope dies from an error nobody caught, write where it happened (error code, address, module,
		// the last step the plugin recorded) at the end of vNAAATS.log. The next start sends that to the server with the rest of the tail.
		static void InstallCrashCatcher();
		// Remember what the plugin is doing now (cheap, no lock). A string literal for what, optional detail such as a callsign.
		static void Step(const char* what, const char* detail = nullptr);

		// Admin log: a copy of the log lines is sent to the vNAAATS server (see vnaaats.cfg: remotelog=0/1/2)
		static string RemoteUrl;                  // full POST address incl. ?code=KEY, empty = not sending
		static int RemoteMode;                    // 0 off, 1 warnings and errors only (default), 2 everything
		static volatile long RemoteDetail;        // the admin asked for full detail from this controller
		static void ResourceCheck();              // call often (draw thread): samples EuroScope's memory, handles, graphics objects and threads
		static void MaybeFlushRemote();           // call often (draw thread); starts a background send when due
		static void FlushRemoteThread(void* args);
		
	private:
		// The file to log to
		static string logFilePath;
		
		// Get log prefix (ID + date and time)
		static string GeneratePrefix(CLogType type);

		// To append lines after initialisation instead of overwriting
		static bool initialised;
		static bool initialisedAc;

		static void QueueRemote(CLogType type, const string& line);
		static string Redact(string text);
};

