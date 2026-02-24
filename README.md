# UniFi SSID Scheduler (Sanitized Demo)

Web application + CLI utilities to schedule enable/disable of UniFi WLANs (SSIDs) per site.

This repository is a sanitized/demo version intended for portfolio purposes. All infrastructure-specific details (controller URLs, credentials, internal site names, IP ranges, etc.) have been removed and replaced with environment-based configuration.

---

## Overview

This project provides:

- Web interface to schedule SSID activation/deactivation windows
- Support for multiple sites per schedule
- JSONL-based schedule persistence
- Execution via Linux `at` jobs
- CLI utilities for manual SSID control
- Optional external authentication (configurable via environment variables)
- Optional network access restriction via CIDR allow-list

The architecture separates:

- Web layer (Flask)
- UniFi API abstraction
- CLI execution layer
- Scheduling layer

---

## Features

- Schedule SSID ON/OFF with start and end datetime
- Multi-site selection
- Schedule listing and cancellation
- CLI tool for direct SSID control
- SSID status checker
- Environment-driven configuration
- Demo authentication mode for portfolio usage

---

## Project Structure

```
unifi-ssid-scheduler-demo/
├── app/
│   ├── webapp.py
│   ├── unifi_api.py
│   ├── ssid_cli.py
│   ├── check_ssid_state.py
│   └── config_demo.py
├── templates/
│   ├── login.html
│   └── schedule.html
├── data/
│   └── (schedules.jsonl created at runtime)
├── .env.example
├── .gitignore
├── requirements.txt
└── README.md
```

---

## Configuration

Create a `.env` file based on the provided example:

```
cp .env.example .env
```

### Required (to connect to a real UniFi controller)

- UNIFI_HOST
- UNIFI_USERNAME
- UNIFI_PASSWORD

### Optional

- UNIFI_VERIFY_SSL
- ENABLE_NET_FILTER
- ALLOWED_NET
- USE_RADIUS
- RADIUS-related variables
- Custom paths

All configuration is handled through environment variables to keep secrets out of source control.

---

## Installation (Local Demo)

Create virtual environment (optional but recommended):

```
python3 -m venv venv
source venv/bin/activate
```

Install dependencies:

```
pip install -r requirements.txt
```

Run the application:

```
export FLASK_APP=app/webapp.py
python3 app/webapp.py
```

Open in browser:

```
http://localhost:5000
```

In demo mode, authentication accepts any non-empty username/password unless external auth is enabled.

---

## CLI Usage

Enable or disable SSID:

```
python3 app/ssid_cli.py <site> "<ssid>" on
python3 app/ssid_cli.py <site> "<ssid>" off
```

Check SSID state:

```
python3 app/check_ssid_state.py <site> "<ssid>"
```

---

## Scheduling Mechanism

The system uses Linux `at` jobs to execute SSID changes at scheduled times.

Make sure `at` is installed and enabled:

```
sudo apt install at
sudo systemctl enable atd
sudo systemctl start atd
```

---

## Security Notes

- This demo repository does not include real credentials.
- In production environments:
  - Use a dedicated service account
  - Enforce SSL verification
  - Restrict network access
  - Store secrets securely
  - Implement proper role-based access control

---

## Technologies Used

- Python 3
- Flask
- Requests
- UniFi Controller REST API
- Linux `at` scheduler
- Optional RADIUS authentication

---

## Disclaimer

This repository is a sanitized portfolio version of a production-grade internal tool. All organization-specific references have been removed.

---

## Author

Rodrigo Esquivel  
Backend / DevOps / Network Automation  
San Carlos de Bariloche, Argentina
