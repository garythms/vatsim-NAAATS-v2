# FDD Developer

FDD Developer is the FDD for Windows app built with the `developer` feature. It is for testing the display with something other than EuroScope
(for example the vNAAATS Bridge plugin for vatSys). It is a separate install, so the normal app is not touched.

## What it does differently

- Its own name (FDD Developer), install folder and saved data (`net.vnaaats.app.developer`), so its sign-in does not share anything with the normal app.
- It never updates itself, and never offers the normal app's updates.
- It does not make the app's own "before you start" checks: the plugin version and airline list, the sector pack, the access key, and the first-run setup screen.
  The display opens straight away.

## What it does NOT skip

The server makes its own checks and nothing in an app can skip them: signing in with VATSIM, the oceanic rating, and a live controller position on VATSIM
(connect to VATSIM on your position first, for example with vatSys). The plugin's own access key is also checked by the server for plugin calls.

## Build

GitHub > Actions > "Build FDD Developer" runs on every push to the `fdd-developer` branch (or press Run workflow). The installer is in the run's
Artifacts (`FDD-Developer-windows`), kept for 30 days. It is not a release.

By hand (Windows, with Rust and the Tauri CLI): `cd launcher/app/src-tauri` then `tauri build --features developer --config tauri.developer.conf.json`.
