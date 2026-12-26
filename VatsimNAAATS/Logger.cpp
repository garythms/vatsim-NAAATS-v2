#include "pch.h"
#include "Logger.h"
#include "DataHandler.h"
#include <json.hpp>
#include <mutex>
#include <atomic>
#include <WinInet.h>
#include <psapi.h>
#include <tlhelp32.h>
#include <process.h>
#pragma comment(lib,"WinInet.Lib")
#pragma comment(lib,"psapi.lib")

string CLogger::logFilePath = "";
bool CLogger::initialised = false;
bool CLogger::initialisedAc = false;
string CLogger::RemoteUrl = "";
int CLogger::RemoteMode = 1;
volatile long CLogger::RemoteDetail = 0;
static std::mutex remoteLogLock;
static std::vector<string> remoteLines;       // waiting to be sent
static std::vector<string> remotePrevLines;   // tail of the previous session's log (sent once)
static std::atomic<bool> remoteBusy(false);
static clock_t remoteLastFlush = 0;

// Keys and codes never leave the computer
string CLogger::Redact(string text) {
	static const char* names[] = { "code=", "key=", "logon=", "password=", "token=" };
	for (const char* n : names) {
		size_t pos = 0, len = strlen(n);
		while ((pos = text.find(n, pos)) != string::npos) {
			size_t start = pos + len, end = start;
			while (end < text.size() && text[end] != '&' && text[end] != ' ' && text[end] != '\n' && text[end] != '\r' && text[end] != '"') end++;
			text.replace(start, end - start, "***");
			pos = start + 3;
		}
	}
	return text;
}

void CLogger::QueueRemote(CLogType type, const string& line) {
	if (RemoteMode <= 0) return;
	if (type == CLogType::NORM && RemoteMode < 2 && !RemoteDetail) return;   // detail only when asked for
	try {
		string clean = Redact(line);
		std::lock_guard<std::mutex> lock(remoteLogLock);
		remoteLines.push_back(clean);
		if (remoteLines.size() > 800) remoteLines.erase(remoteLines.begin(), remoteLines.begin() + 200);   // never grow without limit
	}
	catch (...) {}
}

void CLogger::Log(CLogType type, string text, string invokedBy) {
	// Format invokedBy if not an empty string
	string by = invokedBy != "" ? "[" + invokedBy + "] " : "";
	QueueRemote(type, GeneratePrefix(type) + by + text);

	if (DEBUG_MODE) {
		// Prefix
		string prefix = GeneratePrefix(type);
		invokedBy = by;

		// Open, write then close
		ofstream log;
		if (!initialised) { // Overwrite first time
			log.open(logFilePath.c_str());
			initialised = true;
		}
		else { // Append thereafter
			log.open(logFilePath.c_str(), std::ios_base::app | std::ios_base::out);
		}
		log << prefix.c_str() << invokedBy << text.c_str() << "\n";
		log.close();
	}
}

// ---- Crash catcher ----
// Everything here avoids the heap and locks: it runs while the process is dying.
static char crashLogPath[MAX_PATH] = "";
static char stepText[128] = "";
static volatile DWORD stepTid = 0, stepTick = 0;
static volatile LONG crashLines = 0;
volatile long CLogger::WebRequests = 0;
static char resourceText[260] = "";        // the latest resource sample, written into a crash line
static PVOID vehHandle = nullptr;
static LPTOP_LEVEL_EXCEPTION_FILTER previousFilter = nullptr;

void CLogger::Step(const char* what, const char* detail) {
	stepTid = GetCurrentThreadId();
	stepTick = GetTickCount();
	if (detail) _snprintf_s(stepText, sizeof(stepText), _TRUNCATE, "%s %s", what, detail);
	else _snprintf_s(stepText, sizeof(stepText), _TRUNCATE, "%s", what);
}

static void CrashWrite(const char* text) {
	if (!crashLogPath[0]) return;
	HANDLE h = CreateFileA(crashLogPath, FILE_APPEND_DATA, FILE_SHARE_READ | FILE_SHARE_WRITE, NULL, OPEN_ALWAYS, FILE_ATTRIBUTE_NORMAL, NULL);
	if (h == INVALID_HANDLE_VALUE) return;
	DWORD written = 0;
	WriteFile(h, text, (DWORD)strlen(text), &written, NULL);
	CloseHandle(h);
}

// "module.dll+0x1A2B" for an address, or the bare address when it belongs to no module
static void CrashAddress(const void* addr, char* out, size_t n) {
	HMODULE mod = NULL;
	if (GetModuleHandleExA(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS | GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT, (LPCSTR)addr, &mod) && mod) {
		char path[MAX_PATH] = "?";
		GetModuleFileNameA(mod, path, MAX_PATH);
		const char* base = strrchr(path, '\\');
		_snprintf_s(out, n, _TRUNCATE, "%s+0x%lX", base ? base + 1 : path, (unsigned long)((const char*)addr - (const char*)mod));
	}
	else _snprintf_s(out, n, _TRUNCATE, "0x%p (no module)", addr);
}

static bool IsFatalCode(DWORD c) {
	return c == EXCEPTION_ACCESS_VIOLATION || c == EXCEPTION_IN_PAGE_ERROR || c == EXCEPTION_ILLEGAL_INSTRUCTION || c == EXCEPTION_STACK_OVERFLOW
		|| c == EXCEPTION_INT_DIVIDE_BY_ZERO || c == EXCEPTION_PRIV_INSTRUCTION || c == EXCEPTION_ARRAY_BOUNDS_EXCEEDED || c == EXCEPTION_DATATYPE_MISALIGNMENT
		|| c == 0xC0000374 /* heap corrupted */ || c == 0xC0000409 /* stack buffer overrun */ || c == 0xC0000005 || c == 0xC000001D;
}

static void CrashReport(EXCEPTION_POINTERS* ep, const char* how) {
	if (!ep || !ep->ExceptionRecord) return;
	if (InterlockedIncrement(&crashLines) > 12) return;   // never fill the log
	EXCEPTION_RECORD* r = ep->ExceptionRecord;
	SYSTEMTIME t; GetSystemTime(&t);
	char where[200]; CrashAddress(r->ExceptionAddress, where, sizeof(where));
	char line[1200];
	int len = 0;
	_snprintf_s(line, sizeof(line), _TRUNCATE, "[EXC %02d:%02d:%02d.%03d] [CrashCatcher] %s: code 0x%08lX at %s, thread %lu", t.wHour, t.wMinute, t.wSecond, t.wMilliseconds, how, (unsigned long)r->ExceptionCode, where, (unsigned long)GetCurrentThreadId());
	len = (int)strlen(line);
	if (r->ExceptionCode == EXCEPTION_ACCESS_VIOLATION && r->NumberParameters >= 2) {
		const char* op = r->ExceptionInformation[0] == 0 ? "reading" : r->ExceptionInformation[0] == 1 ? "writing" : "executing";
		_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, ", %s address 0x%p", op, (void*)r->ExceptionInformation[1]);
		len = (int)strlen(line);
	}
	_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, ", last step \"%s\" (thread %lu, %lu ms ago)", stepText, (unsigned long)stepTid, (unsigned long)(GetTickCount() - stepTick));
	len = (int)strlen(line);
	_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, ", resources then: %s", resourceText[0] ? resourceText : "not sampled yet");
	len = (int)strlen(line);
	// The call stack, as far as Windows can walk it
	void* frames[14];
	USHORT n = CaptureStackBackTrace(0, 14, frames, NULL);
	_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, ", stack:");
	len = (int)strlen(line);
	for (USHORT i = 0; i < n && len < (int)sizeof(line) - 80; i++) {
		char a[120]; CrashAddress(frames[i], a, sizeof(a));
		_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, " %s", a);
		len = (int)strlen(line);
	}
	_snprintf_s(line + len, sizeof(line) - len, _TRUNCATE, "\n");
	len = (int)strlen(line);
	CrashWrite(line);
}

// Sees the error first, before any handler that might swallow it: fatal kinds only, then lets the system carry on as before
static LONG CALLBACK CrashVectoredHandler(EXCEPTION_POINTERS* ep) {
	if (ep && ep->ExceptionRecord && IsFatalCode(ep->ExceptionRecord->ExceptionCode)) CrashReport(ep, "error raised");
	return EXCEPTION_CONTINUE_SEARCH;
}

static LONG WINAPI CrashUnhandledFilter(EXCEPTION_POINTERS* ep) {
	CrashReport(ep, "UNHANDLED error, EuroScope is closing");
	return previousFilter ? previousFilter(ep) : EXCEPTION_CONTINUE_SEARCH;
}

void CLogger::InstallCrashCatcher() {
	try {
		if (logFilePath.empty() || vehHandle) return;
		strncpy_s(crashLogPath, sizeof(crashLogPath), logFilePath.c_str(), _TRUNCATE);
		vehHandle = AddVectoredExceptionHandler(1, CrashVectoredHandler);
		previousFilter = SetUnhandledExceptionFilter(CrashUnhandledFilter);
		Log(CLogType::NORM, "Crash catcher on.", "CLogger");
	}
	catch (...) {}
}

void CLogger::DebugLog(CRadarScreen* screen, string text) {
	screen->GetPlugIn()->DisplayUserMessage("vNAAATS", "Log", text.c_str(), true, true, true, true, true);
}

void CLogger::LogAircraftDebugInfo(string text) // Debug logger for some raw AC data
{
	// Open, write then close
	ofstream log;
	if (!initialisedAc) { // Overwrite first time
		log.open(CUtils::DllPath + "\\raw_ac_data.txt");
		initialisedAc = true;
	}
	else { // Append thereafter
		log.open(CUtils::DllPath + "\\raw_ac_data.txt", std::ios_base::app | std::ios_base::out);
	}
	log << text.c_str() << "\n";
	log.close();
}

void CLogger::InstantiateLogFile() {
	// Instantiate file path
	logFilePath = CUtils::DllPath + "\\vNAAATS.log";

	// Keep the end of the last session's log (it is about to be overwritten): after a crash it shows what happened last
	try {
		ifstream old(logFilePath.c_str());
		vector<string> tail;
		string ln;
		while (getline(old, ln)) {
			tail.push_back(Redact(ln));
			if (tail.size() > 80) tail.erase(tail.begin());
		}
		std::lock_guard<std::mutex> lock(remoteLogLock);
		remotePrevLines = tail;
	}
	catch (...) {}

	// Get system memory size in MB
	uint64_t memKB;
	GetPhysicallyInstalledSystemMemory(&memKB);
	long installedMemoryMB = memKB / 1000;
	
	// Build output
	string output;
	output += "***** LOG INITIALISED FOR vNAAATS VERSION ";
	output += PLUGIN_VERSION;
	output += " *****\n";
	output += "COPYRIGHT ";
	output += PLUGIN_COPYRIGHT;
	output += "\nRAM (MB): ";
	output += to_string(installedMemoryMB);
	output += "\nAlpha?:";
	output += IS_ALPHA ? " TRUE" : " FALSE";
	output += "\n----------------------------------";

	// Write
	Log(CLogType::INIT, output);
	InstallCrashCatcher();
}

string CLogger::GeneratePrefix(CLogType type) {
	// This will store the prefix
	string prefix = "[";

	// Date string (incl. milliseconds)
	SYSTEMTIME t;
	GetSystemTime(&t);
	string strTime;
	strTime += CUtils::PadWithZeros(2, t.wHour);
	strTime += ":";
	strTime += CUtils::PadWithZeros(2, t.wMinute);
	strTime += ":";
	strTime += CUtils::PadWithZeros(2, t.wSecond);
	strTime += ".";
	strTime += to_string(t.wMilliseconds);

	// Begin
	switch (type) {
	case CLogType::INIT:
		prefix += "INIT ";
		break;
	case CLogType::NORM:
		prefix += "LOG ";
		break;
	case CLogType::WARN:
		prefix += "WARN ";
		break;
	case CLogType::ERR:
		prefix += "ERR ";
		break;
	case CLogType::EXC:
		prefix += "EXC ";
		break;
	}

	// Append date/time and closing bracket
	prefix += strTime;
	prefix += "] ";

	// Return the prefix
	return prefix;
}

// ---- Admin log sender: batches lines and POSTs them from a background thread (never blocks the radar)
static bool PostLines(const string& url, const vector<string>& lines, bool prev, bool& detail) {
	nlohmann::json body;
	body["lines"] = nlohmann::json::array();
	for (auto& l : lines) body["lines"].push_back(l);
	if (prev) body["prev"] = true;
	string payload = body.dump(-1, ' ', false, nlohmann::json::error_handler_t::replace);

	URL_COMPONENTSA uc = { 0 };
	char host[256] = { 0 }, path[2048] = { 0 };
	uc.dwStructSize = sizeof(uc);
	uc.lpszHostName = host; uc.dwHostNameLength = sizeof(host);
	uc.lpszUrlPath = path; uc.dwUrlPathLength = sizeof(path);
	if (!InternetCrackUrlA(url.c_str(), 0, 0, &uc)) return false;
	bool https = uc.nScheme == INTERNET_SCHEME_HTTPS;

	HINTERNET net = InternetOpenA("vNAAATS", INTERNET_OPEN_TYPE_PRECONFIG, NULL, NULL, 0);
	if (!net) return false;
	DWORD timeout = 6000;
	InternetSetOptionA(net, INTERNET_OPTION_CONNECT_TIMEOUT, &timeout, sizeof(timeout));
	InternetSetOptionA(net, INTERNET_OPTION_SEND_TIMEOUT, &timeout, sizeof(timeout));
	InternetSetOptionA(net, INTERNET_OPTION_RECEIVE_TIMEOUT, &timeout, sizeof(timeout));
	bool ok = false;
	HINTERNET con = InternetConnectA(net, host, uc.nPort, NULL, NULL, INTERNET_SERVICE_HTTP, 0, 0);
	if (con) {
		DWORD flags = INTERNET_FLAG_RELOAD | INTERNET_FLAG_NO_CACHE_WRITE | (https ? INTERNET_FLAG_SECURE : 0);
		HINTERNET req = HttpOpenRequestA(con, "POST", path, NULL, NULL, NULL, flags, 0);
		if (req) {
			const char* hdr = "Content-Type: application/json\r\n";
			if (HttpSendRequestA(req, hdr, (DWORD)strlen(hdr), (LPVOID)payload.c_str(), (DWORD)payload.size())) {
				DWORD status = 0, sz = sizeof(status);
				HttpQueryInfoA(req, HTTP_QUERY_STATUS_CODE | HTTP_QUERY_FLAG_NUMBER, &status, &sz, NULL);
				char buf[512];
				DWORD got = 0;
				string resp;
				while (resp.size() < 2048 && InternetReadFile(req, buf, sizeof(buf), &got) && got > 0) resp.append(buf, got);
				ok = status == 200;
				if (ok) detail = resp.find("\"detail\": true") != string::npos || resp.find("\"detail\":true") != string::npos;
			}
			InternetCloseHandle(req);
		}
		InternetCloseHandle(con);
	}
	InternetCloseHandle(net);
	return ok;
}

void CLogger::FlushRemoteThread(void* args) {
	try {
		string url = RemoteUrl;
		vector<string> prev, lines;
		{
			std::lock_guard<std::mutex> lock(remoteLogLock);
			prev.swap(remotePrevLines);
			size_t bytes = 0, n = 0;
			while (n < remoteLines.size() && n < 150 && bytes < 12000) bytes += remoteLines[n++].size() + 8;
			lines.assign(remoteLines.begin(), remoteLines.begin() + n);
			remoteLines.erase(remoteLines.begin(), remoteLines.begin() + n);
		}
		bool detail = RemoteDetail != 0;
		if (!url.empty()) {
			// url already holds ?code=KEY; add who we are and which version
			string full = url + "&me=" + CDataHandler::UrlEncode(CDataHandler::ControllerCallsign) + "&v=" + PLUGIN_VERSION;
			if (!prev.empty()) {
				vector<string> chunk(prev.begin() + (prev.size() > 60 ? prev.size() - 60 : 0), prev.end());
				chunk.insert(chunk.begin(), "[INIT] ----- end of the previous session's log (before this start) -----");
				PostLines(full, chunk, true, detail);
			}
			if (!lines.empty()) PostLines(full, lines, false, detail);   // a failed send drops the lines: the file log still has them
			else { vector<string> none; PostLines(full, none, false, detail); }   // keeps "full detail" in step with the admin's switch
			InterlockedExchange(&RemoteDetail, detail ? 1 : 0);
		}
	}
	catch (...) {}
	remoteBusy = false;
}

// Memory, handles, graphics objects and threads of this process (EuroScope): sampled every minute, logged every 5 minutes.
// A number that climbs until EuroScope dies would show a leak; the latest sample is also written into any crash line.
void CLogger::ResourceCheck() {
	static clock_t lastSample = 0, lastLogged = 0;
	clock_t now = clock();
	if (lastSample != 0 && (double)(now - lastSample) / (double)CLOCKS_PER_SEC < 60.0) return;
	lastSample = now;
	try {
		HANDLE me = GetCurrentProcess();
		PROCESS_MEMORY_COUNTERS pmc; memset(&pmc, 0, sizeof(pmc)); pmc.cb = sizeof(pmc);
		GetProcessMemoryInfo(me, &pmc, sizeof(pmc));
		DWORD handles = 0; GetProcessHandleCount(me, &handles);
		DWORD gdi = GetGuiResources(me, GR_GDIOBJECTS), user = GetGuiResources(me, GR_USEROBJECTS);
		int threads = 0;
		HANDLE snap = CreateToolhelp32Snapshot(TH32CS_SNAPTHREAD, 0);
		if (snap != INVALID_HANDLE_VALUE) {
			THREADENTRY32 te; te.dwSize = sizeof(te);
			DWORD pid = GetCurrentProcessId();
			if (Thread32First(snap, &te)) do { if (te.th32OwnerProcessID == pid) threads++; } while (Thread32Next(snap, &te));
			CloseHandle(snap);
		}
		_snprintf_s(resourceText, sizeof(resourceText), _TRUNCATE, "memory %lu MB (peak %lu MB), handles %lu, GDI objects %lu, USER objects %lu, threads %d, web requests %ld",
			(unsigned long)(pmc.WorkingSetSize / 1048576), (unsigned long)(pmc.PeakWorkingSetSize / 1048576), (unsigned long)handles, (unsigned long)gdi, (unsigned long)user, threads, WebRequests);
		if (lastLogged == 0 || (double)(now - lastLogged) / (double)CLOCKS_PER_SEC >= 300.0) {
			lastLogged = now;
			// A warning, so that it reaches the admin log in the default mode
			Log(CLogType::WARN, string("EuroScope resources: ") + resourceText, "Resources");
		}
	}
	catch (...) {}
}

void CLogger::MaybeFlushRemote() {
	ResourceCheck();
	if (RemoteMode <= 0 || RemoteUrl.empty() || remoteBusy) return;
	if ((double)(clock() - remoteLastFlush) / (double)CLOCKS_PER_SEC < 5.0) return;
	remoteLastFlush = clock();
	remoteBusy = true;
	_beginthread(CLogger::FlushRemoteThread, 0, nullptr);
}
