# ElectroMart — Frontend Design
> Version 1.0 | Stack: Next.js 14 (App Router) + TypeScript + Tailwind CSS
> Two separate Next.js apps: `apps/shop` (public) and `apps/admin` (internal)

---

## 1. Frontend Architecture

```
frontend/
├── apps/
│   ├── shop/              # Public-facing customer site
│   └── admin/             # Internal manager portal
├── packages/
│   ├── ui/                # Shared component library (shadcn/ui base)
│   ├── api-client/        # Generated API client (openapi-typescript)
│   └── types/             # Shared TypeScript types
```

**Why two apps:**
- Different auth strategies (none vs. JWT)
- Different deployment: shop can be CDN-edge cached; admin is server-only
- Different CSP headers — admin can be IP-restricted at Nginx level
- Different bundle optimization (shop needs fast LCP; admin needs rich data tables)

---

## 2. Shop App (`apps/shop`)

### 2.1 Route Structure
```
/                          ← Landing + featured components
/shop                      ← Full catalog with filters
/shop/[sku]                ← Component detail page
/shop/search               ← Search results (text + semantic)
/categories/[slug]         ← Category browse
/projects                  ← Project showcase gallery
/projects/[slug]           ← Project detail + BOM
/order                     ← Cart → checkout → confirmation
/track/[order_id]          ← Order tracking (public)
/code-service              ← Code service landing + request form
/code-service/track/[id]   ← Code request status
/about                     ← About page
```

### 2.2 Page Designs

#### Homepage `/`
```
┌─────────────────────────────────────────┐
│ NAVBAR: Logo | Shop | Projects | Code   │
│          Service | [AI Chat bubble]     │
├─────────────────────────────────────────┤
│ HERO: "Build anything. We have the      │
│  parts." + search bar + quick filters   │
│  [Microcontrollers] [Sensors] [Motors]  │
├─────────────────────────────────────────┤
│ FEATURED COMPONENTS (4 cards)           │
│ [ESP32] [Arduino UNO] [HC-SR04] [...]   │
├─────────────────────────────────────────┤
│ HOW IT WORKS (3 steps)                  │
│ 1.Browse → 2.Order → 3.Track           │
├─────────────────────────────────────────┤
│ FEATURED PROJECTS                       │
│ "Arduino Self-Driving Car | ESP32       │
│  Weather Station | Line Follower Robot" │
├─────────────────────────────────────────┤
│ CODE SERVICE CTA                        │
│ "Need custom firmware? We write it."    │
├─────────────────────────────────────────┤
│ FOOTER: Contact | Bank info | Social    │
└─────────────────────────────────────────┘
```

#### Shop Page `/shop`
```
┌─────────────────────────────────────────────────────┐
│ [Search bar — semantic search]          [Sort ▼]    │
├──────────┬──────────────────────────────────────────┤
│ FILTERS  │ COMPONENT GRID (3 cols desktop, 2 mobile)│
│          │                                          │
│Category  │ ┌─────────┐ ┌─────────┐ ┌─────────┐   │
│☑ MCU     │ │ [img]   │ │ [img]   │ │ [img]   │   │
│☑ Sensor  │ │ESP32    │ │Arduino  │ │HC-SR04  │   │
│☐ Motor   │ │185,000₫ │ │145,000₫ │ │45,000₫  │   │
│          │ │In stock │ │In stock │ │Low stock│   │
│Price     │ │[Add][KB]│ │[Add][KB]│ │[Add][KB]│   │
│──────────│ └─────────┘ └─────────┘ └─────────┘   │
│0 ─ 500k  │                                          │
│          │ Pagination: ← 1 2 3 ... 8 →             │
│In stock  │                                          │
│☑ Only    │                                          │
└──────────┴──────────────────────────────────────────┘
```

#### Component Detail `/shop/[sku]`
```
┌─────────────────────────────────────────────────────┐
│ Breadcrumb: Home > MCU > ESP32 DevKit V1            │
├──────────────────────┬──────────────────────────────┤
│ Image gallery        │ ESP32 Development Kit V1     │
│ [main img]           │ SKU: ESP32-DEVKIT-V1         │
│ [thumb] [thumb]      │ ★★★★☆                        │
│                      │                              │
│                      │ 185,000 ₫                    │
│                      │ ✅ In stock (47 units)        │
│                      │                              │
│                      │ Qty: [─] 1 [+]              │
│                      │ [🛒 Add to Cart]             │
│                      │ [💬 Ask AI about this]       │
├──────────────────────┴──────────────────────────────┤
│ TABS: [Overview] [Specs] [Wiring] [Code] [Projects] │
│                                                     │
│ Overview tab content from KB...                     │
├─────────────────────────────────────────────────────┤
│ RELATED PROJECTS using this component               │
│ [Arduino Weather Station] [ESP32 Mesh Network]      │
└─────────────────────────────────────────────────────┘
```

#### Cart & Checkout Flow
```
STEP 1: Cart Review
┌─────────────────────────────────────────────────────┐
│ Your Cart                                           │
│ ┌──────────────────────────────────────────────┐   │
│ │ ESP32 DevKit V1  x2  =  370,000₫   [Remove] │   │
│ │ HC-SR04          x3  =   75,000₫   [Remove] │   │
│ └──────────────────────────────────────────────┘   │
│ Subtotal: 445,000₫                                  │
│ Shipping: Calculated at checkout                    │
│                        [Continue to Checkout →]    │
└─────────────────────────────────────────────────────┘

STEP 2: Customer Details (NO account needed)
┌─────────────────────────────────────────────────────┐
│ Your Information                                    │
│ Full Name: [________________]                       │
│ Email:     [________________] ← order tracking sent │
│ Phone:     [________________] ← for delivery        │
│                                                     │
│ Delivery Address                                    │
│ Street:    [________________]                       │
│ Ward:      [________________]                       │
│ District:  [________________]                       │
│ Province:  [▼ Select Province]                      │
│                                                     │
│ Notes:     [________________________________]       │
│                                                     │
│ ☑ I agree to Terms of Service                      │
│           [← Back]  [Place Order →]                │
└─────────────────────────────────────────────────────┘

STEP 3: Order Confirmation + Payment
┌─────────────────────────────────────────────────────┐
│ ✅ Order Received!                                  │
│                                                     │
│ Order ID: a1b2c3d4...                              │
│ Payment Code: PAY-A3K9                              │
│                                                     │
│ ━━━━ How to Pay ━━━━                               │
│                                                     │
│ Scan QR or transfer manually:                       │
│ ┌──────────────┐  Bank:    MB Bank                  │
│ │  [QR CODE]   │  Account: 1234567890              │
│ │              │  Name:    ELECTROMART              │
│ └──────────────┘  Amount:  445,000₫                │
│                   Note:    PAY-A3K9  ← required    │
│                                                     │
│ [📋 Copy payment code]  [📧 Resend email]          │
│                                                     │
│ [Track your order →]                               │
└─────────────────────────────────────────────────────┘
```

#### Order Tracker `/track/[order_id]`
```
┌─────────────────────────────────────────────────────┐
│ Order Tracker  │  PAY-A3K9                          │
│                                                     │
│ ○─────●─────○─────○─────○                          │
│ Pay   Paid  Prep  Ship  Done                        │
│       ↑ current                                     │
│                                                     │
│ Status: Payment Confirmed ✅                        │
│ Updated: Jan 15, 11:30 AM                          │
│                                                     │
│ ┌──────────────────────────────────────────────┐   │
│ │ Timeline                                     │   │
│ │ ✅ Jan 15 10:00  Order placed               │   │
│ │ ✅ Jan 15 11:30  Payment confirmed           │   │
│ │ ⏳ Preparing your order...                   │   │
│ └──────────────────────────────────────────────┘   │
│                                                     │
│ 💬 [Contact us about this order]                   │
└─────────────────────────────────────────────────────┘
```

### 2.3 AI Chat Widget
Floating widget present on all pages.

```
                               ┌──────────────────────┐
                               │ 💬 ElectroMart AI    │ ←  floating button
                               │ ─────────────────    │
                               │ Hi! I can help you   │
                               │ find components,     │
                               │ plan projects, or    │
                               │ answer tech Qs.      │
                               │                      │
                               │ [What are you        │
                               │  building?]          │
                               │ [Component help]     │
                               │ [Project ideas]      │
                               │                      │
                               │ [Type a message...] [→]│
                               └──────────────────────┘
```

- Appears as floating bubble (bottom-right)
- Expands to full chat panel (mobile: full screen)
- Streams responses with typing indicator
- When agent recommends components: cards appear inline with "Add to Cart" button
- Session stored in `localStorage` (24h TTL)

### 2.4 State Management
```typescript
// Zustand stores (lightweight, no Redux boilerplate)

// Cart store
interface CartStore {
  items: CartItem[];
  addItem: (sku: string, qty: number) => void;
  removeItem: (sku: string) => void;
  updateQty: (sku: string, qty: number) => void;
  clear: () => void;
  total: number;  // computed
}
// Persisted to localStorage

// Chat store
interface ChatStore {
  sessionId: string;
  messages: ChatMessage[];
  isOpen: boolean;
  isLoading: boolean;
  sendMessage: (text: string) => void;
  toggle: () => void;
}
// In-memory, not persisted (privacy-first)
```

---

## 3. Admin Portal (`apps/admin`)

### 3.1 Route Structure
```
/login                     ← JWT login
/dashboard                 ← Overview stats
/orders                    ← Order pipeline
/orders/[id]               ← Order detail
/inventory                 ← Stock levels
/inventory/restock         ← Excel upload
/catalog                   ← Component management
/catalog/new               ← Add component
/catalog/[sku]             ← Edit component
/manuals                   ← PDF uploads + KB status
/code-requests             ← Code service management
/reports                   ← Daily reports
/reports/[date]            ← Specific day report
/settings                  ← Admin users, bank config
```

### 3.2 Dashboard `/dashboard`
```
┌─────────────────────────────────────────────────────┐
│ ElectroMart Admin  │ Wed Jan 15 2025     [Logout]   │
├────────┬────────────────────────────────────────────┤
│ NAV    │ TODAY'S SNAPSHOT                           │
│        │ ┌──────┐ ┌──────┐ ┌──────┐ ┌──────┐     │
│Dashboard│ │  12  │ │  8   │ │3.45M │ │  3   │     │
│Orders  │ │Orders│ │ Paid │ │ VND  │ │Low   │     │
│Inventory│ │      │ │      │ │      │ │Stock │     │
│Catalog │ └──────┘ └──────┘ └──────┘ └──────┘     │
│Manuals │                                           │
│Code Req│ ORDERS NEEDING ACTION                     │
│Reports │ ┌──────────────────────────────────────┐ │
│Settings│ │PAY-A3K9 │Nguyen Van A │445k│[Confirm]│ │
│        │ │PAY-X2MQ │Tran Thi B  │280k│[Confirm]│ │
│        │ └──────────────────────────────────────┘ │
│        │                                           │
│        │ LOW STOCK ALERTS 🔴                       │
│        │ HC-SR04: 3 units (threshold: 5)           │
│        │ L298N-MOD: 1 unit (threshold: 3)          │
│        │ [Order restock →]                         │
└────────┴───────────────────────────────────────────┘
```

### 3.3 Order Pipeline `/orders`
Kanban-style board with columns matching order status.

```
┌──────────────┬────────────────┬───────────┬───────────┐
│ PENDING PMT  │ CONFIRMED PMT  │ PREPARING │ SHIPPED   │
│ (2)          │ (5)            │ (3)       │ (12)      │
├──────────────┼────────────────┼───────────┼───────────┤
│ ┌──────────┐ │ ┌────────────┐ │ ┌───────┐ │ ┌───────┐│
│ │PAY-A3K9  │ │ │PAY-M4XD   │ │ │PAY-   │ │ │PAY-   ││
│ │Nguyen A  │ │ │Tran B     │ │ │K9RT   │ │ │...    ││
│ │445k VND  │ │ │280k VND   │ │ │       │ │ │       ││
│ │Jan 15    │ │ │Jan 14     │ │ │       │ │ │       ││
│ │[✓ Paid]  │ │ │[→ Prep]   │ │ │[Ship] │ │ │[Done] ││
│ └──────────┘ │ └────────────┘ │ └───────┘ │ └───────┘│
└──────────────┴────────────────┴───────────┴───────────┘
```

### 3.4 Inventory Manager `/inventory`
```
┌─────────────────────────────────────────────────────┐
│ Inventory          [🔴 3 Low Stock] [Upload Excel ↑]│
├──────────┬──────┬──────┬──────────┬─────────────────┤
│ SKU      │ Name │ Qty  │Threshold │ Actions         │
├──────────┼──────┼──────┼──────────┼─────────────────┤
│ESP32-DEV │ESP32 │ 47   │ 10       │ [Edit] [±Adjust]│
│ARD-UNO-R3│Uno   │ 23   │ 10       │ [Edit] [±Adjust]│
│HC-SR04   │Sonic │  3 🔴│  5       │ [Edit] [±Adjust]│
│L298N-MOD │Motor │  1 🔴│  3       │ [Edit] [±Adjust]│
└──────────┴──────┴──────┴──────────┴─────────────────┘

Restock Excel format:
SKU           | Quantity | Notes
ESP32-DEVKIT-V1 | 50     | Batch 2025-01
HC-SR04       | 100      |
NEW-COMPONENT | 20       | (agent creates if not exists)
```

### 3.5 Reports `/reports`
```
┌─────────────────────────────────────────────────────┐
│ Daily Report — January 15, 2025                     │
│                        [← Jan 14] [Jan 16 →]        │
├─────────────────────────────────────────────────────┤
│ 📊 METRICS                                          │
│ Orders: 12  │  Paid: 8  │  Revenue: 3,450,000₫     │
│ Shipped: 5  │  Avg order: 287,500₫                  │
├─────────────────────────────────────────────────────┤
│ 🤖 AI SUMMARY                                       │
│ "Today was a strong trading day. ESP32 DevKit       │
│  continues to be our top seller. HC-SR04 stock      │
│  needs replenishment urgently — only 3 units left." │
├─────────────────────────────────────────────────────┤
│ 📦 TOP SELLERS                                      │
│ 1. ESP32 DevKit V1    — 8 units                    │
│ 2. Arduino UNO R3     — 5 units                    │
│ 3. HC-SR04 Sensor     — 9 units                    │
├─────────────────────────────────────────────────────┤
│ 🔴 RESTOCK NEEDED                                   │
│ HC-SR04: 3 left (threshold 5)                      │
│ L298N Motor Driver: 1 left (threshold 3)            │
│                          [Export CSV] [Print]       │
└─────────────────────────────────────────────────────┘
```

---

## 4. Tech Stack Detail

```typescript
// Core
Next.js 14         // App Router, SSR/SSG
TypeScript 5       // Strict mode
Tailwind CSS 3.4   // Utility-first styling
shadcn/ui          // Component library (Radix UI primitives)

// Data fetching
TanStack Query 5   // Server state management, caching, background refetch
Zustand 4          // Client state (cart, chat session)
next-fetch         // Type-safe API calls with generated types

// Forms
React Hook Form 7  // Form state + validation
Zod 3              // Schema validation (shared with backend types)

// Tables & Data
TanStack Table 8   // Admin data tables with sorting, filtering, pagination

// Real-time (agent streaming)
EventSource API    // SSE for agent chat streaming (native, no library)

// Email (client-side not needed — server-side only via backend)
```

---

## 5. Performance Requirements

| Metric | Target | How |
|---|---|---|
| LCP (Largest Contentful Paint) | < 2.5s | Static generation for catalog, image optimization |
| CLS | < 0.1 | Reserve space for images, skeleton loaders |
| Component page | < 1.5s TTFB | ISR (revalidate: 300s) for product pages |
| Shop list | < 500ms | Static + client-side filter |
| Cart operations | < 100ms | Local state only |
| Agent first token | < 2s | Stream immediately, show typing indicator |

### Next.js Rendering Strategy
```
/                  → SSG (static — rarely changes)
/shop              → ISR (revalidate: 60s)
/shop/[sku]        → ISR (revalidate: 300s)
/projects          → ISR (revalidate: 3600s)
/track/[id]        → CSR (order data changes, no SEO needed)
/order             → CSR (cart checkout, never cached)
/admin/*           → SSR + protected (never cached)
```

---

## 6. Internationalization

- Primary language: **Vietnamese**
- Secondary: **English** (auto-detected from browser `Accept-Language`)
- Dates: displayed in ICT (UTC+7) format: `15/01/2025 14:32`
- Currency: Vietnamese Dong — always displayed as `145,000₫` (no decimals)
- Phone: Vietnamese format validation (`09x`, `08x`, `03x` prefixes)

---

*Next: [07_CODE_SERVICE_DESIGN.md](./07_CODE_SERVICE_DESIGN.md)*
