# School-Monitor

A self-hosted Python project that aims to retrieve the signed-in student's weekly attendance records from Clickedu and send a private summary to Telegram.

The project is designed for Linux and can be scheduled with a user-level `systemd` timer.

> [!WARNING]
> **Currently blocked by Clickedu returning HTTP 403 Forbidden.**
>
> The latest integration targets the Institut Cubelles Clickedu portal and implements the inspected login form and attendance-page workflow. During testing, Playwright successfully navigated to the attendance URL, but Clickedu returned a page titled `403 Forbidden`. As a result, the attendance table was not delivered and no attendance records could be extracted.
>
> This is a server-side access denial, not evidence that the table selector is wrong or that the student has no absences. The cause has not yet been established. The integration must be considered **experimental and not ready for unattended/production use** until access is authorized and a complete run succeeds. Do not attempt to bypass Clickedu's access controls; ask the school or Clickedu support whether this automated access is permitted and how it should be configured.

## Current status

Implemented in the repository:

- Configuration loader for the local INI file.
- Clickedu browser integration using Playwright, based on the inspected Institut Cubelles login and attendance workflow.
- Attendance parsing and inclusive date-range filtering.
- Weekly report formatting for Telegram, with HTML escaping for extracted text.
- Telegram message sender.
- User-level `systemd` service and Friday timer templates.
- Monday–Saturday reporting window, using the configured timezone.

Known blocker:

- Clickedu responds with HTTP 403 when the automated session requests the attendance page in the tested environment.
- Because the attendance page is denied, the AJAX-loaded attendance details cannot be inspected or parsed by the bot.
- The full end-to-end workflow (login → attendance extraction → Telegram delivery) has **not** been validated successfully.

## Requirements

- Python 3.11+
- Linux with `systemd`
- Chromium and the dependencies required by Playwright
- A Telegram bot and its private chat ID
- A Clickedu account authorized to view the relevant attendance records
- Confirmation from the school or Clickedu that the intended automated access is permitted

## Setup

Clone the repository and create a virtual environment:

```bash
git clone https://github.com/Michaecode/School-Monitor.git
cd School-Monitor

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
playwright install chromium
```

Create the local configuration file:

```bash
cp school-monitor.conf.example school-monitor.conf
chmod 600 school-monitor.conf
```

Edit `school-monitor.conf` with your own values. **Never commit this file or share its contents.**

## Configuration

The configuration file uses INI format:

- `[clickedu]`: the school's Clickedu base URL, username, and password.
- `[telegram]`: Telegram bot token and private chat ID.
- `[settings]`: timezone and browser settings (including headless mode).

Use only the portal URL and account provided for your school. The current browser workflow and selectors are school-specific and must not be assumed to work with other Clickedu installations.

## Run

Check Python syntax:

```bash
python -m py_compile bot.py clickedu.py attendance.py config.py telegram_bot.py
```

Run the bot:

```bash
.venv/bin/python bot.py
```

The current Clickedu integration logs the page URL and title and raises an explicit error when it receives HTTP 403 or cannot find the attendance details. A 403 means Clickedu denied the request; increasing selector timeouts or changing table selectors will not resolve that denial.

Do not treat a run as successful until all of the following have been verified:

1. Clickedu accepts the login.
2. The attendance page opens without an HTTP error.
3. The attendance details load and the records match the selected date range.
4. The expected report is delivered to the intended private Telegram chat.

## systemd

The templates are in `deploy/systemd/`. Copy them to your user systemd directory and enable the timer:

```bash
mkdir -p ~/.config/systemd/user
cp deploy/systemd/school-monitor.service ~/.config/systemd/user/
cp deploy/systemd/school-monitor.timer ~/.config/systemd/user/

systemctl --user daemon-reload
systemctl --user enable --now school-monitor.timer
```

The timer is configured for Fridays at 18:00 in the server's local timezone. The report's date range uses the timezone configured in `school-monitor.conf`. Enable lingering if the job must run while your user is logged out:

```bash
sudo loginctl enable-linger "$USER"
```

Inspect scheduled runs and logs with:

```bash
systemctl --user list-timers
journalctl --user -u school-monitor.service
```

**Recommendation:** do not rely on the timer for real attendance reporting until the Clickedu 403 issue is resolved and an end-to-end test has passed.

## Privacy and security

- Use only your own account and information you are authorized to access.
- Keep `school-monitor.conf` readable only by its owner (`chmod 600`).
- Never commit credentials, Telegram tokens, browser profiles, logs, screenshots containing personal information, or attendance exports.
- Avoid logging passwords, session cookies, student identifiers, or unnecessary personal information.
- If automated access is blocked, contact the school or Clickedu support instead of trying to evade the restriction.

## Development checklist

- [x] Project structure and configuration loader
- [x] Telegram message sender
- [x] Attendance report formatter
- [x] systemd service and Friday timer templates
- [x] Inspect the target school's Clickedu login and attendance-page structure
- [x] Implement the initial Playwright login and attendance parsing workflow
- [ ] Resolve the Clickedu HTTP 403 with the school's/Clickedu's authorization and guidance
- [ ] Verify attendance extraction end to end against the portal
- [ ] Verify Telegram delivery using real retrieved records
- [ ] Add duplicate-report protection and automated tests
