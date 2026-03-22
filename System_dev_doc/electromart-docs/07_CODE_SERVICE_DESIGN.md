# ElectroMart — Code Service & GitHub Delivery
> Version 1.0 | Simulation: Wokwi API | Delivery: GitHub API v3

---

## 1. Service Overview

The Code Service is ElectroMart's premium offering: customers describe what they want their hardware to do, and our AI delivers working, tested firmware pushed to their own GitHub repository.

### Value Chain
```
Customer describes project
        │
        ▼
Multi-turn scoping chat (Project Planner Agent)
        │
        ▼
Technical spec locked (saved to DB)
        │
        ▼
Wokwi simulation setup (automated)
        │
        ▼
Code written by Claude Opus
        │
        ▼
Code tested in Wokwi (simulated hardware)
        │
        ▼
Human engineer review (for safety + quality gate)
        │
        ▼
Code pushed to GitHub repo
Customer added as collaborator
        │
        ▼
Delivery email with links
        │
        ▼ (if issues arise)
Issue Fixer Agent → patch → re-push
```

---

## 2. Wokwi Integration

### What is Wokwi
Wokwi (https://wokwi.com) is a cloud-based electronics simulator supporting:
- Arduino UNO, Mega, Nano
- ESP32, ESP32-S2, ESP32-C3
- Raspberry Pi Pico
- STM32 (limited)

It simulates sensors, motors, displays, LEDs, buttons — most common maker components.

### Wokwi API Capabilities
```
POST /api/projects          ← Create simulation project
GET  /api/projects/{id}     ← Get project details
PUT  /api/projects/{id}     ← Update code/wiring
POST /api/projects/{id}/run ← Start simulation
GET  /api/projects/{id}/run ← Get simulation output
```

**Authentication:** `Authorization: Bearer {WOKWI_API_KEY}`

### Simulation Project Structure
Wokwi projects consist of:
1. `sketch.ino` — the Arduino code
2. `diagram.json` — virtual circuit wiring
3. `libraries.txt` — required library list

```json
// diagram.json example (ESP32 + HC-SR04 + LED)
{
  "version": 1,
  "author": "ElectroMart CodeService",
  "editor": "wokwi",
  "parts": [
    { "type": "board-esp32-devkit-v1", "id": "esp", "top": 0, "left": 0 },
    { "type": "wokwi-hc-sr04", "id": "ultrasonic1", "top": 80, "left": 200 },
    { "type": "wokwi-led", "id": "led1", "top": 160, "left": 300, "attrs": { "color": "red" } }
  ],
  "connections": [
    ["esp:5V", "ultrasonic1:VCC", "red", []],
    ["esp:GND.1", "ultrasonic1:GND", "black", []],
    ["esp:D9", "ultrasonic1:TRIG", "green", []],
    ["esp:D10", "ultrasonic1:ECHO", "yellow", []]
  ]
}
```

### Wokwi Service Implementation
```python
# services/code_service/wokwi.py

import httpx
from typing import Optional

WOKWI_API_BASE = "https://wokwi.com/api"

class WokwiClient:
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.headers = {
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json"
        }

    async def create_project(
        self,
        name: str,
        board: str,  # 'arduino-uno', 'esp32'
        code: str,
        diagram: dict,
        libraries: list[str] = []
    ) -> dict:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{WOKWI_API_BASE}/projects",
                headers=self.headers,
                json={
                    "name": name,
                    "board": board,
                    "files": {
                        "sketch.ino": code,
                        "diagram.json": diagram,
                        "libraries.txt": "\n".join(libraries)
                    }
                }
            )
            resp.raise_for_status()
            return resp.json()  # {"id": "...", "url": "https://wokwi.com/projects/..."}

    async def run_simulation(
        self,
        project_id: str,
        timeout_seconds: int = 30
    ) -> dict:
        """Run simulation and wait for output."""
        async with httpx.AsyncClient() as client:
            # Start simulation
            await client.post(
                f"{WOKWI_API_BASE}/projects/{project_id}/run",
                headers=self.headers
            )

            # Poll for results (Wokwi simulations are async)
            import asyncio
            for _ in range(timeout_seconds):
                await asyncio.sleep(1)
                result = await client.get(
                    f"{WOKWI_API_BASE}/projects/{project_id}/run",
                    headers=self.headers
                )
                data = result.json()
                if data.get("status") in ("done", "error"):
                    return data

            return {"status": "timeout", "serial_output": ""}

    async def get_simulation_url(self, project_id: str) -> str:
        return f"https://wokwi.com/projects/{project_id}"
```

### Simulation Fallback
If Wokwi is unavailable or the board type isn't supported:
1. Flag `code_service_requests.wokwi_sim_result = {"status": "skipped", "reason": "board_not_supported"}`
2. Mark for mandatory human engineer review before delivery
3. Notify admin: "Code ready but requires manual hardware test"

---

## 3. GitHub Delivery

### Repository Naming Convention
```
{customer_github_username}-{project_slug}-{YYYYMM}

Examples:
  nguyenvana-obstacle-avoidance-car-202501
  maker123-esp32-weather-station-202501
  (anonymous)-line-follower-robot-202501   ← if no GitHub provided, we create a public repo
```

### GitHub App Setup (Recommended over PAT)
Use a **GitHub App** installed on the `electromart-code` organization:
- Scoped permissions: `contents:write`, `members:write` (to add collaborators)
- Generate JWT from private key → exchange for installation token
- No single PAT that could expire — GitHub App tokens auto-rotate

```python
# services/code_service/github.py

import jwt
import time
import httpx

GITHUB_API_BASE = "https://api.github.com"
GITHUB_ORG = "electromart-code"

class GitHubClient:
    def __init__(self, app_id: str, private_key: str, installation_id: str):
        self.app_id = app_id
        self.private_key = private_key
        self.installation_id = installation_id

    def _generate_jwt(self) -> str:
        now = int(time.time())
        payload = {"iat": now - 60, "exp": now + 540, "iss": self.app_id}
        return jwt.encode(payload, self.private_key, algorithm="RS256")

    async def _get_installation_token(self) -> str:
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{GITHUB_API_BASE}/app/installations/{self.installation_id}/access_tokens",
                headers={
                    "Authorization": f"Bearer {self._generate_jwt()}",
                    "Accept": "application/vnd.github.v3+json"
                }
            )
            resp.raise_for_status()
            return resp.json()["token"]

    async def create_repo(self, name: str, description: str) -> dict:
        token = await self._get_installation_token()
        async with httpx.AsyncClient() as client:
            resp = await client.post(
                f"{GITHUB_API_BASE}/orgs/{GITHUB_ORG}/repos",
                headers={"Authorization": f"token {token}"},
                json={
                    "name": name,
                    "description": description,
                    "private": False,
                    "auto_init": False
                }
            )
            resp.raise_for_status()
            return resp.json()

    async def push_files(
        self,
        repo_name: str,
        files: list[dict],  # [{"path": "...", "content": "..."}]
        commit_message: str
    ) -> None:
        """Push multiple files in a single commit using Git Data API."""
        token = await self._get_installation_token()
        async with httpx.AsyncClient() as client:
            # Step 1: Create blobs for each file
            blobs = []
            for f in files:
                resp = await client.post(
                    f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/git/blobs",
                    headers={"Authorization": f"token {token}"},
                    json={"content": f["content"], "encoding": "utf-8"}
                )
                blobs.append({"path": f["path"], "sha": resp.json()["sha"]})

            # Step 2: Get base tree (empty for new repo, use base commit for updates)
            # Step 3: Create tree
            tree_resp = await client.post(
                f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/git/trees",
                headers={"Authorization": f"token {token}"},
                json={"tree": [{"path": b["path"], "mode": "100644",
                               "type": "blob", "sha": b["sha"]} for b in blobs]}
            )

            # Step 4: Create commit
            commit_resp = await client.post(
                f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/git/commits",
                headers={"Authorization": f"token {token}"},
                json={"message": commit_message, "tree": tree_resp.json()["sha"]}
            )

            # Step 5: Update ref (main branch)
            await client.patch(
                f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/git/refs/heads/main",
                headers={"Authorization": f"token {token}"},
                json={"sha": commit_resp.json()["sha"], "force": True}
            )

    async def add_collaborator(
        self,
        repo_name: str,
        github_username: str,
        permission: str = "push"
    ) -> None:
        token = await self._get_installation_token()
        async with httpx.AsyncClient() as client:
            await client.put(
                f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/collaborators/{github_username}",
                headers={"Authorization": f"token {token}"},
                json={"permission": permission}
            )
```

---

## 4. Delivered Repository Structure

Every code service delivery produces this repo structure:

```
{customer}-{project}-{YYYYMM}/
├── README.md              ← Comprehensive usage guide
├── src/
│   ├── main.ino           ← Main sketch
│   ├── config.h           ← User-configurable constants
│   └── *.h / *.cpp        ← Additional modules
├── docs/
│   ├── wiring.md          ← Wiring instructions with ASCII diagram
│   ├── components.md      ← Full BOM with SKUs and purchase links
│   └── troubleshooting.md ← Common issues + fixes
├── simulation/
│   ├── wokwi_project_id.txt ← Link to Wokwi simulation
│   └── diagram.json       ← Circuit diagram
└── .github/
    └── ISSUE_TEMPLATE/
        └── bug_report.md  ← Structured bug report for our issue fixer
```

### README.md Template (generated by Claude)
```markdown
# {Project Name}
Custom firmware by [ElectroMart](https://electromart.vn) for {customer_name}

## 🎯 What This Does
{description of functionality}

## 📦 Required Components
| Component | SKU | Qty | Link |
|-----------|-----|-----|------|
| Arduino UNO R3 | ARD-UNO-R3 | 1 | https://electromart.vn/shop/ARD-UNO-R3 |

## 🔌 Wiring Diagram
{ascii wiring diagram}
See detailed wiring in docs/wiring.md

## 📚 Required Libraries
Install via Arduino IDE (Tools > Manage Libraries):
- NewPing 1.9.7
- Servo 1.2.1

## 🚀 Upload Instructions
1. Install Arduino IDE 2.x
2. Install required libraries
3. Connect Arduino via USB
4. Select board: Tools > Board > Arduino UNO
5. Click Upload

## 🎮 Live Simulation
Try it without hardware: https://wokwi.com/projects/{wokwi_id}

## 🐛 Issues?
Open a GitHub Issue using the bug report template.
Our AI engineer responds within 2 hours.
```

---

## 5. Issue Fixer Flow

```
Customer opens GitHub Issue
        │
        ▼
Webhook: GitHub → POST /internal/code-service/issue-webhook
        │
        ▼
[Create issue record in DB]
        │
        ▼ [async queue]
Issue Fixer Agent:
  1. Fetch original code from GitHub
  2. Parse error log from issue body
  3. Search troubleshooting KB
  4. Web search for error if KB misses
  5. Generate fix
  6. Test fix in Wokwi (if applicable)
  7. Push fix as new commit with message:
     "fix: {brief description} — ElectroMart AI (#issue_number)"
  8. Comment on GitHub Issue:
     "✅ Fixed! Pull the latest code. Here's what changed: ..."
  9. Update code_service_requests status
```

### GitHub Issue Webhook Configuration
```python
# Register webhook on repo creation:
await client.post(
    f"{GITHUB_API_BASE}/repos/{GITHUB_ORG}/{repo_name}/hooks",
    headers={"Authorization": f"token {token}"},
    json={
        "name": "web",
        "active": True,
        "events": ["issues"],
        "config": {
            "url": "https://api.electromart.vn/internal/code-service/issue-webhook",
            "content_type": "json",
            "secret": GITHUB_WEBHOOK_SECRET  # for signature verification
        }
    }
)
```

---

## 6. Supported Boards

| Board | Wokwi Support | Code Language | Notes |
|---|---|---|---|
| Arduino UNO R3 | ✅ Full | C++ (Arduino) | Most popular, best simulation |
| Arduino Mega 2560 | ✅ Full | C++ (Arduino) | More pins |
| Arduino Nano | ✅ Full | C++ (Arduino) | Compact |
| ESP32 DevKit V1 | ✅ Full | C++ (Arduino) or MicroPython | WiFi/BT projects |
| ESP8266 NodeMCU | ✅ Full | C++ (Arduino) | WiFi-only |
| Raspberry Pi Pico | ✅ Full | MicroPython or C++ | RP2040 |
| STM32 Bluepill | ⚠️ Limited | C++ | Flag for human review |

---

## 7. Code Quality Standards

All generated code must pass these checks before delivery:

```python
QUALITY_CHECKLIST = [
    "compiles_without_errors",       # Verified in Wokwi
    "no_blocking_delays_over_100ms", # Use millis() pattern
    "all_functions_commented",       # JSDoc-style comments
    "constants_in_config_h",         # No magic numbers in main code
    "error_handling_present",        # Sensor read failures handled
    "serial_debug_removable",        # DEBUG flag, not hardcoded Serial.println everywhere
    "library_versions_pinned",       # Exact versions in libraries.txt
    "readme_complete",               # All sections filled
    "wiring_matches_code",           # Pin assignments in code match wiring diagram
]
```

---

*Next: [08_SECURITY.md](./08_SECURITY.md)*
