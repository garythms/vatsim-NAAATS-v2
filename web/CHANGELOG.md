# Flight data display changelog

Version shown in the header (`src/config.json`). Bump it whenever the display changes.

## 2.19.22 - 2027-01-02
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.

## 2.19.21 - 2027-01-02
- The FDD text is now in Consolas in all three display modes (Realistic, Dark, Modern), for tidy columns in the strips, logs and coordinates. Computers without Consolas use Lucida Console or DejaVu Sans Mono.
- Auto RCL and Auto Contact Me now wait 60 seconds after a position is opened (was 10) before the start-up question and the first round. Server deploy needed.
- Plugin: conflict alerts for pairs where both aircraft are equipped now use 15 NM lateral and longitudinal (it was 19 NM lateral, 14 or 17 NM longitudinal). A gap of 17 NM or less is a warning, below 15 NM critical. Plugin update needed.

## 2.19.20 - 2027-01-01
- Radio: the talker box, Last RX, F3 and Auto RCL hold can now also be fed from a controller client's own voice, as well as TrackAudio. Only callsigns and the frequency are passed on; nothing is recorded. Server deploy needed.
- Pilot chat on the strip: when a pilot messages you in vatSys, the strip flashes with a chat badge and the header shows a Pilot chat button. The panel keeps the whole conversation with each pilot for 3 days (including Auto RCL and Contact Me messages), with one-tap replies (Roger, Negative, Standby, Contact me) and a box for your own wording. Needs the vatSys bridge; with EuroScope only the messages you send are listed.

## 2.19.19 - 2026-12-31
- Website: a Support page that explains what the servers cost to run and how to donate towards them. Donations are voluntary and nothing changes for anyone who does not give.

## 2.19.18 - 2026-12-28
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.
- Plugin: Behind the scenes: groundwork for testing. Nothing changes for controllers.

## 2.19.17 - 2026-12-28
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.

## 2.19.16 - 2026-12-28
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.

## 2.19.15 - 2026-12-28
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.

## 2.19.14 - 2026-12-28
- Behind the scenes: more groundwork for the same future display feature. Nothing changes for controllers yet.

## 2.19.13 - 2026-12-28
- Behind the scenes: groundwork for a future display feature, and the admin view no longer shows the app's update-required screens. Nothing changes for controllers yet.

## 2.19.12 - 2026-12-28
- Auto RCL and Contact Me typing now stay out of your way: before it starts typing into EuroScope it waits until the mouse and keyboard have been still for about 2.5 seconds. If you touch either (or someone starts talking on the frequency) part-way through, it stops before sending that message, waits until you are still again, and types that message again from the start, so nothing is sent twice or garbled. It gives up on a message after 90 seconds of you still using the mouse or keyboard, and the usual retry follows.
- The FDD header shows what it is doing: "Paused: waiting for you to stop using the mouse and keyboard (12 s)" or "Sending to EuroScope 3 of 8 (12 s): please leave the mouse and keyboard".
- Plugin 2.9.23 does the waiting and pausing (update the DLL); the FDD banner and server part work with the current plugin but only show something once the new one is in use.

## 2.19.11 - 2026-12-28
- CPDLC: a pilot's plain level request ("REQUEST CLIMB TO FL360", "REQUEST DESCENT TO FL340") now has an Approve button that sends CLIMB TO AND MAINTAIN / DESCEND TO AND MAINTAIN that level in reply, with WILCO or UNABLE expected, in one click. Requests with a condition (AT a fix, WHEN ...) keep the usual buttons.
- CPDLC: a Mach request from a pilot ("REQUEST M.84", "REQUEST MACH .82") is now recognised too and sent to the plugin as the requested Mach, until someone answers it or that Mach is assigned.
- Plugin: a CPDLC level or Mach request nobody has answered now flashes slowly on the radar tag (yellow and white, on the same slow cycle as the other flashing tags): "?370" after the level as before, and a new "?M85" after the speed. It stops when the request is answered. Needs plugin 2.9.22 (the update check offers it); older plugins ignore the new field.


## 2.19.10 - 2026-12-28
- Auto Contact Me now goes out only in the first round of a session (to the aircraft already in your airspace, after your Yes on the start-up box). It no longer repeats every 10 minutes for aircraft that arrive later.
- New in Settings > Auto RCL: "Contact Me at the entry point", off by default. When switched on, each aircraft that enters your airspace and is not tracked yet gets one Contact Me as it reaches the entry point. It works while Auto RCL is on, and Stop cancels any still waiting.
- Auto RCL no longer sends a clearance reminder to flights that never enter the North Atlantic (New York, Caribbean and Bermuda flights, for example): a flight is reminded only if its route has a fix in the Gander or Shanwick area, or it is on a NAT track. A route that cannot be read at all still gets the reminder.

## 2.19.9 - 2026-12-27
- FDD for Windows: the new installer is published as soon as the Windows build passes, instead of waiting for the Mac build. FDD for Mac is added to the same download when its build finishes.

## 2.19.8 - 2026-12-27
- FDD for Windows: the start-up checks (sector pack, plugin version, access key, TrackAudio for Oceanic) now run at the same time, each is given 8-10 seconds at most, and how long each took is written to startup-timings.log in the app's log folder. A slow connection, or a slow lookup under Wine, can no longer add up to minutes before the display is ready. Needs the new FDD for Windows build.
- FDD for Mac: a native Mac version of the app (unsigned: Open Anyway in System Settings > Privacy & Security the first time). The same checks and updates, starting EuroScope through Wine, CrossOver or Whisky. TrackAudio for Oceanic is a Windows installer, so it is not asked for on a Mac, and the app calls itself FDD for Mac.

## 2.19.7 - 2026-12-27
- FDD for Windows: a sector pack or plugin update that turns up while EuroScope is running no longer covers the display in the middle of a control session (it could not be installed then anyway). A small "Update waiting" note shows instead, and the update is asked for again once EuroScope is closed.

## 2.19.6 - 2026-12-27
- Routes (flight strips, the flight plan window, the track list and the position report window) are now always written left to right in the order they are flown, eastbound or westbound, instead of westbound flights being turned round. The flight plan window shows an EASTBOUND or WESTBOUND badge next to the callsign.

## 2.19.5 - 2026-12-27
- Fixed the Last RX list: pressing Call back threw an error that stopped every later screen update, so the display looked frozen (and stayed that way, as the flag is remembered). Fixed.
- Auto RCL: no reminder for a flight between 53W and 15W below 43N (OTA620 on its way to New York was sent one).
- Plugin: Auto RCL: every reminder that is due is now handed to EuroScope together and typed in one quick run (plugin 2.9.21), like Contact Me, so the RCL alert is no longer slow.
- Auto contact me: a controller who signed on less than 5 minutes ago asks the pilot to wait 1-2 minutes (the EuroScope message and the telex).
- Auto contact me: aircraft that only skim a corner of the airspace and leave within about a minute on their heading are no longer sent a message.

## 2.19.4 - 2026-12-26
- Neighbours: NAT (the combined Gander and Shanwick position), CZQO and EGGX are in the row too.

## 2.19.3 - 2026-12-26
- Plugin: fixed EuroScope slowly using up Windows handles (about one per web request, 60 a minute while connected). The plugin now keeps one internet session and closes every request itself. The log line now shows how many web requests were made next to the handle count.

## 2.19.2 - 2026-12-26
- Neighbours: a row of bubbles at the top of the right-hand column shows which neighbouring controllers are online (New York, Santa Maria, Reykjavik, Scottish, Shannon, Gander Domestic, Moncton, Montreal, Brest, Edmonton, Nuuk). Online ones are green and come first, offline ones are grey, and the row scrolls. New York, Santa Maria and Reykjavik have a thicker outline. A chime and a flash tell you when one comes online. When VACS is connected and the controller is on VACS, click the bubble to ring them; it flashes yellow when that neighbour rings you.

## 2.19.1 - 2026-12-24
- Wording fix in the What's new pop-up and the changelog. Display update only.

## 2.19.0 - 2026-12-24
- Auto RCL: reminders start 60 minutes before oceanic entry and are fully automatic. A 10-second pop-up counts down before each round, with Postpone and Start now. Switching Auto RCL on gives the same countdown instead of sending at once. Stop now also cancels Contact Me messages that are queued or already collected by EuroScope, so nothing carries on after you press it. The start-up box and countdown say how long EuroScope will be controlled and that you must not click out of it.
- Auto RCL: no reminder for a flight that has already asked for its clearance by CPDLC; NAT_FSS counts as Gander/Shanwick Radio; flights that have exited are handled; a failed reminder is counted once, after the retries are used up; a chime plays before typing starts; typing waits while TrackAudio shows someone talking.
- Auto contact me: every 10 minutes, before Auto RCL, for aircraft inside the real Gander/Shanwick outline; you can tick the aircraft and see distances. The first round has its own box. The message now goes out as one private message (.msg) to each aircraft.
- Plugin: Contact Me messages go out as one fast run (a burst) instead of one at a time. EuroScope is controlled for a few seconds; the FDD says how many, and the run stops at once if you click out of EuroScope. `burst=0` in vnaaats.cfg turns it off, `burstgap=NNN` changes the pause between aircraft.
- Plugin: faster typing for Contact Me, Auto RCL and SELCAL (shorter waits; `.selcal` is sent together with the tones).
- NO RCL box: now explains itself. Acknowledge tells the other controllers "I have this one", stops the flashing NO RCL button for everybody and records your name in the history. It sends nothing, and flights that get a clearance or enter oceanic airspace drop off by themselves.
- New keys: F2 jumps to the search box with its text selected (typing replaces it), F3 opens the strip of the aircraft that is talking now or talked last on TrackAudio.
- Last RX list of the aircraft that talked (needs TrackAudio for Oceanic) with call-back flags; the SELCAL alert; hidden-flight count; Auto RCL progress bar and message preview; filters drop-down (tracking, direction, route).
- Display modes: Realistic (default), Dark, Modern and Colour-blind safe.
- Handoffs: no more prompts to hand off an aircraft whose tag has already been released or handed on. A new "30W: auto / by hand" button in the handoff panel; when you do the 30W handoff by hand in EuroScope the CPDLC transfer and the contact message follow without further input. A handoff started in EuroScope itself now also sends the CPDLC contact message. Gander, Moncton, Montreal and New York: the contact message waits until the receiving controller accepts the handoff. Shannon's 14W landfall points and GISTI count as domestic; handoffs happen at the oceanic exit point.
- Plugin: NAT track lines on the radar are drawn in a muted, translucent colour (about 45 % opaque) so traffic is easier to see. `nattrackcolor=RRGGBB` and `nattrackopacity=5..100` in vnaaats.cfg set your own.
- Plugin: routes and overlay tracks are drawn along the great circle; an empty route no longer causes an error.
- Plugin: the route you edit on the FDD replaces only the oceanic part of the EuroScope route (departure, airways and arrival stay).
- Plugin: Decorr and Correl buttons in the flight plan window.
- Plugin: crash catcher (error code, address, module, call stack and the last step written to the log); EuroScope's memory, handles, graphics objects and threads are logged every 5 minutes; a process-handle leak and some drawing-state leaks are fixed.
- CPDLC: stand-by message, send message, request history, quiet ROGERs for automated messages, yellow level request, highlight button, route text; longitudinal minima 14/17 NM.
- Relief: choose which aircraft to hand over, so one side of the sector can be opened. Closing a position with no relief sends the EuroScope frequency message first, then the CPDLC messages.
- Route box suggests the nearest fix for a misspelling and accepts a Tango route name such as T290; a warning appears before adding a strip whose filed route does not enter Gander or Shanwick.
- The app and the server look after the plugin: FDD for Windows is the only way to install it and replaces every copy; the server updates itself every 5 minutes from the newest release; start-up hours come from the Gander hours page.
- The manual, the training videos (now on YouTube) and the Google page titles and sitemap are updated.

## 2.18.9 - 2026-12-06
- Required updates: FDD for Windows now shows "Update required. You cannot use vNAAATS on this version. Update now?" and cannot be used until the latest FDD for Windows, the latest plugin, the latest sector pack and TrackAudio for Oceanic are installed (everyone must use TrackAudio for Oceanic; Audio for VATSIM alone is no longer enough). The plugin asks the same question and switches itself off until updated, because the server now requires the latest released plugin by default (VNAAATS_MIN_PLUGIN=latest; set a version or `none` to relax it). A check that cannot be made (offline, an old copy of the app) does not block.
- Plugin: the aircraft that are due for their server data are now requested together in one web request (up to 40, every 1.5 s) instead of one request and one thread per aircraft. Needs the new server; with an older server the plugin falls back to the old one-by-one requests and tries the bulk request again every 5 minutes. The server has a new `/GetFlightsData` endpoint.
- Voice position reports: the box no longer lists the filed route. Type where the pilot reports (a waypoint such as MALOT, or coordinates such as 52/30) and the time over it, plus an optional estimate for the next fix; only the latest report counts. The box shows the latest report, the next fix with its Calc and Est, and a map of the route, the report and the calculated position. EuroScope draws the last report (a green diamond with the time) and the line to the next fix for aircraft you track. The tag works as before. Server and plugin update needed.
- The yellow level of the conflict alarm is now called "Potential Conflict Alert" (red stays "Conflict Alert") in the alarm box, the manual and the icon guide.
- Plugin: the potential conflict alert (yellow) for ADS-B pairs now starts at 20 NM instead of 30 NM; red is still under 15 NM.
- Plugin: fewer web requests. Aircraft nobody is tracking are refreshed from the server every 20 seconds instead of every 5; tracked aircraft stay at 5. Slow-draw warnings only log at 15 ms or more, once a minute per aircraft, and say whether the data or the drawing was slow. Plugin: the conflict check skips pairs of aircraft that are too far apart to ever alert, with the same results and less work. Plugin update needed.

## 2.18.8 - 2026-12-04
- When two flights on the list have the same SELCAL, both get a warning ("SELCAL ABCD is identical to AFR123") on the strip, in the flight plan and in the alerts count, and the SELCAL box in the aircraft menu warns if the code you type is already used. Display update only.

## 2.18.7 - 2026-12-04
- Plugin: when an alert involves an aircraft you are tracking, the FDD opens a conflict alarm box (who, why, where) with a sound that repeats for a critical until you press Ack Alert. Server deploy needed. Plugin update needed.

## 2.18.6 - 2026-12-04
- Plugin: select an aircraft that is in a conflict alert and the radar shows where it happens: each aircraft's path to the point of closest approach (yellow for a warning, red for critical), a dotted line between them and a label with the time and distance. Plugin update needed.
- The manual and icon guide now explain the two alert levels (yellow warning, flashing red critical).

## 2.18.5 - 2026-12-04
- Plugin: conflict alerts are now only raised for aircraft inside the oceanic airspace, and for 15 minutes after they leave it. Before this, two aircraft that would have conflicted over domestic land (before entry) could flash. The warning windows are unchanged (15 to 20 minutes ahead, depending on the type of conflict). Plugin update needed.

## 2.18.4 - 2026-12-03
- Fixed: the oceanic numbers on the start-up screen said they could not be read, because the server's number table from the first version had the old layout. The server now replaces it at start-up (needs server 2.17.3).
- Relief: once every aircraft has been handed to the new controller (pilots told, then logged off), the relieved controller is logged off their CPDLC station automatically (needs server 2.17.3). If any handover fails the station stays open for those aircraft. The confirm screen says so.

## 2.18.3 - 2026-12-03
- Relief: the CPDLC message to pilots now says there has been a controller change on this controlling position and that, to continue to use CPDLC, they must log off and log back on to the new station (for example NATX). The confirm screen shows the message with the station filled in (needs server 2.17.2).

## 2.18.2 - 2026-12-03
- The start-up screen shows your oceanic numbers for the CID you set up in FDD for Windows, without a separate VATSIM sign-in (needs server 2.17.1). The Sign in with VATSIM button only appears when there is no CID or it has never had access.

## 2.18.1 - 2026-12-03
- The start-up screen now says what is wrong when your oceanic numbers do not show: a Sign in with VATSIM button when this window is not signed in yet (just the button, no extra words), or a short note when the server cannot be read.

## 2.18.0 - 2026-12-03
- The start-up screen's hours and time per position now show your hours since 1 January, read from VATSIM's own record of your controlling sessions (needs server 2.17.0), oceanic positions only. While that is being read, it shows the hours counted on FDD.

## 2.17.0 - 2026-12-03
- Your oceanic numbers (needs server 2.16.0): the start-up screen in FDD for Windows shows your oceanic hours this month and in total, time on each position (NAT_FSS, CZQX_FSS and so on), aircraft handled, telexes sent, clearances issued, your busiest track and your last session, plus aircraft in the system and controllers on position now. You see only your own numbers; counting starts from the day it goes live. The privacy page says what is counted.

## 2.16.0 - 2026-12-03
- Access is through VATSIM only (needs server 2.15.0): the word "key" is gone from the display, the install pages, the guide, the manual and the privacy page. Signing in with VATSIM is the only step. In FDD for Windows the app now asks the server for the plugin's access and saves it into vnaaats.cfg by itself (when it is missing, not working, or has under 14 days left), so nothing is copied or pasted. The start-up screen says "access" and offers Sign in with VATSIM when it needs renewing.
- Staying signed in with VATSIM now survives a server restart or update (needs server 2.15.0): nobody has to sign in with VATSIM again after an update. It lasts up to 30 days or until "Use a different account".
- Removed: the key entry box on the sign-in screen, the expiry banner (access renews at sign-in), and the Get your key / Request a new key pages (vnaaats.com/get-key and /temp-key now go to /access).
- Instructor student page: now "student access". An instructor gives a student who is not yet C1 2 hours of access; the student signs in with their own VATSIM account. Nothing is handed over.
- Server: reset_access.py (deploy folder) makes everyone's access run out so everyone signs in with VATSIM again.

## 2.15.0 - 2026-12-03
- The display opens in FDD for Windows only (needs server 2.14.0): signing in from a web browser is closed and the sign-in screen points to the download. A tablet or second screen still opens from the QR code in FDD for Windows (Settings > Tablet mode), and instructors still use vnaaats.com/instructor. The server setting VNAAATS_APP_ONLY=off opens the browser again.
- Sign in with VATSIM (needs server 2.14.0 with the Connect settings in place): Sign in with VATSIM is now the first step on the sign-in screen. VATSIM proves who you are, the server checks you hold an oceanic rating (C1, C3, I1, I3, SUP or ADM), makes your key behind the scenes if you have none, and the display opens by itself once you are connected on an oceanic position. A key can still be entered below it. "Use a different account" forgets the VATSIM sign-in.
- Who may sign in with VATSIM: a C1, C3, I1, I3, SUP or ADM rating (the Gander Oceanic roster is not used). The sign-in screen and the access page say that you must be certified and hold an active oceanic certification, and that unauthorised use is reported to the VATSIM Supervisors. Anyone without the rating is told why. The typed-in CID form is only shown when VATSIM sign-in is not set up on the server.
- Get a key page: Verify with VATSIM and get my key. VATSIM confirms the CID, so you no longer need to be connected to the network to get or replace a key. The typed-in CID form is replaced by this whenever VATSIM sign-in is set up.

## 2.14.0 - 2026-12-03
- Instructor sessions (needs server 2.13.0): an instructor watches a student's display live and can point at things on it. The instructor signs in with the instructor password at /instructor (the same one as the trainee-key page), starts a session and gives the student the 6-character code. The student chooses Position > Instructor session and types it (or opens the link /fdd?join=CODE). The instructor sees the student's screen as it changes, including what they click; the student sees a yellow bar "Instructor ... is watching your screen" with a Stop sharing button, the instructor's pointer, highlight rings and short notes. The instructor cannot click or type for the student. Sessions last 2 hours, are held in memory only, and password fields are never shared.

## 2.13.10 - 2026-12-03
- Access page: new "Need a new key?" section with a Request a new key button (lost, expired or shared key). The key form shows request-a-new-key wording when opened from it.

## 2.13.9 - 2026-12-03
- Manual: Halo now lists 100 NM (the Halo 100 button draws 100 NM from plugin 2.9.8).

## 2.13.8 - 2026-12-03
- Manual: new "Radar tools bar" part in section 4 explaining Halo, PTL, Sep, RBL, PIV and QDM in EuroScope, with a pointer from section 12.

## 2.13.7 - 2026-11-30
- CPDLC: new Speed messages - Change speed and Maintain speed with a row of Mach buttons (.76 to .88), plus Maintain present speed. A Mach message also sets the Mach on the strip. Resume normal speed is in the same group.

## 2.13.6 - 2026-11-30
- An aircraft nobody has tracked yet shows the level it is flying (to the nearest 10) when that is well above the level filed on VATSIM, for example flying FL400 on a filed FL240. Below that, the filed level is still shown.
- Clearance requests: the Mach is now read from every common wording (MACH 0.84M, M0.84, M084, M.84, 0.84M), so it is filled into natTrak. "MACH 0.84M" was being missed.
- A CPDLC climb, descend or maintain message now moves the strip to the new level whichever way it is sent (level buttons, typed text, or a reply to a request). Expect climb and conditional messages (AT / WHEN / AFTER / BEFORE) do not.
- The level on the radar tag in EuroScope follows it (plugin 2.9.7).

## 2.13.5 - 2026-11-30
- Auto RCL now only types the reminder in EuroScope chat. It no longer sends a Hoppie telex first.
- The RCL REQ button now sends the same message as Auto RCL (the automated-message wording with the Gander Oceanic link), and so does Copy and paste.
- Reminders in a batch follow each other faster.

## 2.13.4 - 2026-11-30
- CPDLC clearance requests: new red **Refused** button. It sends the pilot "RCL REFUSED - CONTACT <station> STATION ON VOICE" (CZQO, EGGX or NAT_FSS, the same name as the "RCL RECEIVED BY" message). You see the text first and can edit it. It works even when the flight is not in natTrak.

## 2.13.3 - 2026-11-30
- Code signing page now says plainly that the installer is not signed, why, and how to check it is genuine (the SignPath application was not approved).

## 2.13.2 - 2026-11-30
- Code signing page: lists what the app connects to; date updated.

## 2.13.1 - 2026-11-30
- Fix: the new home page showed only a blue screen (the page was left invisible).

## 2.13.0 - 2026-11-30
- New home page: a darker, cleaner design with a "What is vNAAATS?" summary, the same content and links, and the "Pages" menu turned into footer links.

## 2.12.7 - 2026-11-30
- FDD for Windows: when the sector pack or the plugin is out of date, the start screen now says "Update required" with two buttons, Update now and Quit. There is no Not now. Quit closes the app, so the update has to be done before vNAAATS can be used. The sector pack goes first, then the plugin is checked and updated straight after it. (The Quit button needs the new FDD for Windows; an older copy just closes its window.)

## 2.12.6 - 2026-11-30
- Fix: the yellow note in the aircraft menu pushed the FL, Mach and SELCAL boxes out of line. It now sits on its own line under them.
- Fix: the Transfer list in the aircraft menu left out Madrid, Lisboa, New York, Montreal, Edmonton and Nuuk (and the Shanwick/Gander short callsigns), because only the CPDLC login stations were listed. Any centre or FSS position that covers one of the handoff facilities is now listed. Server deploy needed.

## 2.12.5 - 2026-11-28
- The aircraft menu now closes only with its own Close button. Clicking outside it no longer closes it, so a quick mouse move while typing the FL and Mach does not lose what you typed.
- For an aircraft you are tracking, FL, Mach and SELCAL save by themselves about a second after you stop typing, or as soon as you leave the box or press Close. Half-typed values are never sent, and nothing is sent if nothing changed. An aircraft you are not tracking still needs Track aircraft. Server deploy needed (web files); FDD for Windows needs no new build.

## 2.12.4 - 2026-11-27
- Fix: the TrackAudio chip could stay on "TX" after a normal call (TrackAudio for Oceanic did not always send "transmit ended"). TX now clears by itself if no end arrives within 30 seconds, and whenever the link to TrackAudio drops or comes back. The Discord status follows it. Server deploy needed (web files); FDD for Windows needs no new build.

## 2.12.3 - 2026-11-25
- Voice position report flights on the EuroScope screen: untracked ones move with the real position in green. Tracked ones are drawn at a calculated position that starts at the last fix with an actual time and moves along the direct line to the next fix, arriving at the estimate (the pilot's if typed, else the system's leg time moved by early/late, else the assigned Mach). A new report re-anchors it. If the estimate passes by more than 3 minutes, the tag is held at that fix and flashes white. No conflict alerts for these flights. Needs the new plugin build and a server deploy.
- Tracking a voice-report flight that has already entered the OCA: the fixes it had already passed need no report and are never overdue (strip flash, button and top-bar count).

## 2.12.2 - 2026-11-23
- FDD for Windows: the Discord status button "Listen to me" is replaced by "Live Map", which opens the Gander Oceanic live map (https://ganderoceanic.ca/map).

## 2.12.1 - 2026-11-22
- FDD for Windows: updating the sector pack now takes the separate DiscordEuroscope plugin out of your EuroScope profile (the Discord card now comes from the app, so you would get two). Your login details and every other line are left as they were; the plugin's files stay on your disk, unused.

## 2.12.0 - 2026-11-22
- FDD for Windows: a Discord status. While Discord is running and you are signed in with a position, your Discord profile shows "Playing vNAAATS" with your position and frequency, and what you are doing: Sending SELCAL, TX on your frequency, RX from a callsign, or Aircraft tracked (n of total). It has Listen to me and vNAAATS buttons and an elapsed timer. Switch it off in Settings under Discord status. It needs the new FDD for Windows, and does nothing until the vNAAATS Discord application is set up.

## 2.11.1 - 2026-11-22
- Contact Me: pressing Send now also calls the aircraft's SELCAL when the flight plan has one (the .selcal goes into EuroScope straight after the .contactme, and the tones play on your frequency as set in Settings). A pilot on telex is still telexed at the same time. If Contact Me fails, the SELCAL is not sent.
- Website: the pages (FDD for Windows, downloads, training and the rest) scroll again. The full-screen layout fix in 2.10.17 had stopped them scrolling; it now only applies to the display itself.

## 2.11.0 - 2026-11-22
- SELCAL on your frequency is now the default. Pressing Send plays the tones here and sends them out on the frequency that is set to transmit in TrackAudio, so the pilot hears them as well as getting the written alert. It uses TrackAudio for Oceanic (a custom beta build of TrackAudio, same functions and still usable as a domestic ATC client, that replaces any TrackAudio already installed). The display shows what happened, including when your TrackAudio is not the Oceanic build.
- Settings: a new SELCAL tones block turns sending on your frequency off (or off completely) and installs or updates TrackAudio for Oceanic. FDD for Windows asks once at setup whether to download and install it; answering "Not now" keeps everything working with the tones played here only.
- Removed: the virtual audio cable method, its setup steps, pages, picture guide and training video 9.

## 2.10.20 - 2026-11-22
- SELCAL: a new choice in the SELCAL tab, "Pilots hear it: Sent by TrackAudio (SELCAL test version)". With the SELCAL test version of TrackAudio installed, pressing Send makes TrackAudio itself transmit the tones on the frequency you have set to transmit, so no virtual audio cable is needed. It is off by default (the virtual cable is still the default) because it only works with that test version of TrackAudio.

## 2.10.19 - 2026-11-22
- Sounds: a new Volume link next to Audio ON/OFF opens a panel with a volume slider and Test button for each alert sound (natTrak request, CPDLC message, clearance request, handoff prompt, SELCAL) and one master volume. 0 mutes a sound. Everything starts at full, as before, and the settings are kept on that computer. The Audio ON/OFF switch still turns all alerts off.

## 2.10.18 - 2026-11-21
- Display: pressing Add on a callsign that the display already knows about, but is keeping off your list because it is too far from your area, now adds the strip. Before, it only selected the flight and nothing appeared.
- Display: the "Who spoke last" list now shows only the last 5 different callsigns heard, each with the time it last transmitted. Your own transmissions are no longer listed.

## 2.10.17 - 2026-11-21
- Display: fixed the layout when the window is maximised or full screen. The page was one header taller than the screen, so the top bar and the bottom of the lists were clipped. The content now fills exactly the space under the header.

## 2.10.16 - 2026-11-21
- Display: a flight that has left the oceanic area and is more than 100 nm beyond its edge (east of 15W for eastbound, west of 53W for westbound) is no longer shown on the display. Before, it stayed until the pilot disconnected. Tango routes and flights whose direction or position is not known are never removed this way. Needs a server update.
- Communication mode: the display now reads /T/ (text only) and /R/ (receive only) in the pilot's VATSIM flight plan remarks. A red TXT or an orange RX chip shows on the strip next to the callsign, and the aircraft's menu says "TEXT ONLY: use CPDLC or telex, not voice" or "RECEIVE ONLY: hears voice, replies by text". /V/ or nothing means normal voice. The same /t or /r shows beside the callsign on the EuroScope tag (needs the new plugin). In the Flight Plan window, "Pilot comms" lets you change it (Voice, Receive only, Text only) if the pilot filed it wrong or changes mid-flight, and "Use the flight plan" puts it back; your setting lasts for the flight. Needs a server update and the new plugin.
- Handoff reminders: the yellow "HO ... nm" tag on a strip now only shows for aircraft you are tracking. Aircraft nobody tracks, or someone else tracks, no longer show it (the pop-up cards already only came for your own aircraft). The aircraft menu's "Next:" line is only highlighted for your own aircraft.
- Website: new page vnaaats.com/selcal-setup and how-to video 9, "SELCAL tones on your frequency": the three settings, getting VB-Cable, Listen to this device, TrackAudio's microphone, and the sound the pilot hears. Linked from How To Use - Videos, Oceanic training, FDD for Windows and the homepage list. Web change only, no app update needed.

## 2.10.15 - 2026-11-21
- Supervisor tab: the "No Contact" wallop text now ends with the time (UTC) the first Contact Me was sent, for example "...has not responded to contact me requests. First contact me request was sent at 1342z". Later Contact Me presses do not change it. If no Contact Me was sent from the FDD, the text stays as before. Needs a server update.
- Contact Me: when the aircraft is on telex (online on Hoppie but not connected by CPDLC), the server also sends it a quiet telex, "PLEASE CONTACT <your station> ON VOICE <your frequency>", at the same moment. Nothing extra to click and nothing shows on the display. Needs a server update.
- CPDLC logon: a pilot is now only accepted when inside the oceanic area or within 100 nm of it (before, 1000 nm from a track fix). Anyone further out is refused with: "YOU ARE CURRENTLY NOT WITHIN THE OCEANIC AIRSPACE AREA - IF YOU ARE FILING A REQUEST FOR OCEANIC CLEARANCE PLEASE SEND THIS USING THE PRE-FILLED ATC OPTION OR AS A TELEX MESSAGE AND SEND TO TARGET <station>", where the station is the one that is online (CZQX, EGGX or NATX). Needs a server update.

## 2.10.14 - 2026-11-21
- Auto RCL REQ: the reminder list now follows the controller who is online. A Gander position (CZQO or CZQX) is reminded about eastbound flights only, and a Shanwick position (EGGX) about westbound flights only, because the other direction asks the other OCA. Before, both were listed together, so a Gander controller saw westbound flights entering at AKIVO, MALOT and the like. Flights already inside or through oceanic airspace were already left out. Tango routes (T9, T290, T213, T13, T16) are Shanwick's and are reminded in both directions (not for a Gander position), except flights coming up from Santa Maria (south of 45N, or departing LPAZ), which are already in oceanic airspace. Flights departing Keflavik (BIKF) are never reminded; flights heading for BIKF are. Needs a server update.

## 2.10.13 - 2026-11-21
- Display: the bar across the top (version, aircraft count, title) stays on one line when the FDD is used at half a screen. The title shortens before anything wraps.
- FDD for Windows: the SELCAL-on-frequency set-up now has an "Open Sound settings" button (opens Windows' Sound window on the Recording tab) and clearer numbered steps for "Listen to this device" and TrackAudio's microphone. FDD for Windows update needed.
- Display: pressing Send on a SELCAL now says why when no tone is played here (sound alerts off, the tick box off, or a code that has no tones, such as one with I, N, O or a repeated letter). New "Hear the tones (only you)" button in the SELCAL tab to test the sound without sending anything. Web change only.

- Display: SELCAL tones are now one setting in the SELCAL tab: "Controller only hears", "Controller and pilots hear" (needs the cable set-up) or "Off", instead of two tick boxes. A code that has no tones of its own (a repeated letter, or I, N, O) plays a random SELCAL sound instead of staying silent. The "Hear the tones (only you)" test button stays. The Send message about no tone is gone. FDD for Windows update needed.

## 2.10.12 - 2026-11-21
- FDD for Windows: the SELCAL-on-frequency set-up now lives only in FDD for Windows setup (a new optional step: it finds VB-Cable, has the Get VB-Cable button and the set-up steps, and tells you to restart Windows after installing). Once it is set up, the SELCAL tab of an aircraft only has an on/off tick box for sending the tones on your frequency; without the set-up it just points you to the setup. FDD for Windows update needed.

## 2.10.11 - 2026-11-21
- FDD for Windows / display: when no virtual audio cable is found, the SELCAL tab shows a "Get VB-Cable" button that opens the official download page (vb-audio.com) in your browser. You install it yourself (it needs administrator rights and a restart). FDD for Windows update needed.

## 2.10.10 - 2026-11-21
- Display: optional "Also send the tones on my frequency" for SELCAL. The tones are played into a virtual audio cable that TrackAudio uses as its microphone, and the display presses and releases TrackAudio's push-to-talk around them, so the pilot hears the tones on the frequency. Off by default; choose the cable output in the SELCAL tab (set-up steps are shown there). FDD for Windows: if a virtual audio cable (VB-Cable) is installed, the start-up window asks once whether to send SELCAL tones on your frequency (Yes shows the two set-up steps, No is never asked again). FDD for Windows update needed.

## 2.10.9 - 2026-11-20
- Display: Sign out now stays signed out. Before, if you were still connected to VATSIM, the saved key signed you straight back in within seconds, so Position > Sign out only seemed to restart the screen. Now you get a "You have signed out" screen with a Sign in again button. Web change only, no app update needed.
- FDD for Windows: the "Your details" box and the greeting never appeared because the app refused the display's request for them (the two new commands were not on its allowed list). They are allowed now, so the start-up window asks for your name and CID when they are blank, then greets you with your local time and UTC. FDD for Windows update needed.

## 2.10.8 - 2026-11-20
- FDD for Windows: after the EXCXO folder was deleted, Update now still said VatsimNAAATS.dll was not found, because the sector pack unpack always skipped the plugin. It now puts the pack's plugin in when there is none (an existing plugin is still left for the plugin check), then brings it to the latest. FDD for Windows update needed.

## 2.10.7 - 2026-11-20
- FDD for Windows: the "Your details" boxes no longer ask for your VATSIM password. Name, CID and rating are still saved to your EuroScope profile. A password already saved in the profile is left as it is. Web change only, no app update needed.

## 2.10.6 - 2026-11-20
- FDD for Windows: if the EXCXO folder is deleted (or the sector pack files are missing), the app no longer says the sector pack is up to date. It now checks the files are really there, and Update now installs the whole pack first (plugin included) and then brings the plugin to the latest. FDD for Windows update needed.

## 2.10.5 - 2026-11-20
- FDD for Windows: the "Your details" box now appears in the start-up window, before EuroScope is opened (it only showed in the full setup screen before). If your name or CID is blank in your EuroScope profile, the start-up window asks for them first and holds back "Yes, open now" until they are saved, so they are written into the profile before EuroScope starts. Once they are filled in, the window greets you by the time of day on your computer ("Good morning, Dave"), shows your local time and UTC, and has a "Change my details" link.

## 2.10.4 - 2026-11-20
- FDD for Windows: a new "Your details for EuroScope" box in the app setup screen. Enter your real name, CID, controller rating and VATSIM password once and the app writes them into your EuroScope profile, so EuroScope's Connect dialog is filled in. They stay there when the sector pack updates. The password is saved only in the profile file, never sent anywhere. The key step now also shows how many days your key has left. FDD for Windows update needed. Server deploy needed for the days-left line (the server now tells the app when a key runs out).
- Display: pressing Send on a SELCAL (aircraft menu, SELCAL tab) now plays the two-tone SELCAL chime for the code you sent, once the command has gone into EuroScope. It uses the real tone frequencies for all 32 SELCAL tones (letters A-S, and T-Z and 1-9 from SELCAL 32). A tick box in the SELCAL tab turns it off, and the FDD sound switch mutes it too.

## 2.10.3 - 2026-11-20
- FDD for Windows: updating the sector pack now renames the Gander positions in a controller's own VoiceChannels.txt from CZQO_CTR (and CZQO_A_CTR to CZQO_H_CTR) to CZQO_FSS, for the CZQO_FSS trial. That file was never replaced by an update, so it kept the old names. Every other line in it is left as it was. FDD for Windows update needed.

## 2.10.2 - 2026-11-20
- Server: automatic RCL reminders (and the entry time shown on strips) now work for flights that file their oceanic points as 51N050W or 5130N04000W instead of 51/50 or 5130/40. Those points were not recognised when placing a flight on its route, so such a flight had no entry estimate and no distance and was never reminded in time (DLH521 and FDX2 on 20 November 2026). Server deploy needed.

## 2.10.1 - 2026-11-20
- Display and server: a route with half-degree track points such as 5530/50 was refused with "is not accepted - write latitude/longitude as two numbers / two numbers" even though the same format was already in the route (5030/40, 5130/30). Half-degree points (5130/20) are accepted now. Server deploy needed.
- Plugin: the SELCAL box in the flight plan window accepts four letters or numbers (for example AB12), not only the real-world SELCAL letters. Plugin update needed.
- Display and server: SELCAL can be four letters or numbers everywhere (aircraft menu, flight plan, .selcal command, and SEL/ in the VATSIM flight plan remarks). Server deploy needed.
- Server: fixed the CPDLC unread badge and strip flashing that would not go away. An unread message from before the pilot's current logon (or older than 6 hours) was counted but never shown in the drawer, so opening the aircraft could not clear it. Only what the drawer can show is counted now, and a new logon clears mail from before it. Server deploy needed.

## 2.10.0 - 2026-11-20
- Display and guide: the setup screen and guide said "EXOCO folder"; they now say "EXCXO-vNAAATS folder" (and the plugin path EXCXO-vNAAATS\Plugins\vNAAATS).
- Gander Radio trial: from 20 November 2026 until 1 January 2027 Gander (CZQO) may control as CZQO_FSS instead of CZQO_CTR (same frequency, sector and CPDLC). vNAAATS treats CZQO_FSS like CZQO_CTR, and CZQO_FSS is added to the opening position list and the EuroScope short codes. Server deploy needed. If /etc/vnaaats.env sets VNAAATS_POSITIONS, add CZQO_FSS there too.
- Server: new Discord "who is online" board. One embed with the vNAAATS logo, edited in place, listing the Gander/Shanwick controllers on VATSIM (CZQO, CZQX, EGGX, NAT, BIRD). Switched on by adding `VNAAATS_ONLINE_WEBHOOK=<webhook url>` to /etc/vnaaats.env; does nothing without it. Server deploy needed.

## 2.9.9 - 2026-11-17
- Website: two new cards on the homepage Features & Toolsets, natTrak and CPDLC Oceanic Requests for Clearances (RCLs) and TrackAudio, filling the grid.

## 2.9.8 - 2026-11-17
- Display: Auto handoff is off for everyone, and switching it on now shows a warning every time: "This feature is experimental and cannot be relied upon. It is your responsibility as the controller that aircraft are handed off at the correct position to the correct controller callsign." Anyone who had it on will find it off and must accept the warning to turn it on again.
- Display: a natTrak request no longer flashes the whole strip. Only the callsign flashes, and a yellow RCL REQ badge shows beside the aircraft type for as long as the request is pending.
- Display and server: the pilot's first ROGER (the answer to the automated "CONFIRM CPDLC CONTACT WITH GANDER/SHANWICK CENTER" message) still plays the sound but no longer flashes the strip or the CPDLC button. Every other CPDLC message flashes as before. Server deploy needed.

## 2.9.7 - 2026-11-17
- Display: sending Climb, Descend or Maintain with a flight level from the CPDLC window also changes the level on the aircraft's strip. Expect climb does not.
- Display: in the natTrak Information window a cleared aircraft's Status box is green again (it was drawn dark), and when natTrak sends no estimating time the Estimation shows the aircraft's own route time at that fix, the same time the route line shows.
- Server: when the plugin has given times for only some route points (for example the entry fix but not the lat/long points), the missing times are worked out from the pilot's position and speed instead of being left blank. Times the plugin or a controller set are never changed. Server deploy needed.
- Server: CPDLC messages that name Moncton now say MONCTON CENTRE (for example CONTACT MONCTON CENTRE ON 132.200), not Moncton Control. Other stations still say Control. Server deploy needed.
- Display: the Contact Me key question (in Settings and in the FDD for Windows setup screen) is no longer asked while Contact Me by chat is on, which is the default. It only shows if a controller turns chat off.
- Website: the install guide, download page, access page and manual now say the display no longer works in a web browser (FDD for Windows, or Tablet or iPad mode).
- Display and server: the aircraft menu has a TELEX tab for an aircraft that is online on Hoppie but not logged on to CPDLC. Hoppie is asked first when the menu opens, and again when the telex is sent; the tab does not appear if the pilot is offline, already on CPDLC, or you are not signed in to CPDLC. Server deploy needed.
- App: closing FDD for Windows now asks "Are you sure you want to quit?" and says the position is vacated within 3 minutes unless you reopen FDD and sign back in. Closing a tablet or browser page shows the browser's own "leave this page?" question. FDD for Windows update needed.
- Server: a controller who holds a position but whose display has been silent for 3 minutes (FDD closed and not reopened) is signed out of FDD and their CPDLC station is stopped, so the next controller can take the position. A controller who changed position, or whose position was taken over or handed off, is not affected. Server deploy needed. (VNAAATS_VACATE_SECONDS changes the 180 seconds.)

## 2.9.6 - 2026-11-17
- Plugin: Contact Me now opens a chat with the pilot: the plugin selects the aircraft, types `.chat CALLSIGN` and presses Enter, then types "Please contact me on <your frequency>." and presses Enter. This replaces the Home key method by default (`chatcontact=1`; turn it off in Settings to go back). Both lines are pasted with Ctrl+V. Server and plugin update needed.

## 2.9.5 - 2026-11-17
- Website: new page vnaaats.com/tablet with the tablet and iPad mode video (video 8 on the training and videos pages). The homepage Flight Data Display card is now "Tablet or iPad use" and links to it.
- Website: the RCL process video (6) is remade with the new wording: SQUAWK 2000 WITHIN 10 MINS AFTER THE OCEANIC ENTRY POINT and the contact message with callsign only.

## 2.9.4 - 2026-11-17
- Server: the RCL reply messages (RCL processed and Send reclearance) now say "SQUAWK 2000 WITHIN 10 MINS AFTER THE OCEANIC ENTRY POINT" and "CONTACT <GANDER, SHANWICK or NAT FSS> AT OCEANIC ENTRY POINT WITH CALLSIGN ONLY" (the pilot calls at the entry point with the callsign only, after listening, instead of 5 minutes before with level, Mach and SELCAL). Wording suggested by Patrick Hrusa. The same squawk wording is now used in the CPDLC logon reply, the RCL REQ message and the Auto RCL message. The Auto RCL message also now tells the pilot to contact the oceanic controller at the oceanic entry point with the callsign only. Server deploy needed (and a display release for the RCL REQ button).
- Display: new "Tablet or iPad mode" in the Settings window of FDD for Windows. It shows a link and QR code (one use, 5 minutes) that open the display on a tablet or second screen signed in as you, with your position. Server deploy needed.
- Website: the homepage no longer has a "Use in a browser" button; the FDD for Windows page explains tablet mode instead. Browser sign-in itself still works.
- App: FDD for Windows asks "Have you changed the Home key (Contact Me) in EuroScope?" on its setup screen and writes contactkey into vnaaats.cfg before EuroScope starts; setup stays on screen until it is answered. The answer is also kept on the server. FDD for Windows update needed.
- Display: the green talker box (TrackAudio) now fades out over 5 seconds after an aircraft stops transmitting, and several aircraft can have their box at the same time: when a second aircraft calls, the first one keeps its box instead of losing it.
- Display: the tablet QR code is now drawn by a small vendored generator instead of an npm package.

## 2.9.3 - 2026-11-17
- Display: after signing in, the Settings window opens by itself, with the Contact Me key question highlighted, until the controller has pressed Save with an answer (Home or their own key). The answer is stored on the server and your EuroScope writes it into vnaaats.cfg (contactkey) within about 2 minutes; restart EuroScope for it to take effect. No plugin update needed.

## 2.9.2 - 2026-11-17
- Plugin: the plugin no longer presses the Home key before typing a command. On an empty command line EuroScope answers Home by writing ".contactme" into it (the stray .contactme you saw before every Auto RCL), and with the mouse over a detailed tag Home sends Contact Me to that aircraft straight away. The line is still emptied with End and Backspaces first. homefocus=1 (Settings button on the FDD) brings the old Home press back if typing stops working. Plugin update needed.
- Plugin: Contact Me is now sent with the Contact Me key for everyone: the plugin empties the command line (End and Backspaces), rests the mouse on the callsign and presses Home, which EuroScope answers by running .contactme on that aircraft, with no typing and no click. EuroScope gives no confirmation, so the FDD says "sent" without proof. homecontact=0 goes back to typing .contactme and clicking. Plugin update needed.
- Plugin: if you changed the Home key (Contact Me) in EuroScope, the plugin presses your key instead (contactkey=<Windows key code> in vnaaats.cfg). Plugin update needed.
- Display: the Settings window asks "Have you changed the Home key (Contact Me) in EuroScope?"; if yes, Record key saves the key you press. It also has the new switches.
- Plugin: Auto RCL and the natTrak message are now pasted, not typed (switch pastemessage in Settings on the FDD, On by default; pastemessage=0 types them as before). They are typed only as far as ".msg CALLSIGN " and the rest is pasted with Ctrl+V, about 1 second instead of 6 to 8. Your clipboard is put back afterwards. Plugin update needed.

## 2.9.1 - 2026-11-13
- Plugin: Auto RCL now clicks 131.900 in EuroScope's channel list (bottom left of the window) before it types the message, so the message goes out on that channel. The spot is rclfreqclick=x,y in vnaaats.cfg (pixels from the left and bottom of the EuroScope window, default 25,67; rclfreqclick=0 turns it off). Not used with backgroundtype=1. Plugin update needed.
- Plugin: every line the plugin types into EuroScope is now written to vNAAATS.log (time and first 60 characters), so a stray line in the command box can be traced. Plugin update needed.
- CPDLC sign-in: when your Hoppie code is saved in this browser, signing out (or opening CPDLC again) now shows a one-click "Sign in" button instead of an empty code box. "Use a different code" brings the box back, and "Forget the saved code" still removes it. The code is still kept only in this browser, never on the server. Server deploy needed (web files).
- Auto RCL message (the EuroScope message and the Hoppie telex) is reworded: it starts "*THIS IS AN AUTOMATED MESSAGE* - Your flight plan has you entering the NAT Oceanic Airspace.", asks for the RCL 90 to 30 minutes before the entry point with MAX FL (by CPDLC or nattrak.vatsim.net), says to set squawk 2000 at the entry point and to give callsign, FL, Mach and SELCAL on first contact, and ends with "Further details and assistance can be found at https://ganderoceanic.ca/". It is longer, so a telex now goes as several shorter telexes in order (Hoppie telexes are cut at 220 characters). The RCL REQ Send / Copy buttons used by hand keep the old wording. Server deploy needed.
- Fix: the Contact Me outline (yellow, then red) came back after you tracked the flight, spoke to the pilot and then released the tag. Contact Me now ends for good once an oceanic controller has tracked the flight, on the FDD strip and on the EuroScope tag, so releasing the tag later no longer turns it red. Server deploy needed.
- Auto handoff now leaves an aircraft alone once you have released or transferred its tag yourself: if a flight that was yours is no longer tracked by you, nothing is sent for it (no transfer, no UNICOM, no card), and the tag is checked again just before any automatic action. Server deploy needed (web files).
- Group by direction: the Group menu on the flight list now has "by direction", which lists westbound flights first and then eastbound, each with the number of aircraft. It works with the search, filters and sort. User manual updated. Server deploy needed (web files).

## 2.9.0 - 2026-11-13
- FDD for Windows: after the welcome animation a short "ALL SYSTEMS GO" screen shows for 5 seconds (Continue skips it): the server version, whether the VATSIM data and NAT tracks are up to date, oceanic-bound flights and Gander/Shanwick positions online, and CPDLC. If something is wrong it says "Some systems need attention" and lists it; it never blocks the checks that follow, and it shows once per time the app is opened. Needs the server deploy (it reads the new /api/status); the app itself is unchanged.
- New public status page at vnaaats.com/status: server version and uptime, whether the VATSIM data and the NAT track feed are working, how many aircraft are on CPDLC, oceanic-bound flights and pilots online, which Gander, Shanwick and neighbouring ATC positions are online, and the sector pack that is currently published. It refreshes itself every 15 seconds and shows no keys, names or flight plans (new server endpoint /api/status). Server deploy needed.
- Database back-up: the server setup now copies the database (flights, keys, voice-report flags) every night at about 03:30 UTC into /var/lib/vnaaats/backups and keeps the newest 14. Run the usual server update once to switch it on.
- FDD for Windows: the start screen now says when the sector pack could not be checked (before, the line was just missing), and errors are written in plain words (for example "EuroScope is open. Close it first" or "Could not reach the internet") with a "Copy details" link that puts the technical text and the versions on the clipboard to paste into Discord. Server deploy needed (web files).
- User manual: section 11 now explains Voice reports (switch it on in the aircraft menu for a flight that reports by voice) as well as Concorde. The "What's new" window now has a link to the full list of changes.
- FDD for Windows fix: pressing Yes on the start screen now opens every ticked program that is not already running (before, a program opened earlier in the same app session was skipped even after it had been closed, so only EuroScope reopened). Needs the new app build or server deploy: the web page is served by the server.
- Voice position reports for any aircraft, not only Concorde: in the aircraft menu, "Voice reports: off" switches them on for that flight (for a flight that reports by voice, such as one that is not ADS equipped). The flight then gets the Position reports window (typed estimate and actual times per fix), its times replace the calculated ones, and it is flagged when overdue. It switches itself off after 18 hours, and switching it on or off clears the times typed so far. Concorde is unchanged and always has it. Server deploy needed.
- FDD for Windows fix: the sector pack update and the vnaaats.cfg refresh were being refused by the app ("Command update_sector not allowed by ACL"); both are now allowed. Needs the new app build.
- FDD for Windows: when it refreshes vnaaats.cfg it now also removes the retired `squawk=` line (the plugin ignores it), so controllers using the app no longer have it left at the bottom of their file. Needs the new app build.
- FDD for Windows: new start screen. Nothing (EuroScope, VACS, audio) opens until the checks are done and you press Yes: it shows whether the plugin, airline list, sector pack and your API key are up to date and working, then asks "Ready to open ...?". If the key is wrong, expired or withdrawn it says "API key update is required", opens vnaaats.com/access on request and lets you paste the new key before anything starts. New server check /KeyCheck (server deploy needed; on an older server the key check is skipped).
- FDD for Windows: the sector pack now updates from the app. When the display opens and a newer pack is on the project's "sector-pack" GitHub release, the update screen lists it and Update now installs it into the EXOCO folder (never touching vnaaats.cfg). Updating the plugin or the sector pack while EuroScope is open now stops with "close EuroScope first". Needs the new app build; the web page change is static only.

## 2.8.0 - 2026-11-10
- Training page: new how-to video 6, The oceanic clearance (RCL) process (about 3.5 minutes, narrated, with music): modernising oceanic across the NAT Region, the reminder and the red star, pilots without CPDLC, the new buttons, Prepare in natTrak, RCL processed or reclearance, the contact message at the entry point, and NO REPLY.
- Training page: new how-to video 7, The handoff helper (about 2 minutes, narrated, with music). It explains that handoff is a helping hand and a reminder, not a way to take control, especially in busy periods when entry traffic is loading into the Nat region.
- Training videos refreshed to match NAT Doc 007 and the current display: videos 1 to 5 re-recorded with corrected narration and screens (key-based sign-in, RCL as a request not a clearance, processed message, automated entry message, Auto RCL and the red star, handoff helper, FDD for Windows updates), and a new "What is vNAAATS?" overview replaces the old Downloads and manual video. Static files only; no server deploy needed.
- Oceanic clearance (RCL) flow brought in line with NAT Doc 007 and VATSIM: a pilot's RCL is answered "RCL RECEIVED BY CZQO" or "RCL RECEIVED BY EGGX" (by entry area); Processed sends "FLY CURRENT FLIGHT PLAN OR AS AMENDED BY ATC. SQUAWK 2000 AT THE OCEANIC ENTRY POINT" (needs ROGER/WILCO); at the oceanic entry point (or on logon if already there) the pilot gets an automated "confirm CPDLC contact with Gander/Shanwick Center" (needs ROGER, once per area, so a second one when crossing 30W between Shanwick and Gander either way (only on the combined NAT_FSS / NATX station); never to aircraft on the ground, never to Keflavik departures). The logon squawk message is off. The reminder window is now 90 to 30 minutes before entry and asks for MAX FL. MAX FL shows under each request, flights under 30 minutes with no request are listed "By voice" in the Auto RCL panel, new quick messages RESUME NORMAL SPEED and CONTACT ... BY VOICE, and an uplink with no pilot reply after 3 minutes shows NO REPLY. Server deploy needed.
- Quieter, smoother motion in the FDD: the flashing CPDLC and Auto RCL buttons now pulse smoothly instead of switching hard between red and yellow; handoff messages slide in and fade out; the audio, VACS and Position drop-downs fade in; a new flight row eases in. All of it is skipped if Windows "reduce motion" is on. Server deploy needed.
- Click a callsign in the "Who spoke last" list (also when popped out), in the Auto RCL history, or on a handoff message to show its flight plan in the Flight Plan window. If the aircraft is not on the flight list, the list says so.
- Handoff messages now always show both buttons: Transfer (to the controller chosen, greyed out with a reason when nobody is online) and Hand off to UNICOM (on CPDLC). Before, the card only had one of them depending on whether a controller was online. Server deploy needed.
- FDD for Windows: vnaaats.cfg is brought up to date automatically once each time the app is opened (when the position is chosen). It takes the current comments and list of options from vnaaats.com/vnaaats.example.cfg and keeps every value you already have (key, server, switches, FDD settings); options your file does not have are not added, so nothing changes how the plugin behaves. Your own extra comments in the file are replaced. The example file in the plugin zip now matches the one on the website (it was missing the squawk option). Server deploy needed (web files); Windows app update needed.
- Track header rows: half-degree track points (such as 5830/40 on tracks C and E) used to run into each other; the 30 minutes now show small beside the degrees (58³⁰/40 style) so each point fits its column. Server deploy needed (web files).
- FDD for Windows: before opening EuroScope, VACS or the audio client, the app checks whether that program is already running and does nothing if it is, so you no longer get a second copy. Server deploy not needed; the Windows app updates itself when a new version is built.
- Admin view: open vnaaats.com/admin/fdd, type the admin token (the same VNAAATS_ADMIN_TOKEN as the log page) and the FDD opens read only with no VATSIM connection needed. It shows the live display; nothing can be edited, sent or logged on to CPDLC from it, and the toolbar says "Admin view, read only". Server deploy needed.
- Handoff: no handoff prompt at 30W when a combined Gander + Shanwick position (NAT_FSS, NAT_1_FSS and similar) is online, because that controller works both areas on one frequency; the flight's next real boundary is used instead. The eastbound track end points at 14W (GISTI, XETBO, RILED, LEKVA, ELSOX, EPUNA, ATSUR) now hand off to Shannon. Handoff messages no longer pop up: a slowly flashing yellow "Handoff: CALLSIGN" button appears on the toolbar (with +N for more); click it to read the messages and Transfer or Send to UNICOM. Server deploy needed.
- Toolbar: CPDLC now sits next to the audio button, and Auto handoff and Auto RCL are grouped at the right next to the alerts. The audio button's "Last RX" now only shows calls received from pilots; a controller's own transmissions are not shown as received (they are still in the history, marked ATC). The VACS box (and the audio list) opened off the left edge of the window and could not be read; they now open to the right of their button. Server deploy needed (web files).
- FDD for Windows: a key pasted with "key=" in front is accepted (the "key=" is dropped), so it no longer ends up as key=key=. The Gander Oceanic key page now shows the key on its own too. Server deploy not needed; the Windows app updates itself when a new version is built.
- Hand off soon: the server works out each flight's next boundary from the filed route (the exit fix, or the 30W line between Shanwick and Gander) using the exit points in the Shanwick & Gander procedures. Within 50 nm a yellow tag such as "HO 37nm → QM" appears beside the callsign on the strip (37 nautical miles to the boundary, then the EuroScope short code of the online position that takes it, or UNICOM if nobody is; hover for the fix, the sector and every online position), and the aircraft menu's Transfer tab shows the same line and pre-selects that controller if they are online (the short codes come from the vNAAATS sector file). With nobody online it says send to UNICOM. For aircraft you are tracking, a Handoff soon card pops up at the bottom right with a two-note chime when the aircraft is 30 nm from the boundary: it says which sector is next, lists the positions online (with their short codes and frequencies) and has a Transfer button. If nobody is online it waits until the aircraft is at the boundary, then says it is leaving oceanic airspace and offers Send to UNICOM (CPDLC aircraft). New Auto handoff switch on the toolbar (off by default, remembered on your computer, distance 10 to 50 nm): for aircraft you track that are on CPDLC, the transfer is sent for you at that distance when a position is online to take it (the pilot gets the CONTACT message from the plugin as for a manual transfer), and with nobody online the UNICOM message is sent at the boundary and the tag is released when the pilot answers. Each is tried once per aircraft; if it fails the card comes up with the error. Aircraft not on CPDLC only get the card. It works only while this display is open and signed in. Dismiss keeps a card away for that aircraft; the sound can be switched off on the card. Flights with an unrecognised exit fix, or far from their route, get no tag. Server deploy needed.
- Auto RCL history: the Auto RCL panel now has a History list (newest first, UTC time) showing for each aircraft when the telex was sent, whether the pilot answered or did not reply, when the EuroScope message was queued and typed, and any failure. Kept for two days. Server deploy needed.
- VACS: a telephone "ring ring" sounds once when a call comes in (not for calls turned away by Busy). Turn it off, or test it, in the VACS Setup tab. Browsers only allow sound after you have clicked anywhere on the page once. Server deploy needed (web files).
- Plugin: the update check now asks vnaaats.com (/pluginversion) instead of GitHub, which fixes the "Could not fetch version info" certificate error some computers showed. If the check cannot be done it is only written to the log as a warning, with no message in EuroScope and no Discord alert. Plugin update needed.
- New scripts/release.py sets the versions and notes for a release in one step. Server deploy needed.
- VACS in the FDD: the incoming-call box now shows who is calling (callsign, position and VATSIM CID) and the time it rang. Click the VACS button for a Calls tab (the last 30 calls with time, who, answered or missed, and length; a missed-call count shows on the button) and a "Call someone" tab (everyone VACS lists as online, neighbours first, with search; Call rings them through VACS). You can end a call from the button too. The incoming-call box also has a Decline button, and the Calls tab has a Busy switch that turns new calls away automatically (priority calls can still ring; the button turns amber while Busy is on). Declined calls show in the list. VACS has no official "reject" command, so Decline and Busy ask VACS to end the call. The list is kept in your own browser only. Needs VACS 2.1.0 with Remote Control on, as before. Server deploy needed (web files).
- CPDLC "Prepare in natTrak" now fills the Mach as three digits (.83 is 083), which is what natTrak accepts. The earlier fix sent .83. Server deploy needed (web files).

## 2.7.0 - 2026-11-06
- Plugin: Contact Me now checks that its click reached the callsign on the tag. If not it clicks once more, and if that also fails the FDD shows "Contact Me NOT sent ... click the callsign in EuroScope" instead of a success note. It cannot tell whether EuroScope then sent the message to the pilot. Plugin update needed.
- The aircraft menu now opens over the flight strips only, so the flight plan and natTrak boxes on the right stay visible while you use it. Server deploy needed (web files).
- CPDLC "Prepare in natTrak" now fills the Mach as .85 (was 0.85, which natTrak refused). Server deploy needed (web files).
- Plugin: Contact Me now clicks the callsign on the tag, which is what EuroScope waits for after .contactme (it was clicking the aircraft symbol, so you had to click the callsign yourself). Plugin update needed.
- Plugin: Contact Me - the click on the aircraft now moves onto it first and can use another mouse button: add contactbutton=middle or contactbutton=right to vnaaats.cfg if you do not select aircraft with the left button. Plugin update needed.
- The homepage now has a short video, "See it in action" (about a minute, silent and captioned): FDD for Windows, the One Fits All Program, with real screenshots of the app launching, the display, natTrak, the aircraft menu, CPDLC and EuroScope and the three steps to get started. It plays by itself without sound, has a Pause button, and stays paused for anyone whose system asks for reduced motion. Buttons under it go to Get access, Download for Windows and More videos. Server deploy needed (web files).
- New page vnaaats.com/access, "Get access": who can have access, the four steps (get your key, install FDD for Windows or use a browser, paste the key once, connect to VATSIM on an oceanic position), the positions that open the display, and what to do if the key is not known. It has its own button on the homepage and is first in the Pages menu. Server deploy needed (web files).
- Auto RCL now sends the reminder as a Hoppie telex first when the pilot is online on the Hoppie network (it needs no CPDLC logon and no typing in EuroScope; it does need one oceanic controller signed in to CPDLC on the FDD). If the pilot has not asked for clearance 3 minutes later, or is not on Hoppie, the EuroScope message goes as before. A failed reminder is retried after a minute (was five), up to five tries, and the button shows a "!" with the reason when the last one failed. A flight on the ground (under 100 kt) or below 10,000 ft is never reminded. Server deploy needed.
- Plugin: Auto RCL typing now tries harder to bring EuroScope to the front (up to four attempts), so "click on EuroScope" is needed much less. New experiment backgroundtype=1 in vnaaats.cfg types without needing EuroScope in front at all. Plugin update needed.
- Plugin: a route drawn by right-clicking a callsign is now erased after 10 seconds (routeseconds=N in vnaaats.cfg changes it, 0 keeps it until you click again). Plugin update needed.
- The CPDLC button now has a green dot to show CPDLC is online. Server deploy needed (web files).
- Tidier header: the top of FDD is now three clear rows. Row 1 is your position and name with Position and Settings at the right. Row 2 is the tools (VACS, audio, CPDLC, Auto RCL, alerts), all the same height and style, with Auto RCL shown as an outlined button with an on/off dot instead of a solid red block, and the alerts button at the far right. Row 3 is Show/Group/Sort and the search box as before. Server deploy needed (web files).
- Keys now work however they are pasted: with the "key=" label (as the vnaaats.cfg line and the Gander page show it), in quotes, or with spaces or a line break. Before, pasting "key=1234567.abc..." gave "that key is not valid (unknown)". Server deploy needed; it covers FDD, FDD for Windows and the plugin.
- Instructor, extra and relief callsigns are confirmed to get the same access as the main position, even when others are already signed in on the FDD: NAT_I_FSS and the relief NAT__FSS as NAT_FSS (whole area), CZQO_A_CTR to CZQO_L_CTR (and _DEL, relief CZQO__CTR) as Gander, EGGX_A_CTR to EGGX_L_CTR (and _DEL, relief EGGX__CTR) as Shanwick. No behaviour change: the rules already went by callsign prefix; a test now covers every one.
- New video "FDD for Windows, the One Fits All Program" (about four minutes): what the app brings together, why it beats a browser on Windows, installing it (including the Windows SmartScreen "Run anyway" step), the one-time setup and how updates prompt. It also recommends TrackAudio for the full features. It is on the FDD for Windows page, the install guide, the downloads page, How To Use - Videos and the training page.
- The how-to videos now sit on the pages they belong to: the FDD, natTrak and CPDLC videos in the user manual (sections 3, 8 and 9) and the overview under section 1, the EuroScope loading video in the install guide (step 4), and the VACS and TrackAudio video on the FDD for Windows page. Server deploy needed (web files).
- New page vnaaats.com/videos, "How To Use - Videos": every video in one place (loading vNAAATS into EuroScope, the overview, the four FDD how-tos and the trainee introduction), linked from the homepage menu. Server deploy needed (web files).
- Key sign-ins now close an hour after you leave VATSIM (before, the display stayed open for up to 12 hours). While you are connected on a position it never closes; if the VATSIM list cannot be read it does not close either. After it closes, FDD goes back to "Awaiting an active VATSIM connection" and opens again by itself when you reconnect. VNAAATS_DISCONNECT_SECONDS changes the hour. Server deploy needed.
- Faster sign-in: after you connect to VATSIM, FDD now opens in a few seconds instead of up to a minute. The server asks VATSIM's live lookup (slurper, the same one TrackAudio and VACS use) who your CID is controlling as, and uses the data feed only as a fallback. The data feed is now read every 15 seconds (was 60; the transceivers list stays at 60). Server deploy needed.
- FDD for Windows: the "Homepage" link in the top right of the display is gone in the app (it took the window away from the display and showed "Failed to fetch dynamically imported module"). It is still there in a browser. A page left open across a new version now reloads itself once instead of showing that error.
- FDD for Windows is now the lead on the website: it is the first button on the homepage (the browser display is "Use in a browser"), the download, guide and Windows pages describe the key and the "Awaiting an active VATSIM connection" flow, and the browser sign-in screen suggests the app to Windows users. The browser display still works as before, for example on an iPad.
- API key expiry warning: when the key you signed in with has 30 days or less left, a banner says "Your API key will expire on <date>. Renew by requesting a new API key at vnaaats.com/get-key... Access will be restricted from <date>" (red in the last 7 days). A key that has already expired now says so on the sign-in screen with the same link.
- Sign in with your key: the display now asks for your vNAAATS key (kept in this browser or in FDD for Windows; Settings > App setup stores it too). With a key saved it shows "Awaiting an active VATSIM connection", starts EuroScope, VACS and the audio client (FDD for Windows), and opens by itself, on your position, as soon as VATSIM shows you connected as an oceanic position (NAT_FSS, CZQO_..., EGGX_...). An observer connection does not count. The password sign-in is gone from the display.
- New page vnaaats.com/get-key ("Get your API key", replaces temp-key, which now redirects) for all oceanic controllers, Gander ones included: free, 90 days, no passphrase and no roster check. It carries a stark warning about unauthorised use, needs a ticked confirmation and an email address, and the server records the CID, name, email and IP address with the key (privacy page updated). The key alone does not open the display: you also need that live VATSIM connection. A CID that already has a key is only given a new one while it is connected to VATSIM, so nobody can knock out another person's key. One address can get at most 10 keys an hour. Blocked CIDs (blocked-cids.txt) are refused.
- Blocked CIDs: a CID listed in /var/lib/vnaaats/blocked-cids.txt on the server (one per line, # for notes) can no longer get a key, its keys and FDD password stop working at once, and no change or restart is needed.
- Temporary keys and passwords from the temporary key page now last 90 days (was 7), the same as keys from the Gander Oceanic website.
- Temporary key page (/temp-key): it now also checks the Gander Oceanic roster. A CID that is not certified is refused ("this CID is not certified on the Gander Oceanic roster"), and if the roster cannot be read it says to try again in a few minutes (before, only the shared passphrase was checked).
- The "N alerts" button is now clickable: it jumps to the flight with the warning, outlines its strip and selects it; click again for the next one (suggested by a controller).
- Strip list: each Shanwick Tango route (T9, T13, T16, T213, T290) is now its own group, like the NAT tracks, with its route in the header, instead of one TANGO ROUTES group. Concorde tracks were already one group each. Tango groups come after the NAT and Concorde tracks, before RANDOM.
- EuroScope plugin: the Area Sel box (CZQX / EGGX / BDBX) is gone. It is now one locked area called OCA (the whole oceanic area, what BDBX was), because the CZQX and EGGX visibility ranges were too small. The Select box (Delivery / OCA Enroute / Multi-role) is locked to Multi-role as well. An older saved .asr is forced to both.
- Squawk 2000 is no longer set by the plugin when you track an aircraft (it upset adjacent domestic positions): the plugin setting and its cfg key are gone. Instead every pilot accepted onto CPDLC is automatically sent "SQUAWK 2000 WITHIN 10 MINS OF ENTERING OCA" (VNAAATS_CPDLC_SQUAWK_MSG=off turns it off). Plugin 2.7.0.
- Aircraft menu, Track tab: the Mach box is now required. The faint text in it is the Mach on natTrak, which is used if you leave the box blank; the FL box shows the natTrak level the same way.
- Prepare in natTrak (CPDLC clearance requests): the Mach and level the pilot asked for in the request text (REQ: M0.86 FL400) now fill the natTrak form; Mach was left empty before.
- The TrackAudio chip keeps a fixed width so it no longer moves between RX and TX with long callsigns.
- Quicker response to FDD commands: the plugin checks for FDD commands every second (was 2) and the display checks the result twice a second (was once). The server now logs any request slower than half a second. Server deploy and plugin 2.7.0 needed.
- FDD for Windows now updates itself: at start-up it checks for a newer version of the app, and if there is one asks "Update now / Later"; Update downloads the signed installer, installs it and restarts the app. Also fixes the natTrak window commands (nattrak_open, nattrak_signed_in) not being allowed through the app permissions, which made natTrak open in the browser even in the new app. Everyone needs to install the app once more to get this; after that it updates itself. Server deploy needed (web files).
- FDD for Windows: the app itself does not update by itself, so a copy installed before the in-app natTrak window existed still opened natTrak in the web browser. The natTrak box now notices this, says the app is out of date and offers the download of the new FDD for Windows installer. Server deploy needed (web files).
- CPDLC: if you have a saved Hoppie code, a box now asks "Connect to CPDLC now?" once per visit instead of signing you in by itself, with the note that if another user is already logged in to CPDLC they must log off first. The natTrak notice also says you must be connected to EuroScope / the VATSIM network before connecting to natTrak. Server deploy needed (web files).
- Settings (FDD for Windows): a new "Audio client" box shows whether Audio for VATSIM or TrackAudio is chosen and has a "Change audio client at next start" button. The setup screen then opens the next time FDD for Windows starts, where the audio client can be changed (Cancel undoes it). Server deploy needed (web files).
- FDD for Windows, natTrak sign-in moved: the question about signing in to natTrak no longer appears when you pick a position. Instead the natTrak box on the display shows a notice and a LOGIN button (shown instead of "Open natTrak") telling you to log in with your VATSIM details once you are connected to the network through EuroScope. LOGIN opens natTrak in a window of the app; when you are signed in the window moves on to the pending list and the button becomes "Open natTrak", which reopens that same window. The "Prepare in natTrak" window uses the same sign-in. Needs a new installer build (launcher change) plus a server deploy.
- FDD for Windows: if natTrak answers 403 in the "Prepare in natTrak" window, a red banner now explains that the signed-in account is not an active oceanic controller on natTrak and what to do. Needs a new installer build (launcher change).
- Send reclearance / RCL processed: if the pilot is not logged on to CPDLC (for example they asked for their clearance by telex), the messages are now sent to them as a plain telex instead of failing with "not connected to CPDLC". The window says so before you press Send. Server deploy needed.
- CPDLC: a new oceanic clearance request plays its own rising three-note chime (once per request) instead of the normal message sound. A "chime" tick-box in the clearance requests list switches it off and on (kept on this computer). Clearance requests sent by pilots as a plain Hoppie telex now reach the same list (server), and CPDLC logon is accepted up to 1000 nm from the tracks. Server deploy needed.
- /training: fourth how-to video, VACS and TrackAudio in FDD for Windows. Server deploy needed (web files).
- TrackAudio: the aircraft that is transmitting gets a green box around its row in the flight list while it talks, and the box fades out when it stops. On by default; the tick-box "Highlight the aircraft that is transmitting" in the TrackAudio (headphones) window switches it off and on (kept on this computer). The list also scrolls to the aircraft that starts transmitting if its row is off screen (second tick-box, "Scroll the list to the aircraft that is transmitting", on by default). Needs TrackAudio switched on in the FDD. Server deploy needed (web files only).
- RCL reminder message (RCL REQ Send, Auto RCL, Copy natTrak message) no longer says CPDLC clearance is unavailable: it now asks the pilot to request their oceanic clearance by CPDLC, or via nattrak.vatsim.net, no later than 20 minutes before the oceanic entry point, then "Squawk 2000 upon entering the OCA." Server deploy needed.
- Hidden instructor page /trainee-key (not linked, not indexed): a trusted instructor enters the instructor password (server setting VNAAATS_INSTRUCTOR_PASSWORD, 10+ characters; page is off until it is set), their own name and the student's CID, and gets a plugin key + FDD password for the student that works for 2 hours. It never replaces a longer-lived key for the same CID, and who issued each key is written to the server log. Server deploy needed.
- Homepage: a "Pages" drop-down next to the buttons lists the other pages of the site.
- New /training page for oceanic trainees: the trainee introduction video (area, callsigns, vNAAATS, FDD, CPDLC, natTrak), a before-your-session checklist, how to work a clearance request, and the three how-to videos. Server deploy needed (web files).
- Staged roll-out: the "RCL processed" / "Send reclearance" buttons are OFF until the server setting VNAAATS_CPDLC_RCL_SEND=on is added to /etc/vnaaats.env (then restart). "Prepare in natTrak", the clearance-request list, TrackAudio (off until switched on) and pop-outs are unaffected.
- natTrak clearance flow for CPDLC requests: each request has "Prepare in natTrak" (FDD for Windows opens natTrak with the form filled in and never presses Create; in a browser a box of values to copy), and "RCL processed" / "Send reclearance". The send buttons unlock once the flight is on natTrak, show an editable preview, and send from our Hoppie station: RCL PROCESSED - FLY FLIGHT PLAN ROUTE, or the CLX message (NAT CLRNCE ... FM fix/time MNTN level Mach, SQUAWK 2000 WITHIN 10 MINS OF ENTERING OCA, END OF MESSAGE), plus a contact line for Gander, Shanwick or NAT FSS from your position. Sent state shows who sent it. Server deploy needed; the natTrak window needs the new FDD for Windows installer.
- TrackAudio: new "Last RX" button (callsign, frequency, time and length of each call heard, and your own transmissions), history kept on your computer for 24 hours, no audio recorded. Switch it on from the button; TrackAudio must be running.
- Pop-out windows: the CPDLC window and the TrackAudio history can be opened in their own window (FDD for Windows) or browser pop-up, for another screen.
- CPDLC oceanic clearance requests: a pilot who asks for an oceanic clearance over CPDLC is now told "RCL RECEIVED - STANDBY FOR CLEARANCE" (instead of "UNABLE ... use natTrak") and the request appears in a new list at the top of the CPDLC window, marked "not in natTrak" (red after 5 minutes), "natTrak: pending" or "natTrak: cleared". Server switch VNAAATS_CPDLC_RCL=off restores the old refusal. Server deploy needed.
- CPDLC: clicking a flight level now sends the level message straight away (tick-box "Send on click" under the level buttons switches this off, so the button only fills the message box).
- CPDLC: flight-level quick buttons (FL300 to FL410). Pick Climb, Descend, Maintain or Expect climb, then a level, and the message is filled in. The long list of standard messages is now a small "More standard messages" drop-down.
- CPDLC window redesign: the connected list now shows 10 aircraft before the scroll bar (it was stuck at about two) with a count badge, an auto-accept tag and how long each has been connected; only the latest 10 messages are shown; tidier message cards and header.
- Fix: the Auto RCL "Sending reminder" box could get stuck (after switching Auto RCL off, or if EuroScope never answered) and its Close button did nothing. Released reminders now expire if nothing is typed, switching off cancels them, Close always works, and there is a Stop sending button.
- Auto RCL now asks first (switchable): flights en route to oceanic airspace that need the RCL REQ reminder wait in a list. At most every 5 minutes (and not until 5 minutes after the oceanic controller's session starts) the sending controller gets a box listing them with their entry time and fix, and Send now / Not now / Skip these. While sending, a box says "keep EuroScope in the front and do not change windows". The Auto RCL button flashes and shows how many are waiting. Plugin 2.6.0 also stops typing at once if you switch to another window.
- New "What's new" box: shown once per announced release after sign-in (and any time from Settings > What's new). Notes live in src/typescript/fdd/whatsnew.ts; add an entry at the top for a release worth announcing. Display version 2.6.0.
- VACS call alert: the app setup now explains how to switch on Remote Control in VACS (Advanced Settings, address 127.0.0.1:9600 recommended) and shows a green tick when connected; added to the install guide and troubleshooting.
- FDD header tidied: position, relief and sign out now sit in one "Position" menu; VACS, CPDLC, Auto RCL and alerts are status buttons on the top row; Show, Group, Sort and one "Search or add" box are on the second row.
- Home page: the feature boxes now have a one-line description each and include FDD for Windows and VACS Call Alerts. User manual updated for the new header, VACS call alert and ask-first Auto RCL.
- New VACS call indicator (headphones button): shows when VACS has an incoming call with a pop-up (Accept or Dismiss) and who you are talking to. It listens to VACS on your own computer only (VACS Remote Control must be switched on, default port 9600); on by default in FDD for Windows, optional in a browser.
- The PDF user guide is regenerated from the current install guide and user manual.
- Install guide: more troubleshooting for FDD for Windows (installer blocked, blank window, setup keeps returning, update fails, administrator rights, nothing opened).
- New "FDD for Windows" page (vnaaats.com/windows): what it is, why use it, Windows requirements and a download button. The home page links to it, and the download everywhere now comes from one stable address on this site (vnaaats.com/get/fdd-windows).
- FDD for Windows is now a normal release called "FDD for Windows" (download link on the download page and install guide) instead of the "test build".
- FDD for Windows: the app is now called "FDD for Windows" on the website. The download page puts the app first (plugin-only install under "Not using the app?"), and the install guide is rewritten around the app. The one-time setup is remembered; after that the app opens straight to the display and only asks you when an update is available. The setup shows the how-to video and can be reopened from Settings > App setup.
- vNAAATS app: programs that do not start by themselves after you choose a position now say why (small notice at the bottom), and are tried again next time; programs that ask Windows for administrator rights (Audio for VATSIM can) now start with the normal Windows permission prompt.
- vNAAATS app: also installs the vNAAATS font (vNAAATS.ttf) next to the plugin DLL when it is missing, so the EuroScope screen shows the right letters. The plugin pack now includes the font.
- vNAAATS app: new setup step "Audio client" (Audio for VATSIM or TrackAudio): find its program and it opens by itself when you choose your position, like EuroScope and VACS.
- CPDLC window: connected aircraft are now a list down the left (with unread counts), the window can be dragged wider or narrower (remembered), standard messages are grouped (Level / Contact / Replies), Unable / Standby / Roger / Reply are proper buttons, and Force log out moved into a "More" menu.
- Aircraft menu / filter bar: more room between the buttons at half-screen width; removed a "Default" button that did nothing (the right-hand one still resets the filters).
- Aircraft whose tracking controller has logged off now show as untracked, so the menu says "Track" and not "Update" (server).
- vNAAATS app: "Get VACS" now opens the VACS website (vacs.network).
- vNAAATS app: now uses the vNAAATS logo as its icon (program file, installer, taskbar and window).
- vNAAATS app: "Find VACS" now says what it is doing (and when nothing was chosen); "Get VACS" shows an error and the address if it cannot open your browser; messages from Update now no longer vanish.
- New "Code signing policy" page, an app section on the download page and app wording on the privacy page (needed to apply for free code signing).
- vNAAATS app: "Welcome to vNAAATS" opening animation with a short radio-style sound (jet, "Cell Cal, Alpha Bravo Charlie Golf", SELCAL tones, chime).
- vNAAATS app: EuroScope and VACS now open by themselves once you choose your position (tick boxes on the setup screen replace the Open buttons).
- vNAAATS app: natTrak and Get VACS links now open in your normal browser (they did nothing inside the app).
- Aircraft menu: back in the middle of the screen (the stacked menus had moved it to the top).
- vNAAATS app: fixed "Command status not allowed by ACL" (the app now explicitly allows its own commands for vnaaats.com pages).
- vNAAATS app: if the app does not answer, the setup screen now says why (after 15 seconds) and offers Try again / Continue anyway instead of staying on "Checking...".

## 2.5.2 - 2026-10-31
- Aircraft menu: if a menu is open and you click another aircraft in EuroScope, that aircraft's menu opens above it, so you can work on up to 3 at once (the oldest closes when a fourth is picked). Each has its own Close button.
- Aircraft menu, Track tab: you can press Track without a flight level or Mach (blank keeps what is already set; the plugin takes EuroScope's own figures). Once you are tracking the aircraft the tab and button say Update. "SELCAL test (copy)" is now "SELCAL Check" and sends .selcal to EuroScope (needs autotype=1). The plugin part needs the next plugin version.
- Aircraft menu, Supervisor tab: "Copy .wallop" also sets the aircraft's note to WALLOPED (in front of any note already there).
- Flights that filed a NAT track which is not in use today (for example NATE when there is no track E) now appear on the display as random-route (RR) flights instead of being missing. Server change only.
- Windows now open and close with a short animation: the CPDLC window slides out slowly and fades, and the other windows (settings, relief, aircraft menu, flight plan edit, position reports) fade and glide in and out.
- Close, Sign out and Change are now proper buttons (they were underlined text), including "Sign out of CPDLC" and "Close" in the CPDLC window. The CPDLC window also has a vertical Close tab on its left edge.
- Sign-in: tick "Remember me on this computer" to save your name and password (in the vNAAATS app they go in the Windows Credential Manager; in Chrome, its own password manager), then sign in with one click. "Forget the saved sign-in" removes it.
- vNAAATS app (test build): a small Windows program that opens this display and, on start-up, checks your EXOCO folder, updates an old plugin DLL, saves your key into vnaaats.cfg and starts EuroScope and VACS. The normal browser display is unchanged.
- Squawk 2000 is now given as soon as you start tracking an aircraft (plugin), not when the clearance is sent. Domestic reassign it when the aircraft is back in radar service. Aircraft you were already tracking when EuroScope started are left alone.
- vNAAATS app: the setup check also installs the current ICAO_Airlines.txt next to the plugin DLL and replaces an old one, in the same Update button as the plugin.
- Circle in EuroScope: if the circle does not appear, a yellow note next to "Circle: ON" now says why (EuroScope not answering / plugin older than 2.5.0 / aircraft not on your radar). The plugin no longer needs a flight plan to draw the circle.

## 2.5.1 - 2026-10-31
- Relief button: when another controller takes over your position, press Relief, choose who is taking over (a relief callsign works too) and confirm. Every aircraft you track is handed to them in EuroScope and they start tracking it (needs the new plugin on both sides). Aircraft on CPDLC are told "There is a controller change in progress which requires you to re log into the CPDLC stations once you receive a log off message" and are logged off once the new controller has them.
- natTrak sign-in box: now shown every time you choose a position (each controlling session), not just the first time in a browser.

## 2.5.0 - 2026-10-31
- CPDLC: a "Log off pilot" button in the drawer logs the selected pilot off CPDLC from your station. A pilot who has only just logged on no longer flashes or pings: only a request or a reply does.
- natTrak PENDING: requests that were already waiting when you opened the display (and anything arriving in the first minute) stay in the box but do not flash or ping.
- Shanwick Tango routes: the "CPDLC required" wording is gone and the routes are grouped Northbound, Southbound and Bi-directional.
- Flight Plan window: narrower, so it fits at half screen without a sideways scroll bar.
- Clicking an aircraft on the FDD circles it in white in EuroScope for 3 seconds (needs plugin 2.5.0; "Circle: ON/OFF" next to Audio, or highlight=0 in vnaaats.cfg).
- Plugin 2.5.0: after typing .contactme the plugin clicks the aircraft for you (autoclick=0 turns it off).
- Settings button: choose the plugin options (autotype, autoclick, circle, retrack, squawk, remote log) on the FDD. Your EuroScope writes them into vnaaats.cfg within about 2 minutes and tells you to close and reopen EuroScope. Needs a personal key or VATSIM sign-in.
- CPDLC: tick "Remember my code on this computer" and the Hoppie code is kept in this browser only and used to sign in automatically ("Forget the saved code" removes it).
- natTrak PENDING: requests for aircraft tracked by ENOB (Bodø Oceanic) are ignored.

## 2.4.1 - 2026-10-29
- Flight strip picked in EuroScope: a thick black ring with a white inner edge appears for about half a second, then shrinks to a thin ring and stays. It stands out on blue and yellow strips, and pulses again if you click the same aircraft again.
- Download page: new video showing how to load vNAAATS into EuroScope (profile, sector file, plugin, display, ASR file).
- Download page and guide: the sector files now link to the official AeroNav package (files.aero-nav.com/EXCXO) instead of a zip hosted here. The page also offers ICAO_Airlines.txt (updated, AIRAC 2611) and the current example config.
- Plugin: the cursor latitude/longitude readout (and the ruler/QDM tool) now use the radar window's own pixels, so the longitude is correct when EuroScope is not full screen (it showed e.g. E30 over 30W).
- Plugin: the selected aircraft is shown at the bottom left of the radar with its radio callsign, e.g. BAW227 (Speedbird), read from ICAO_Airlines.txt next to the DLL. No change to the FDD.

## 2.4.0 - 2026-10-29
- SELCAL: any four letters are accepted (VATSIM pilots are not limited to the real-world letters) and the warning about letters is gone. A SELCAL filed in the VATSIM flight plan remarks (SEL/ABCD) now fills the SELCAL box for you.
- CPDLC drawer: only the current logon is shown (never more than 6 hours); days-old messages are no longer listed.
- Server 2.4.0: a pilot tuned to a frequency that a far-away controller also uses (for example Cairo Ground on 121.900) is no longer shown as talking to that controller.

## 2.3.0 - 2026-10-29
- Server 2.3.0 gives the plugin the VATSIM-filed route of aircraft nobody has handled yet (new /PluginRoute), but only when it looks right: Europe to North America must run westbound, North America to Europe eastbound, and both ends on one side of the Atlantic is refused. Needs plugin 2.3.0. No change to the display.

## 2.2.2 - 2026-10-29
- Server 2.2.2: Discord alerts from the admin log. Set VNAAATS_ADMIN_WEBHOOK in /etc/vnaaats.env: plugin errors post to that channel with @here (grouped, repeats held back for 15 minutes), and a plain summary posts every 6 hours (VNAAATS_SUMMARY_HOURS). Warnings never ping. No change to the display.

## 2.2.1 - 2026-10-29
- Server 2.2.1 works out estimated times for every aircraft in the VATSIM feed that nobody has handled in the plugin yet (from its position, heading and ground speed, straight along its route), so the fix columns under each track are no longer blank. Times are rough (no wind) and are replaced by the plugin's own times as soon as a controller handles the aircraft. Aircraft on the ground or still climbing get none. No change to the display itself.

## 2.2.0 - 2026-10-29
- No change to the display itself. The server gains the admin log (/admin/log) fed by plugin 2.2.0.

## 2.1.0 - 2026-10-29
- Flight plan window: when an aircraft's Type shows NOFP (or is blank) the Type box is outlined in yellow and clicking it opens the whole flight plan in a window in the same layout as EuroScope's Flight plan setting dialog (flight rules, aircraft data, departure, destination, alternate, level, TAS, departure time, enroute and fuel times, route, remarks). Only the controller tracking the aircraft can save; everyone else sees it read only. Saving shows what will change and asks you to confirm, then EuroScope sends the amended plan to the pilot. Needs plugin 2.1.0.

## 2.0.5 - 2026-10-29
- Flight Plan panel: the plugin's "AIRCRAFT" placeholder (present position, when a flight has no route) is no longer shown as a route fix, so it no longer triggers "AIRCRAFT is not a fix name".

## 2.0.4 - 2026-10-28
- After you send TRACK (or release / transfer) from the aircraft menu, the strip list now refreshes again 3 and 6 seconds later, so the headset icon and tracker update without clicking a second time.

## 2.0.4 - 2026-10-28
- After you send TRACK (or release / transfer) from the aircraft menu, the strip list now refreshes again 3 and 6 seconds later, so the headset icon and tracker update without clicking a second time.
- Download page: the sector pack, guide PDF and intro video links no longer show "Not found" when clicked (the page was treating them as page links); they now download directly.

## 2.0.3 - 2026-10-27
- Removed the "N min from <callsign>" warning (same track, same level, entering within 10 minutes). It compared estimated entry times only, so it could flag aircraft that were miles apart; judging separation is the controller's job. The "level is not one of the levels for track X" warning stays.
- Flight Plan panel: a warning (for example "FL330 is not one of the levels for track V") is now a solid yellow banner at the top of the panel instead of small text at the bottom, and the panel grows to fit instead of scrolling.
- Flight Plan panel: Datalink moved to the Spd / FL row so the panel fits without side scrolling, and it now reads "Logged on" (green) or "Not logged on" (faded red) instead of "CPDLC on" / "No CPDLC".
- Filter boxes are now TRKD, EB, WB, RR and TANGO (HL / LL and the ALL TK / RR buttons are gone). RR shows random routings only and TANGO the Shanwick Tango routes only; ticking both shows both kinds.
- Shanwick Tango routes (T9, T290, T213, T13, T16) are now on the list in one group, TANGO ROUTES (each strip shows its route name and fixes), below the NAT tracks (and Concorde tracks) and above RANDOM. A flight that files one of these routes (the route name with one of its fixes, or both of its fixes) appears on the group automatically; they are also listed in the Tracks drawer under "Shanwick Tango routes" with their rules: T9 southbound only, even levels FL300-400; T290 northbound only, odd levels FL290-410; T213 both ways; T13 northbound; T16 southbound. A level that does not belong to the route (T9 and T290) shows the usual "not one of the levels" warning.
- Northbound Tango flights count as EB and southbound ones as WB for the EB / WB filter.
- Tango flights are Shanwick's: a Gander (CZQO_) position does not list them unless it is tracking them. The 30W neighbour rule does not apply to them.

## 2.0.2 - 2026-10-26
- Flights that are handed off (an oceanic controller stopped tracking) or past their exit point now stay on the list for 15 minutes, drawn faded.
- If you are signed in as a Gander (CZQO_) or Shanwick (EGGX_) position, flights of the other OCA that are 30 minutes or less from 30W are also listed, as normal. Flights that have crossed 30W to the neighbour stay 15 minutes, faded. Other positions (NAT_FSS ...) see everything as before.
- CPDLC: "Force log out a CPDLC callsign..." in the CPDLC drawer. Two warning steps (type the callsign, then type LOG OUT); the station is cleared and nobody can sign in to it for 3 minutes.
- Auto RCL (server 2.0.1): never sent to aircraft already inside or through the oceanic area; waits 5 minutes after an oceanic controller comes online; flights already at/in the OCA at that moment are never reminded.

## 2.0.1 - 2026-10-26
- New filter boxes replace PST / FaD / WST / TERM: TRKD (flights you are tracking at your position), EB, WB, HL (above FL340) and LL (FL340 and below). Nothing ticked shows everything; the groups (tracked, direction, level) narrow each other and within a group either box counts. The HL / LL buttons are gone (they are now boxes); ALL TK and RR stay.

## 2.0.0 - 2026-10-26
- The ready-made sector pack (Gander sector files, plugin 2.0.0, vNAAATS radar screen and profile) can be downloaded from /download and is mentioned in the guide.
- First full release of vNAAATS V2 (server 2.0.0, plugin 2.0.0). The display, server and plugin now share the version number 2.0.0; no features changed from 0.20.0 / 0.21.0 / 1.5b23.

## 0.20.0 - 2026-10-26
- Concorde tracks (server 0.21.0): SM (westbound), SN (eastbound), SO (overflow) and SP (Caribbean) are listed in a "Supersonic (Concorde)" group in the track panel, from the Gander Oceanic SOPs (Annex B 1.1.2). A Concorde that files their points (SM20W, SN30W ...) or the same coordinates is put on its track and in its own group. They are web display only: EuroScope is not sent them.
- Block level: flights on a Concorde track show the block level (B470-600) instead of a single level on the strip, and "Block FL470-600" in the aircraft menu and track panel.
- Half-degree points are no longer shown as whole degrees: 5230/30 and 5230N03000W stay 5230/30 (52 degrees 30 minutes). ARINC 424 forms N5020 (50 30N 020W) and 5020N (50N 020W) are understood too.

## 0.19.0 - 2026-10-25
- Data protection (server 0.20.0): view-only mode ("Just watch" and the Observer position) is gone. The whole page is covered until you have signed in and chosen a position, and the server sends no flight, natTrak or network traffic data to anyone who has not. Signing out or choosing "change" clears the screen. If a sign-in runs out the sign-in screen comes back.
- The download page now has the intro video and the user guide as a PDF. Guide and manual updated: key and sign-in come from ganderoceanic.ca/my/vnaaats, new aircraft menu order.
- Server: video and PDF files are served with byte ranges so they play on phones.

## 0.18.7 - 2026-10-24
- "Beta" wording removed ahead of v2.0: the header says "Version", the plugin download page is now /download (the old /beta address redirects there so older plugins still work), and the homepage button and CPDLC tile no longer say beta.

## 0.18.6 - 2026-10-24
- Aircraft menu: buttons reordered (Track, Transfer, Release Tag, SELCAL, CPDLC, Note, Contact Me, RCL REQ, Hide, then Supervisor). "Untrack" is now "Release Tag". The track ID the aircraft is on shows in the menu heading. On the Track tab the Track aircraft button is on the left and the SELCAL test button sits under the SELCAL box.

## 0.18.5 - 2026-10-24
- iPhone and iPad: "Add to Home Screen" now gives the vNAAATS icon and name and opens full screen like an app (Safari: Share, then Add to Home Screen).

## 0.18.4 - 2026-10-24
- Server 0.19.6: the shared beta key and the shared FDD password can now be switched off (VNAAATS_SHARED_KEY=off, VNAAATS_SHARED_PASSWORD=off in the server settings). Personal keys and passwords keep working, and the sign-in screen is still shown when only personal passwords exist.

## 0.18.3 - 2026-10-24
- Personal keys (server 0.19.5): a key is available to anyone who is certified (endorsed) on the Gander Oceanic roster. Active status no longer matters.

## 0.18.2 - 2026-10-24
- Automatic RCL REQ reminder (server 0.19.4): only sent while the flight is 20 to 45 minutes from its oceanic entry point. Natrak refuses a new request closer than 20 minutes, and a flight already past its entry point (or through oceanic airspace) needs none. With no times on the flight, the distance and speed are used for the same 20-minute rule.

## 0.18.1 - 2026-10-23
- Contact me: the time it was sent is shown in the Flight Plan panel ("Contact me sent at 1854z (12 min ago)", red once 20 minutes pass with no track) and in the strip's tooltip.

## 0.18.0 - 2026-10-23
- The FDD can be installed as an app (server 0.19.3): in Chrome or Edge use the install icon in the address bar. It opens in its own window with its own icon. Nothing is stored for offline use, so it is always the newest version.

## 0.17.5 - 2026-10-23
- Privacy page: contact email info@vnaaats.com, why data is used, how long it is kept, where the server is, and your rights (GDPR-style, for everyone).

## 0.17.4 - 2026-10-23
- Privacy page: says the roster check covers the oceanic controllers of Gander Oceanic, VATSIM UK and Virtual New York ARTCC (all listed on the Gander roster).

## 0.17.3 - 2026-10-23
- The privacy page (/privacy) is now a proper page of the site. Before, opening it from a link inside the site gave "Not found: /privacy". It now also describes personal keys, the roster check and the re-track memory.

## 0.17.2 - 2026-10-23
- Re-track after a crash (server 0.19.2, plugin 1.5b20): only if you are back within 5 minutes, and not if someone with a different name has signed in on the FDD at your position.

## 0.17.1 - 2026-10-23
- Server 0.19.0 + plugin 1.5b19: if EuroScope crashes or you lose your connection, the plugin tracks your aircraft again about 20 seconds after you reconnect (within 5 minutes, never an aircraft another controller has taken, and not if a different name has signed in on the FDD at your position). retrack=0 in vnaaats.cfg turns it off.

## 0.17.0 - 2026-10-23
- Contact me sent from the FDD (server 0.18.0): the aircraft's callsign cell turns yellow. If 20 minutes later no oceanic controller is tracking it and it is still in oceanic airspace (by its route times), it turns red. It clears as soon as an oceanic controller tracks the flight (or after 4 hours).

## 0.16.0 - 2026-10-23
- Click an aircraft in EuroScope and the FDD follows: its strip is outlined in yellow, shown on the list even if the time window, a filter, the search box or Hide would have kept it off, scrolled to the middle and becomes the selected aircraft (Flight Plan panel). Needs plugin 1.5b18 and server 0.17.0, and you must be signed in to the FDD with the same position callsign as your EuroScope.

## 0.15.0 - 2026-10-23
- NAT track in the filed route (server 0.16.0): a route such as "... HOIST NATF GOMUP ..." is now checked against today's tracks. NATF is replaced by track F's fixes between the filed entry and exit fix (or the whole track if only one end is given), the strip gets the oceanic coordinates and sits under that track. A NAT letter with no active track is dropped. Applies to flights from the VATSIM feed, flights added by callsign, and flights sent by the plugin.

## 0.14.2 - 2026-10-23
- Server 0.15.1: the server now reads the Gander Oceanic roster feed (ganderoceanic.ca/api/roster) itself. A personal key is only issued to a CID that is certified and active, and every 6 hours keys of members who have dropped off are withdrawn. A broken or empty feed never withdraws anything.

## 0.14.1 - 2026-10-23
- Personal keys and passwords (server 0.15.0): each certified, active controller requests their own plugin key and FDD password from their myCZQO page on ganderoceanic.ca ("vNAAATS key"). Keys last 90 days and stop working if the controller leaves the roster. Sign in on the FDD with your name or CID and that password. The shared key and password still work for now.

## 0.14.0 - 2026-10-23
- Automatic RCL REQ reminder (server 0.14.0, on by default): a flight with no natTrak request, within 45 minutes of its oceanic entry estimate or within 200 nm of a fix on its route, is sent the RCL REQ message automatically, typed in by an online oceanic controller's EuroScope (needs plugin 1.5b13+ and autotype=1). Retries after 5 minutes (3 tries). "Auto RCL: ON/OFF" in the controls bar switches it for everyone.
- New "Note" tab in the aircraft menu to set the scratchpad note. The flight plan panel scrolls when the window is short, and its Note box is labelled plainly "Note".
- The example config now has autotype=1.

## 0.13.1 - 2026-10-23
- CPDLC: signing in no longer brings up old messages that were waiting at Hoppie. Unread now counts only aircraft that are logged on, and starts at zero for each new sign-in. Sending a reply marks that aircraft's messages as read, so the flashing stops. Needs server 0.13.1.
- After you pick a position for the first time in a browser, a message explains the one-off natTrak sign-in and opens nattrak.vatsim.net in a new tab, where you press Sign in yourself.

## 0.13.0 - 2026-10-23
- New user manual at /manual: every feature of the display and the plugin, with a contents list and a step-by-step shift. Linked from the install guide and the download page.

## 0.12.0 - 2026-10-23
- Note (scratchpad): a "Note" box on the flight plan panel (up to 15 characters). It is the EuroScope scratchpad, so it shows under the tag in EuroScope and goes with the aircraft to the next controller. Notes typed in EuroScope show here too.
- CPDLC: when a pilot logs on, the alert sound plays once, their callsign flashes in the CPDLC window and on the strip, and the CPDLC button flashes ("new logon") until you look at that aircraft.
- Contact Me: EuroScope's .contactme takes no callsign (it works on the aircraft you click), so Send now selects the aircraft in EuroScope first. Copy gives plain ".contactme".
- Track now also accepts a handoff that is being offered to you (needs plugin 1.5b15).

## 0.11.4 - 2026-10-22
- Two downloads: the download page now gives just the plugin DLL for people updating; the install guide has the full first-time pack (zip).

## 0.11.3 - 2026-10-22
- New install guide at /guide (linked from the download page), with the AeroNav Gander package link and a download button for the newest plugin pack.

## 0.11.2 - 2026-10-22
- The aircraft menu "NatTrak" tab is now "RCL REQ" (the clearance-request reminder message).

## 0.11.1 - 2026-10-22
- Flight plan panel: ACID and Datalink boxes narrower so the ATC box is not cut off.

## 0.11.0 - 2026-10-22
- "Remove" is now "Hide": it hides the strip for you only (this browser, 12 hours). Nobody else's display changes. Bring a strip back from the "Hidden" list in the top bar or by typing its callsign in Add callsign.
- Sector and State boxes merged into one "ATC" box: the callsign of the controller tracking the flight (green), or who the pilot is tuned to on VATSIM (oceanic green, domestic pale green), red UNICOM, or red NONE.

## 0.10.2 - 2026-10-22
- The "Entry time" box is now labelled "Entry".

## 0.10.1 - 2026-10-22
- Flight plan panel: Dest now sits next to Depart; "Etd" replaced by the editable "Entry time" (time at the oceanic entry fix); SELCAL moved to the Route row beside the route box.
- State box now shows CTL when an ATC position is tracking the flight, "--" otherwise (it used to show a fixed "UC").

## 0.10.0 - 2026-10-22
- Remove a strip: aircraft menu > Remove, with a warning first. The strip stays hidden for 12 hours unless someone adds it again.
- Add a strip: type a callsign in "Add callsign" (top bar) and press Add. The flight is looked up on VATSIM and stays on the display.
- Entry time: edit the "Entry" box in the flight plan panel and all the other fix times move by the same amount.

## 0.9.10 - 2026-10-22
- Flight plan panel: removed the blue callsign box and the blue route/times list (the Route (edit) box now uses the space).
- "Datalink" now means CPDLC: green "CPDLC on" when the pilot is logged on to the vNAAATS CPDLC station, red "No CPDLC" otherwise (it used to say Connected when a natTrak request existed).

## 0.9.9 - 2026-10-21
- A flight tracked by an oceanic controller (CZQO, EGGX, NAT_FSS ...) is never hidden by the traffic window: its strip stays until it is untracked and for 5 minutes afterwards. (The 5 minutes is counted by the open browser page, so a page refresh restarts the count.)

## 0.9.8 - 2026-10-21
- Headset icon: aircraft that are online but not on any controller or UNICOM now show a red crossed-out headset ("Not tracked by any controller").
- Transfer list only offers the stations in the TopSky list (topsky_cpdlc.txt), not every controller online. Needs server 0.11.1. With none online the Transfer tab says "No adjacent ATC - Send to UNICOM".

## 0.9.7 - 2026-10-21
- Headset icon now shows who the pilot is talking to, taken from the VATSIM radio frequency they have tuned: bold green = oceanic controller, faded green = domestic controller, orange = UNICOM 122.800. Hover shows e.g. "Tracked by NAT_FSS (133.500)". If VATSIM has no radio info it falls back to who is tracking the aircraft in EuroScope. Needs server 0.11.0.

## 0.9.6 - 2026-10-21
- "Group" now also has "by flight level": flights are grouped under FL400, FL380, ... highest first, each heading showing how many aircraft.

## 0.9.5 - 2026-10-21
- Tracks panel: the validity time is shown once on the heading ("Westbound 1130-1900z") instead of on every track. Each track is two lines: its name and fixes, then its flight levels. (Also fixed minutes 09 being shown as "9".)

## 0.9.4 - 2026-10-21
- Strip list rebuilt on one grid shared by every strip and header row: all fix times (including the exit fix) always show and line up under their fix names, at any window width. The columns scale with the list text, and the dead space between callsign / route / level is gone.

## 0.9.3 - 2026-10-21
- The tracking controller is now a headset icon (hover: "Tracked by NAT_FSS"). Flights cleared on natTrak show a clipboard-tick icon instead of the word NATTRAK (hover: "RCL processed at 1613z (natTrak)"; natTrak does not currently say which controller processed it, so the name only shows if natTrak starts sending it).
- Aircraft type and the tracking icon have their own space, so they no longer overlap; long rows are clipped instead of running into the right-hand column.

## 0.9.2 - 2026-10-21
- SELCAL is checked against the 16 SELCAL letters (A-H, J-M, P-S). A red warning in the menu says which letters are not allowed, e.g. "SELCAL cannot use W".

## 0.9.0 - 2026-10-21
- "Send" buttons for SELCAL test, Contact me and the natTrak message: the plugin (1.5b4, with `autotype=1` in vnaaats.cfg) brings EuroScope to the front and types the command into its command line. If that is switched off or Windows refuses, the command is copied instead and the menu says so. Supervisor stays copy-and-paste.

## 0.8.0 - 2026-10-21
- NatTrak tab in the aircraft menu: copies the EuroScope message (.msg CALLSIGN Hello, you will soon be entering oceanic airspace...) and "I have sent it - mark with red *" puts a red * next to the callsign on the strip (and, with plugin 1.5b3, on the EuroScope tag). The * clears by itself when the pilot requests clearance on natTrak or an oceanic controller (CZQO, CZQX, EGGX, NAT, BIRD, KZWY, LPPO, ENOB) tracks the flight. "Remove mark" clears it by hand.

## 0.7.5 - 2026-10-21
- Strip columns now have fixed widths (departure/arrival, level, Mach, each ETA) and the track header row uses the same widths, so level/Mach and the fix names no longer run into each other and the times line up under their fixes. The tracking controller (e.g. NAT_FSS) is no longer cut off.

## 0.7.4 - 2026-10-21
- Flights whose pilot is no longer on the VATSIM network are hidden (when the VATSIM feed is working). The selected flight, CPDLC-connected flights and pending natTrak requests still show. If the feed is unavailable, nothing is hidden for this reason.

## 0.7.3 - 2026-10-21
- Flights with no times at all are now judged by where the pilot is (live VATSIM position): they only show when within 200 nm of a fix on their route. If the pilot's position is not known they still show. (Server 0.9.1 sends the distance.)

## 0.7.2 - 2026-10-21
- Route can be amended in the flight plan panel ("Route (edit)"). Latitude/longitude fixes must be two numbers / two numbers (51/20); 51N20W and similar are refused with a red warning as you type. Fixes you keep keep their times; new fixes have none. The change is on the display and server only - EuroScope's own flight plan is not changed.

## 0.7.1 - 2026-10-21
- Traffic window: by default the strip list only shows flights within 60 minutes of their oceanic entry estimate, until 5 minutes after their exit estimate. A "Show" box in the top bar switches to all flights (remembered in your browser) and a count shows how many are hidden. Flights with no times, the selected flight, CPDLC-connected flights and pending natTrak requests always show.

## 0.7.0 - 2026-10-21
- Click a callsign for the aircraft menu: Track (level, Mach, SELCAL), Untrack (asks to confirm), Transfer (online controllers), SELCAL, Contact me, Supervisor request (with a "No Contact" quick text), CPDLC, and Position reports (Concorde only).
- Track, Untrack and Transfer are sent to your EuroScope (plugin 1.5b1 or newer) and the result is shown in the menu.
- SELCAL test, Contact me and Supervisor copy the EuroScope command (.selcal / .contactme / .wallop) to paste into the command line, because plugins cannot run those themselves.

## 0.6.0 - 2026-10-21
- Concorde (type CONC) position reports: a "Position reports" button in the flight plan panel opens a table of every route fix with Calc, Est and Actual times (four digits, typed in by the controller; "now" fills the current time). Typed times replace the calculated times on the strip.
- A Concorde flashes (strip, flight plan button, red "overdue" count in the top bar, and the row in the table) when the next fix's time passed more than 3 minutes ago with no reported time.
- Mach is shown with three digits (M084, M200) so Concorde's Mach 2.00 displays correctly; the server now accepts Mach up to 2.99.

## 0.5.0 - 2026-10-21
- CPDLC sound for messages from pilots (your own sound file), instead of the beep.
- "Standard messages..." list in the CPDLC drawer (the TopSky list) and a UNICOM button (asks to confirm): sends "THERE IS NO FURTHER ATC AVAILABLE. SERVICE TERMINATED. MONITOR ADVISORY ON 122.800", logs the pilot off when they answer WILCO/ROGER and releases the tag in EuroScope.

## 0.4.0 - 2026-10-21
- New page /beta: always links the newest plugin beta download, with install steps. Homepage has a "Download plugin beta" button.
- CPDLC: aircraft connected to CPDLC show their callsign in brackets, e.g. [BAW123], on the strip and in the flight plan panel.
- New CPDLC drawer (button in the info bar, with unread count): connected aircraft, message thread, quick replies (UNABLE / STANDBY / ROGER), templates, send. Sound alert on new messages. Needs a controller position to send.
- Each controller signs in to CPDLC with their own Hoppie code (typed in the drawer, kept in server memory only). Stations: CZQO = CZQX, EGGX = EGGX, NAT_FSS = NATX.

## 0.3.1 - 2026-10-21
- Homepage: "Version 2 - Modernised by Gary Thomas" credit, copyright line updated (original (c) Andrew Ogden 2020-2021 kept, Version 2 (c) Gary Thomas 2026), Discord button removed, plugin box links to the Version 2 project, new "Dedicated CPDLC Interaction - coming soon" box.

## 0.3.0 - 2026-10-20
- Controller login (password now, VATSIM login when switched on) and a position screen (CZQO_CTR, EGGX_CTR ...). "Just watch" still works with no login.
- Level, Mach, track and SELCAL can be edited in the flight plan panel; the change is saved on the server and picked up by the plugin, including the open flight plan window.
- "Last change HHMMz by POSITION (name)" in the flight plan panel and a pencil on strips changed in the last 10 minutes.
- Warnings: same track + level entering within 10 minutes, or a level that is not on the track.
- Search box, group by track or entry fix, sort by ETA / callsign / level / last changed.
- Header shows both the display version and the server version.

## 0.2.2 - 2026-10-20
- Every route waypoint is shown as four digits, 52/50, whatever format the flight plan used (52N050W, 5230N05000W, 4545N ...); minutes are dropped (4730N05000W shows as 47/50). Random-route strips are now a single line.

## 0.2.1 - 2026-10-20
- natTrak alerts can be switched on/off separately: Visual (flashing, tab title) and Audio.
- Choice of alert sound: Ping, Chime or Beep (click Tone to cycle; plays a preview).
- Clicking a pending request (box row or its flashing strip) opens natTrak in a small pop-up window on that track's pending list.

## 0.2.0 - 2026-10-20
- Runs against the own vNAAATS server (old api.vnaaats.net backend is gone).
- Fixed "No data on remote" never clearing, and the wrong "updated recently" check.
- Strip text scales with the window width (no more overlapping columns on narrow windows).
- Working HL / LL / ALL TK / RR filter buttons and Default reset.
- Working PST / FaD / WST / TERM checkboxes (interpretation shown as tooltips).
- Oceanic-bound flights from the public VATSIM data feed are shown alongside plugin flights.
- natTrak Information panel connected to the public natTrak API.
- natTrak request box (PENDING / CLEARED), flashing strips and a ping sound for new pending requests.

## 0.1 - original
- vNAAATS-web as published by the vNAAATS team (Apache-2.0).
