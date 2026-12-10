# SmartGov Insight — GPS Evidence (Android Termux prototype)

## Install (Android only)
Install Termux from https://f-droid.org/packages/com.termux/ or https://github.com/termux/termux-app/releases (not the outdated Play Store build). Download the ZIP to Downloads and extract it using the Android Files app, or follow the commands below.

In Termux:
```sh
pkg update && pkg upgrade -y
pkg install python python-pillow unzip -y
termux-setup-storage
cd ~/storage/downloads
unzip smartgov-gps.zip -d ~/smartgov
cd ~/smartgov/smartgov-gps
python -m pip install Flask
export SMARTGOV_OFFICIAL_PIN='choose-a-private-pin'
python app.py
```
Open Chrome: http://127.0.0.1:5000 (same phone only). If `python-pillow` is unavailable, try `pkg install python-pillow` after `pkg update`, or `python -m pip install -r requirements.txt` (Pillow may require native build dependencies on Termux). Flask's built-in server is local development only.

Grant Chrome Camera and Location permissions in Android Settings > Apps > Chrome > Permissions, enable Precise Location, enable device Location, and allow site prompts. Camera input opens the Android camera chooser; gallery input opens the file picker. If a browser blocks geolocation on HTTP, use 127.0.0.1 rather than a LAN IP; localhost is generally considered a secure context. For remote devices, use HTTPS with a trusted certificate, not an exposed Flask development server.

## Demo
1. On Vendor page select SG-001 / Site Inspection.
2. Tap Get Current GPS and accept permission. If accuracy is poor, move outdoors and retry.
3. Tap Use current GPS as demo worksite, then Save demo worksite.
4. Capture or select an image and tap Save Evidence & Verify.
5. Open Government Review, sign in with the environment PIN, select evidence, and approve, reject, or request new evidence.
6. Refresh the page to confirm SQLite persistence and audit history.

## Policy
Missing GPS or missing worksite => NEEDS_REVIEW. GPS accuracy >50m => NEEDS_REVIEW, even if outside radius. Otherwise distance > radius => LOCATION_MISMATCH. Otherwise => LOCATION_VERIFIED. Official review changes status to APPROVED, REJECTED, or RESUBMISSION_REQUIRED. No action completes a milestone.

## Security and limitations
Local demonstration only. Worksite settings are vendor-editable for convenience and **must** be locked to government project records in production. The demo has a single seed vendor and project; official authentication uses a process-environment PIN, not enterprise identity. Vendor evidence listing and media are not access controlled; do not store real sensitive government or personal data. No spoofing detection, signed camera attestation, anti-replay verification, offline reverse geocoding, or EXIF provenance guarantees. Gallery images are accepted; image timestamps are client-provided and untrusted. Nominatim needs internet and may throttle requests. GPS may be spoofed and GPS accuracy is only a reported estimate. The server watermarks the uploaded image; a separate on-screen pre-submission watermark preview is not implemented. Keep Termux running while using Chrome. Stop with Ctrl+C.

## Troubleshooting
- Camera unavailable: use gallery picker; allow Chrome camera permission; try Chrome instead of embedded browsers.
- GPS permission denied: Android Settings > Location on, Chrome > Permissions > Location, site permission allow; tap Retry.
- GPS timeout / poor accuracy: outdoors, wait for satellite fix, disable battery saver, retry.
- Area unavailable: internet connection needed; Nominatim may rate limit or fail. Coordinates remain available.
- Port in use: stop old Termux Python server with Ctrl+C.
- Storage permission: run `termux-setup-storage`, then grant access; extract archive with Android Files if unzip fails.
- Pillow install: prefer Termux `python-pillow` package over compiling from pip.

## Tests
Run `python -m unittest discover -s tests -v`. Browser hardware testing (camera, GPS, permissions, live reverse geocoding) must be done on your Android phone.

## Version 2: Live camera only
The vendor page now uses `navigator.mediaDevices.getUserMedia()` and captures a JPEG from the live video stream. The gallery picker has been removed. In Chrome on the same Android phone use `http://127.0.0.1:5000` and grant camera permission. If the camera is occupied by another app, close that app and retry.

**Security limitation:** Browser camera capture is not tamper-proof. A technically capable client can forge HTTP uploads, GPS readings, and timestamps. This demo removes casual gallery selection, but **does not cryptographically prove that an image is fresh or genuine**. Production should use device attestation, authenticated vendors, server-issued capture challenges, server-side capture windows, trusted worksite records and manual inspection. The current backend still accepts image multipart requests for compatibility.

### Upgrade without deleting previous records
Stop Flask, extract the new ZIP into a new folder, then copy the existing `data/` directory into the new `smartgov-gps/` folder before running `python app.py`. Keep a backup of the old directory. The database schema remains unchanged.
