# GameOVER

GameOVER is a per-account parental countdown for Windows 11 x64. It displays a
transparent timer on the primary display and calls Windows' native
`LockWorkStation` at the deadline. Games and other running programs stay open.

## Download and install

1. Open [Windows build runs](https://github.com/tswaback/GameOver/actions/workflows/build.yml).
   Select a successful run and download **GameOVER-Windows-x64** under
   **Artifacts**. GitHub may ask you to sign in. Tagged builds are also available
   from [Releases](https://github.com/tswaback/GameOver/releases).
2. Extract the ZIP. Sign in to the Windows account the child will actually use.
   Keep that account a standard Windows account and keep its Windows sign-in PIN
   or password with the parent.
3. Copy `GameOVER.exe` to a permanent location, such as
   `%LOCALAPPDATA%\GameOVER\GameOVER.exe`. Optionally create a desktop shortcut
   to the executable. GameOVER includes Python and Qt, and runs without a
   console or a Python installation. The build is unsigned.
4. Launch it once, then enter and confirm a separate parental PIN (4–12 digits).
   GameOVER then registers its per-account startup task. If Windows rejects the
   task registration, the main window shows a notice. Use **Settings →
   Configure automatic startup** to retry after checking the log.
5. Enter whole minutes and click **START**. Click the overlay for **PAUSE**,
   **RESUME**, **STOP**, or settings. A paused timer stops consuming its saved
   time until the parent resumes it. To change the PIN, open **Settings →
   Change parental PIN** and verify the current PIN.

At 30 seconds the overlay doubles in size and displays pulsing red seconds.
At five seconds it plays the bundled `assets/GameOver.mp3` once. Windows locks
at zero. Sign in normally to return to the time-entry window. A manual lock and
unlock during a running countdown preserves its deadline.

## Automatic startup and data

GameOVER installs a current-user task named `GameOVER-<account SID>` in Task
Scheduler Library. It runs with the interactive token and least privilege.
Triggers cover sign-in, session unlock, and the Windows System log's resume
events. A running instance also receives native Windows session, clock-change,
and resume messages. The task ignores overlapping launches and retries a
reported failure after one minute, up to three times. A Windows kernel mutex
also rejects duplicate launches in the interactive session.

The task points at the executable's current path. If you move GameOVER,
launch it from the new location and configure automatic startup again in
Settings. To uninstall, stop the session using the parental PIN, close the
main window, delete the GameOVER task in Task Scheduler, and remove the
executable and any shortcut. Account data is in `%LOCALAPPDATA%\GameOVER`
(`state.sqlite3` and `GameOVER.log`). Removing the database removes the PIN
and saved time.

## Reliability and limits

- Elapsed sleep, hibernation, and restart time count while a timer is running.
  SQLite commits state before the overlay or lock changes. The original
  duration and UTC deadline survive restart. Within a Windows boot, a
  sleep-aware uptime deadline limits the effect of a backward wall-clock
  change. After a reboot the saved UTC deadline applies. If the clock is
  earlier than the saved anchor, the timer expires. If Windows cannot supply
  a boot identifier, GameOVER relies on the UTC deadline and saved anchor.
- At expiry GameOVER saves a pending lock, requests a native lock, and waits
  for Windows lock confirmation. A pending lock survives process termination.
  A confirmed lock lets the parent return to the time-entry window after
  authenticating with Windows. A lock requested after an incorrect fifth PIN
  is also retried until Windows confirms it. Applications cannot enforce a deadline while
  the computer is off or the GameOVER process is absent. The next launch
  checks the saved deadline immediately.
- The overlay is topmost on the primary display and follows Qt's DPI scaling.
  Windows usually allows it above borderless fullscreen games. Exclusive
  fullscreen games and secure desktops can cover it.
- The parental PIN gates active controls, active settings, and PIN changes.
  Windows authentication is the gate after expiry. Anyone already in an
  unlocked session with no countdown can enter time. The app has no protected
  service and does not modify Task Manager or Windows administration. An
  account that can stop its own processes, edit its files, change system time,
  or disable its scheduled task can bypass application-level enforcement.
  A manual launch or the next scheduled trigger restores persisted state if
  the app was stopped. Task Scheduler can retry failures only for invocations
  it owns and when it observes a failure.
- The supplied MP3 is bundled and played through Windows MCI. This build
  uses a fallback stopwatch icon. To substitute the intended icon, convert
  the original `GameOver.png` to a Windows ICO with sizes from 16 to 256
  pixels, replace `assets/GameOver.ico`, and rebuild.

## Build and test

Use 64-bit Python 3.12 on Windows for packaging.

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python -m pip install -r requirements-dev.txt
.venv\Scripts\python -m ruff check .
.venv\Scripts\python -m ruff format --check .
$env:QT_QPA_PLATFORM = "offscreen"
.venv\Scripts\python -m pytest -q
Remove-Item Env:QT_QPA_PLATFORM
.venv\Scripts\python build/build_windows.py
.\dist\GameOVER.exe
```

The workflow runs the suite, builds `dist/GameOVER.exe`, checks the bundled
Qt platform plugin and assets, and uploads the executable and its SHA-256
checksum. Pushing a version tag such as `v1.0.0` publishes that build to
GitHub Releases. Automated tests inject a fake workstation lock. The
packaged `--check-package` check exits before initializing Windows integration.

For the live Windows acceptance check, use a standard account on a machine
that can safely be locked. Verify a one-minute run, the audio cue and native
lock, unlock, and a second run across sleep or a reboot. Also verify a paused
restart, an incorrect fifth PIN, and the overlay on your display and game.
