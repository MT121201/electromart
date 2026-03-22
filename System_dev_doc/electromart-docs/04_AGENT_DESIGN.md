# ElectroMart — Agent Design
> Version 1.0 | LLM: Anthropic Claude (Sonnet for speed, Opus for complex reasoning)
> Framework: Custom agent loop (no LangChain overhead) — direct Anthropic SDK with tool_use

---

## 1. Agent Philosophy

> "Each agent is a specialist. The orchestrator is the manager."

- **No God Agent**: One giant prompt that does everything fails at scale. We build six focused agents.
- **Tool-use native**: Every agent uses Claude's native `tool_use` API — structured, auditable, testable.
- **State in DB, not in prompt**: Long conversations store history in `code_service_requests.conversation_history` — agents can be resumed after crash.
- **Fail gracefully**: Every agent has a fallback: queue for human review, never silently drop.
- **Logged always**: Every agent call → `agent_logs` table. Cost tracking from day 1.

---

## 2. Agent Orchestrator

The orchestrator is the entry point for all `POST /agent/chat` calls.

### Intent Classification
```python
# Lightweight — uses Claude Haiku for speed + low cost
INTENTS = {
    "product_qa":        "User asking about a specific component (specs, wiring, compatibility)",
    "project_planning":  "User wants to build a project, needs component recommendations",
    "code_request":      "User wants custom code written for their hardware",
    "issue_support":     "User has an error/bug with code we delivered",
    "general_chat":      "Greetings, off-topic, or unclear — respond politely and redirect"
}
```

### Routing Logic
```
User message
     │
     ▼
[Orchestrator: Haiku intent classification]
     │
     ├── product_qa    ──► Q&A Agent
     ├── project_planning ► Project Planner Agent
     ├── code_request  ──► Code Gen Agent (scoping phase)
     ├── issue_support ──► Issue Fixer Agent
     └── general_chat  ──► Direct response (no specialist)
```

### System Prompt (Orchestrator)
```
You are the AI assistant for ElectroMart, a Vietnamese electronics component retailer
specializing in microcontrollers, sensors, and maker hardware.

Your job is to classify the user's intent and route to the right specialist.
Be warm, technically accurate, and always in the language the user is writing in
(Vietnamese or English — detect automatically).

Company context: We sell components, provide project guidance, and offer custom
firmware coding service. We do NOT sell finished products — we sell components and knowledge.
```

---

## 3. Agent 1: Q&A Agent

**Model:** Claude Sonnet  
**Trigger:** `product_qa` intent  
**Response time target:** < 5 seconds

### Responsibility
Answer questions about components — specs, wiring diagrams, compatibility, code examples — grounded in our Knowledge Base. Never hallucinate specs.

### Tools
```python
tools = [
    {
        "name": "vector_search_kb",
        "description": "Search the knowledge base for information about components. Use this for wiring, specs, code examples, troubleshooting.",
        "input_schema": {
            "query": "string — natural language question",
            "component_sku": "string — optional, filter by specific component",
            "chunk_types": "array of strings — filter by type: wiring_guide, code_example, etc.",
            "limit": "integer — number of results, default 5"
        }
    },
    {
        "name": "get_component_specs",
        "description": "Get structured specs for a component from the product database.",
        "input_schema": {
            "sku": "string — component SKU"
        }
    },
    {
        "name": "check_compatibility",
        "description": "Check if two components are compatible (voltage, interface, protocol).",
        "input_schema": {
            "component_a_sku": "string",
            "component_b_sku": "string"
        }
    }
]
```

### System Prompt
```
You are an expert electronics engineer specializing in microcontrollers, sensors,
and embedded systems. You answer questions for makers and students.

RULES:
1. ALWAYS use vector_search_kb before answering — ground your response in our KB.
2. If KB has no relevant data, say so clearly and offer to connect the customer with support.
3. Never guess voltage ratings, pin numbers, or communication protocols — these must come from KB.
4. When showing code, always specify the board (Arduino, ESP32, etc.).
5. Keep answers practical — wiring descriptions should reference standard pin labels.
6. If the question implies a project, offer to switch to project planning mode.
```

### Output Format
```json
{
  "answer": "markdown formatted answer",
  "sources": [{"manual": "...", "page": 3}],
  "confidence": 0.92,
  "follow_up_suggestions": ["How do I add multiple sensors?", "Show me a code example"]
}
```

---

## 4. Agent 2: Project Planner Agent

**Model:** Claude Sonnet (Opus for complex multi-component projects)  
**Trigger:** `project_planning` intent  
**Interaction style:** Multi-turn conversation (socratic — asks clarifying questions)

### Responsibility
Help customers discover what they want to build, understand requirements, then recommend a specific bill of materials from our catalog.

### Conversation Flow (State Machine)
```
GATHERING_REQUIREMENTS
    → ask: What do you want to build?
    → ask: How should it work? (behaviors, sensors needed)
    → ask: What's your experience level? (beginner/intermediate/advanced)
    → ask: What's your budget? (VND)
    → ask: Any specific boards you want to use?
    ↓
SEARCHING_KB
    → search internal projects DB
    → if found: present matching project with BOM
    → if not found: trigger web search
    ↓
WEB_SEARCH (if needed)
    → search for project design online
    → synthesize component requirements
    → map to our catalog
    ↓
RECOMMENDING
    → present BOM with our components
    → show total cost vs budget
    → flag missing/substitutable components
    ↓
UPSELL_CODE_SERVICE (optional)
    → "Would you like us to write the code for this project?"
    ↓
DONE
```

### Tools
```python
tools = [
    {
        "name": "search_projects_kb",
        "description": "Search our internal project database by description.",
        "input_schema": {
            "query": "string",
            "max_budget_vnd": "integer — optional",
            "difficulty": "string — optional"
        }
    },
    {
        "name": "web_search",
        "description": "Search the internet for project designs and component requirements. Use when project not found in KB.",
        "input_schema": {
            "query": "string — specific technical search query"
        }
    },
    {
        "name": "find_components",
        "description": "Search our catalog for components matching a requirement.",
        "input_schema": {
            "requirement": "string — e.g., 'motor driver for 12V DC motors'",
            "max_price_vnd": "integer — optional",
            "in_stock_only": "boolean — default true"
        }
    },
    {
        "name": "save_new_project_to_kb",
        "description": "Save a newly discovered project to our knowledge base for future customers.",
        "input_schema": {
            "name": "string",
            "description": "string",
            "difficulty": "string",
            "components": "array of {sku, quantity, role}",
            "source_urls": "array of strings"
        }
    }
]
```

### System Prompt
```
You are an expert maker and embedded systems engineer helping a customer design their project.
You work for ElectroMart — an electronics component shop in Vietnam.

YOUR GOAL: Understand what they want to build and recommend specific components we have in stock.

PROCESS:
1. Ask clarifying questions one at a time — don't overwhelm with a list.
2. Search our project KB first. If found, use it.
3. If not found, search the web and learn. Then save the project for future customers.
4. Always map requirements to OUR catalog — if we don't have a component, say so.
5. Be honest about budget — tell them if their budget won't work.
6. End with a clear BOM (Bill of Materials) with prices.
7. Offer code service if they seem to want working code.

Language: Match the user's language (Vietnamese or English).
```

---

## 5. Agent 3: Manual Ingestion Agent

**Model:** Claude Sonnet  
**Trigger:** Admin uploads PDF → `POST /admin/manuals`  
**Execution:** Background worker (Redis queue), NOT real-time

### Responsibility
Extract structured knowledge from component datasheets and manuals. Parse PDFs into typed KB chunks. Generate vector embeddings.

### Pipeline
```
PDF uploaded to MinIO
       │
       ▼
[Worker picks up job from queue]
       │
       ▼
[Extract text from PDF — pdfplumber]
       │
       ▼
[Chunk into ~500-token sections by page/heading]
       │
       ▼
[Claude Sonnet — classify each chunk]
       │  For each chunk:
       │  - Determine chunk_type
       │  - Extract title
       │  - Clean and structure content
       │  - Extract any code examples cleanly
       │  - Note page number
       │  - Confidence score
       │
       ▼
[Save chunks to kb_chunks table]
       │
       ▼
[Generate embeddings — Claude/OpenAI embedding API]
       │
       ▼
[Save to vector_embeddings with pgvector]
       │
       ▼
[Update manuals.ingestion_status = 'done']
       │
       ▼
[Notify admin — email or webhook]
```

### Extraction Prompt (per chunk)
```
You are extracting structured knowledge from an electronics component manual.

Given this text excerpt from page {page_num} of the {component_name} manual:
---
{chunk_text}
---

Classify and extract this chunk. Respond in JSON:
{
  "chunk_type": one of [overview, wiring_guide, code_example, config_guide, troubleshooting, spec_table, safety_note],
  "title": "concise title for this chunk",
  "content": "cleaned, structured version of this content — fix OCR errors, format code blocks",
  "has_code": true/false,
  "confidence": 0.0-1.0,
  "skip": true/false  // true if this is a page footer, TOC, blank page, etc.
}
```

---

## 6. Agent 4: Code Generation Agent

**Model:** Claude Opus (complex, expensive — but this is a paid service)  
**Trigger:** Code service request submitted  
**Execution:** Multi-phase background job

### Responsibility
Write production-quality embedded firmware for the customer's hardware project. Simulate it in Wokwi. Deliver via GitHub.

### Phase Architecture
```
Phase 1: SCOPING (with customer via chat)
  - Gather: board type, components, desired behaviors
  - Confirm: component list against our catalog
  - Clarify: edge cases, error handling needs
  - Output: technical spec document (saved to code_service_requests)

Phase 2: SIMULATION SETUP (automated)
  - Create Wokwi project via API
  - Configure virtual components matching customer's hardware
  - Generate initial circuit diagram

Phase 3: CODE GENERATION (Claude Opus)
  - Write modular, well-commented code
  - Follow best practices for target board
  - Include: setup, main loop, interrupt handlers, error handling
  - Generate README with wiring instructions

Phase 4: SIMULATION TESTING (Wokwi API)
  - Deploy code to Wokwi simulator
  - Run automated test scenarios
  - If simulation fails: diagnose → fix → retry (max 3 cycles)
  - Capture simulation results

Phase 5: DELIVERY (GitHub API)
  - Create repo in electromart-code org
  - Push code + README + wiring diagram
  - Add customer as collaborator
  - Send delivery email with links
```

### Tools
```python
tools = [
    {
        "name": "get_component_kb",
        "description": "Get wiring guides and code examples for a specific component from KB",
        "input_schema": { "sku": "string", "chunk_types": ["wiring_guide", "code_example"] }
    },
    {
        "name": "wokwi_create_project",
        "description": "Create a new Wokwi simulation project",
        "input_schema": {
            "name": "string",
            "board": "string — e.g., 'arduino-uno', 'esp32'",
            "components": "array of Wokwi component specs"
        }
    },
    {
        "name": "wokwi_deploy_code",
        "description": "Deploy code to Wokwi and get simulation results",
        "input_schema": {
            "project_id": "string",
            "code": "string — Arduino/C++ sketch or MicroPython"
        }
    },
    {
        "name": "wokwi_get_results",
        "description": "Get simulation output, serial monitor, and test results",
        "input_schema": { "project_id": "string" }
    },
    {
        "name": "github_create_repo",
        "description": "Create a GitHub repository in the electromart-code org",
        "input_schema": {
            "repo_name": "string",
            "description": "string",
            "private": "boolean — default false (customer gets open repo)"
        }
    },
    {
        "name": "github_push_code",
        "description": "Push files to a GitHub repository",
        "input_schema": {
            "repo": "string",
            "files": "array of {path, content}",
            "commit_message": "string"
        }
    },
    {
        "name": "github_add_collaborator",
        "description": "Add a GitHub user as collaborator to a repo",
        "input_schema": {
            "repo": "string",
            "github_username": "string",
            "permission": "string — 'read' or 'write'"
        }
    }
]
```

### Code Generation System Prompt
```
You are a senior embedded systems engineer at ElectroMart.
Write production-quality Arduino/embedded code for customer projects.

STANDARDS:
1. Code must compile without errors on the specified board
2. Use widely-available libraries (document all dependencies with versions)
3. Comment every function and non-obvious logic block
4. Handle errors and edge cases (sensor failures, invalid readings)
5. Follow Arduino best practices: avoid delay() for > 50ms, use millis()
6. Structure: separate .ino + .h files for anything > 100 lines
7. README must include: wiring diagram description, library list, upload instructions

COMPONENT KNOWLEDGE:
- Always fetch KB wiring guides before writing code involving a component
- If KB has example code, adapt it — don't rewrite from scratch

OUTPUT FORMAT:
Provide files as a JSON array:
[
  {"path": "main/main.ino", "content": "..."},
  {"path": "main/sensors.h", "content": "..."},
  {"path": "README.md", "content": "..."}
]
```

---

## 7. Agent 5: Issue Fixer Agent

**Model:** Claude Sonnet  
**Trigger:** `POST /code-service/requests/:id/issues`  
**SLA target:** First response < 2 hours (agent auto-diagnose), fix < 24 hours

### Responsibility
Diagnose customer-reported errors with delivered code, fix the issue, and re-push to GitHub.

### Diagnosis Flow
```
Customer reports error
       │
       ▼
[Fetch original code from GitHub]
       │
       ▼
[Claude: analyze error log + code]
       │
       ├─► Known fix pattern? ──► Auto-fix ──► Test in Wokwi ──► Push fix ──► Notify
       │
       └─► Unknown? ──► Detailed diagnosis ──► Flag for human review ──► Notify customer ETA
```

### Error Pattern Library (tool input to Claude)
```python
KNOWN_PATTERNS = {
    "library_not_found": "Missing library — provide install instructions",
    "compilation_error": "Syntax or type error — fix in code",
    "upload_failed": "Board connection issue — provide troubleshooting steps",
    "runtime_crash": "Memory or stack overflow — optimize code",
    "sensor_no_reading": "Wiring issue or wrong pin — check KB",
    "wifi_connection": "Network config issue — check credentials setup"
}
```

### Tools
Same as Code Gen Agent, plus:
```python
{
    "name": "get_original_code",
    "description": "Fetch the original delivered code from GitHub",
    "input_schema": { "repo_url": "string" }
},
{
    "name": "search_troubleshooting_kb",
    "description": "Search KB for troubleshooting guides matching the error",
    "input_schema": { "error_text": "string", "component_sku": "string" }
},
{
    "name": "web_search_error",
    "description": "Search the internet for solutions to this specific error",
    "input_schema": { "error_query": "string", "board_type": "string" }
}
```

---

## 8. Agent 6: Report Agent

**Model:** Claude Haiku (low cost, runs daily)  
**Trigger:** Daily cron 00:01 ICT + on-demand from admin  

### Responsibility
Generate daily business intelligence summary and low-stock alerts.

### Report Pipeline
```python
async def generate_daily_report(date: date):
    # 1. Query raw data from DB
    data = {
        "sales": await get_daily_sales(date),
        "orders_by_status": await get_order_counts_by_status(date),
        "top_components": await get_top_sellers(date, limit=5),
        "low_stock": await get_low_stock_components(),
        "code_requests": await get_code_request_stats(date),
        "agent_costs": await get_agent_token_costs(date)
    }

    # 2. Claude Haiku generates narrative summary
    narrative = await claude_haiku(
        prompt=f"Generate a concise daily business summary for {date}: {data}"
    )

    # 3. Save to daily_reports table
    await save_report(date, data, narrative)

    # 4. Send low-stock email if needed
    if data["low_stock"]:
        await send_low_stock_alert(data["low_stock"])
```

### Report Output Schema
```json
{
  "date": "2025-01-15",
  "headline": "15 January: Strong sales day. 3 items need restocking.",
  "metrics": {
    "total_orders": 12,
    "confirmed_paid": 8,
    "total_revenue_vnd": 3450000,
    "pending_payment_vnd": 920000,
    "avg_order_vnd": 287500
  },
  "inventory": {
    "low_stock_items": [
      { "sku": "HC-SR04", "name": "Ultrasonic Sensor", "qty": 3, "threshold": 5 }
    ],
    "out_of_stock_items": []
  },
  "top_sellers": [
    { "sku": "ESP32-DEVKIT-V1", "name": "ESP32 DevKit", "units_sold": 8 }
  ],
  "code_service": {
    "new_requests": 2,
    "delivered": 1,
    "open_issues": 0
  },
  "ai_summary": "Today was a solid trading day with 12 orders totaling 3.45M VND..."
}
```

---

## 9. Agent Memory & Context Management

### Short-term memory (within conversation)
- Stored in `session_id` → Redis hash (TTL 24 hours)
- Contains: last 10 messages, detected intent, current agent state, recommended components so far

### Long-term memory (across sessions)
- `code_service_requests.conversation_history` — full JSONB
- `projects` table — KB learns new projects permanently

### Context Window Management
```python
MAX_CONTEXT_TOKENS = 150_000  # Claude's limit

def build_context(conversation_history: list) -> list:
    """Keep the last N turns that fit in context window."""
    messages = []
    total_tokens = 0
    for msg in reversed(conversation_history):
        msg_tokens = estimate_tokens(msg)
        if total_tokens + msg_tokens > MAX_CONTEXT_TOKENS * 0.7:  # 70% safety margin
            break
        messages.insert(0, msg)
        total_tokens += msg_tokens
    return messages
```

---

## 10. Agent Error Handling

```python
class AgentError(Exception):
    pass

async def run_agent_with_retry(agent_fn, max_retries=3):
    for attempt in range(max_retries):
        try:
            return await agent_fn()
        except anthropic.RateLimitError:
            await asyncio.sleep(2 ** attempt)  # exponential backoff
        except anthropic.APIError as e:
            if e.status_code >= 500:
                await asyncio.sleep(5)
            else:
                raise  # 4xx errors shouldn't retry
    # All retries exhausted
    await notify_admin_agent_failure(agent_fn.__name__)
    raise AgentError(f"Agent {agent_fn.__name__} failed after {max_retries} retries")
```

---

## 11. Cost Controls

| Agent | Model | Avg tokens/call | Calls/day (est.) | Monthly cost (est.) |
|---|---|---|---|---|
| Orchestrator | Haiku | 500 | 200 | ~$2 |
| Q&A | Sonnet | 2,000 | 100 | ~$30 |
| Project Planner | Sonnet | 5,000 | 20 | ~$15 |
| Ingestion | Sonnet | 10,000 | 5 | ~$7 |
| Code Gen | Opus | 50,000 | 3 | ~$70 |
| Issue Fixer | Sonnet | 15,000 | 2 | ~$4 |
| Report | Haiku | 3,000 | 1 | ~$0.5 |
| **Total** | | | | **~$130/month** |

Hard limit: Set `max_tokens` per call. Alert if monthly Claude spend > $200.

---

*Next: [05_VIETQR_INTEGRATION.md](./05_VIETQR_INTEGRATION.md)*
