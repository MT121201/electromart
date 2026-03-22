# ElectroMart — VietQR Integration
> Version 1.0 | API: vietqr.io | Primary bank: MB Bank (BIN: 970422)
> Reference: https://www.vietqr.io/danh-sach-api

---

## 1. Why VietQR

VietQR is the national standard QR code for Vietnamese bank transfers, supported by all major Vietnamese banks. It encodes:
- Bank BIN code
- Account number
- Account holder name
- Amount (optional — we always include it)
- Transfer note (this is our `payment_code`)

The customer scans the QR with any Vietnamese banking app (MB Bank, Vietcombank, VPBank, etc.) and the transfer form pre-fills automatically. They only need to confirm.

---

## 2. VietQR API Overview

**Base URL:** `https://api.vietqr.io/v2`  
**Auth:** `x-client-id` + `x-api-key` headers (from vietqr.io developer portal)  
**Rate limit:** 200 requests/minute (free tier), 2000/minute (paid)

### Key Endpoint: Generate QR Image

```
POST https://api.vietqr.io/v2/generate
```

**Request:**
```json
{
  "accountNo": "1234567890",
  "accountName": "CONG TY TNHH ELECTROMART",
  "acqId": 970422,             // Bank BIN — MB Bank: 970422
  "amount": 445000,            // VND amount
  "addInfo": "PAY-A3K9",       // Transfer note — our payment_code
  "format": "text",            // "text" | "qr_only" | "compact" | "compact2"
  "template": "compact"        // QR template style
}
```

**Response:**
```json
{
  "code": "00",
  "desc": "success",
  "data": {
    "acpId": 970422,
    "accountName": "CONG TY TNHH ELECTROMART",
    "qrCode": "00020101021238570010...",         // raw QR string (EMVCo format)
    "qrDataURL": "data:image/png;base64,iVBOR...", // base64 PNG
    "qrGeneratedDate": "2025-01-15T10:30:00",
    "transactionInfo": "PAY-A3K9"
  }
}
```

---

## 3. Payment Code Design

### Requirements
- **Unique** per order (no two orders share a code)
- **Short** — customer types this manually into bank transfer note
- **Human-readable** — no confusing characters (0/O, 1/l/I)
- **Collision-resistant** — even with thousands of orders

### Spec
```
Format: PAY-{4 uppercase alphanumeric}
Alphabet: ACDEFGHJKLMNPQRTUVWXY3478  (26 chars — no ambiguous: 0,O,I,L,1,2,5,6,B,S,Z)
Example: PAY-A3K9, PAY-QRTV, PAY-M4XD

Total combinations: 26^4 = 456,976
At 500 orders/month: collision probability negligible until ~67,000 orders
At that scale: extend to 5 characters (PAY-XXXXX) = 11.8M combinations
```

### Generation Code
```python
import secrets
import string

PAYMENT_CODE_ALPHABET = "ACDEFGHJKLMNPQRTUVWXY3478"
PAYMENT_CODE_LENGTH = 4

async def generate_payment_code(db) -> str:
    """Generate unique payment code. Retries on collision (extremely rare)."""
    for _ in range(10):
        suffix = ''.join(secrets.choice(PAYMENT_CODE_ALPHABET)
                        for _ in range(PAYMENT_CODE_LENGTH))
        code = f"PAY-{suffix}"

        # Check uniqueness
        exists = await db.fetchval(
            "SELECT 1 FROM orders WHERE payment_code = $1", code
        )
        if not exists:
            return code

    raise ValueError("Payment code generation failed after 10 attempts — increase code length")
```

---

## 4. Integration Flow

```
Customer places order
       │
       ▼
POST /orders → 202 Accepted
{order_id, payment_code: "PAY-A3K9", total_vnd: 445000}
       │
       ▼ [async — Redis queue]
       │
   ┌───┴────────────────────┐
   │   Payment Setup Worker  │
   │                        │
   │  1. Call VietQR API    │
   │     → get qrDataURL    │
   │                        │
   │  2. Store QR in MinIO  │
   │     (for later access) │
   │                        │
   │  3. Send email to      │
   │     customer with:     │
   │     - QR image         │
   │     - Bank details     │
   │     - payment_code     │
   │     - Amount           │
   │                        │
   │  4. Log payment_record  │
   │     event: qr_generated │
   └────────────────────────┘
```

---

## 5. Bank Configuration

Stored in environment variables — config-driven to support multiple banks in future.

```python
# config/payment.py
from pydantic import BaseSettings

class BankConfig(BaseSettings):
    bank_name: str = "MB Bank"
    bank_bin: int = 970422
    account_number: str  # from env: BANK_ACCOUNT_NUMBER
    account_name: str    # from env: BANK_ACCOUNT_NAME (uppercase, no diacritics)
    vietqr_client_id: str   # from env: VIETQR_CLIENT_ID
    vietqr_api_key: str     # from env: VIETQR_API_KEY

# Supported banks (for future multi-bank support):
BANK_CONFIGS = {
    "mbbank":   {"name": "MB Bank",      "bin": 970422},
    "vcb":      {"name": "Vietcombank",  "bin": 970436},
    "techcom":  {"name": "Techcombank",  "bin": 970407},
    "acb":      {"name": "ACB",          "bin": 970416},
    "vpbank":   {"name": "VPBank",       "bin": 970432},
    "bidv":     {"name": "BIDV",         "bin": 970418},
    "vietinbank":{"name": "VietinBank",  "bin": 970415},
}
```

---

## 6. VietQR Service Implementation

```python
# services/payment/vietqr.py

import httpx
from app.config import settings

VIETQR_API_URL = "https://api.vietqr.io/v2/generate"

async def generate_qr(
    amount_vnd: int,
    payment_code: str,
    bank_config: BankConfig
) -> dict:
    """
    Generate a VietQR code for an order.
    Returns dict with qrDataURL (base64 PNG) and qrCode (raw EMVCo string).
    """
    async with httpx.AsyncClient(timeout=10.0) as client:
        response = await client.post(
            VIETQR_API_URL,
            headers={
                "x-client-id": bank_config.vietqr_client_id,
                "x-api-key": bank_config.vietqr_api_key,
                "Content-Type": "application/json"
            },
            json={
                "accountNo": bank_config.account_number,
                "accountName": bank_config.account_name,
                "acqId": bank_config.bank_bin,
                "amount": amount_vnd,
                "addInfo": payment_code,
                "format": "text",
                "template": "compact"
            }
        )
        response.raise_for_status()
        data = response.json()

        if data.get("code") != "00":
            raise VietQRError(f"VietQR API error: {data.get('desc')}")

        return {
            "qr_code_string": data["data"]["qrCode"],
            "qr_data_url": data["data"]["qrDataURL"],    # base64 PNG
            "generated_at": data["data"]["qrGeneratedDate"]
        }


class VietQRError(Exception):
    pass
```

---

## 7. Email Payment Instructions Template

```html
<!-- templates/email/payment_instructions.html -->

Subject: [ElectroMart] Đơn hàng #{{payment_code}} - Hướng dẫn thanh toán

Xin chào {{customer_name}},

Cảm ơn bạn đã đặt hàng tại ElectroMart! 🎉

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📦 ĐƠN HÀNG #{{payment_code}}
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

{{#each items}}
• {{this.name}} x{{this.quantity}} — {{this.subtotal_vnd | format_vnd}}
{{/each}}

Tổng cộng: {{total_vnd | format_vnd}}

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
💳 HƯỚNG DẪN THANH TOÁN
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Quét mã QR bên dưới hoặc chuyển khoản thủ công:

🏦 Ngân hàng:    MB Bank
📋 Số tài khoản: {{bank_account_number}}
👤 Chủ tài khoản: {{bank_account_name}}
💰 Số tiền:      {{total_vnd | format_vnd}}
📝 Nội dung CK:  {{payment_code}}   ← BẮT BUỘC NHẬP ĐÚNG

[QR CODE IMAGE EMBEDDED]

⚠️ Lưu ý: Vui lòng nhập ĐÚNG nội dung chuyển khoản "{{payment_code}}"
để chúng tôi xác nhận thanh toán của bạn.

━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━
📍 THEO DÕI ĐƠN HÀNG
━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━

Mã theo dõi: {{order_id}}
Link: https://electromart.vn/track/{{order_id}}

Sau khi nhận được tiền, chúng tôi sẽ xử lý và giao hàng trong 1-3 ngày làm việc.

Cảm ơn bạn! ❤️
Team ElectroMart
```

---

## 8. Admin: Payment Confirmation Flow

The admin portal shows orders in `pending_payment` status with:
- Order details
- Payment code
- Amount to confirm
- "Mark as Paid" button + optional notes field

```
Admin sees order PAY-A3K9 | 445,000 VND | Pending
                    │
    [Human checks bank statement]
                    │
    [Admin clicks "Confirm Payment"]
                    │
                    ▼
    PATCH /admin/orders/{id}/payment
    { "confirmed": true, "notes": "Received 14:32" }
                    │
                    ▼
    1. Update orders.status → 'payment_confirmed'
    2. Update orders.payment_confirmed_at
    3. Insert payment_records event 'payment_received'
    4. [async] Email customer: "Payment confirmed, preparing your order"
    5. [async] Trigger inventory reservation
```

### Future: Automated Confirmation (Phase 2)
VietQR and some banks support webhook callbacks when a transfer is received matching a reference. When the bank supports this:
- Bank webhook → `POST /internal/payment/webhook`
- Verify signature → auto-confirm payment
- No human action needed for < 5,000,000 VND transfers

Design is ready for this — just add the webhook handler.

---

## 9. QR Storage Strategy

Generated QR PNGs are stored in MinIO:
```
minio/bucket: payment-qr/
  {order_id}/qr.png         ← full branded QR
  {order_id}/qr_raw.txt     ← raw EMVCo string (for regeneration)
```

The `GET /orders/:id/payment/qr` endpoint serves from MinIO with cache headers (`Cache-Control: max-age=86400` — QR doesn't change).

If VietQR API is down at order time: retry 3x, then store a "pending" flag. A recovery worker regenerates QRs for orders missing them every 15 minutes.

---

*Next: [06_FRONTEND_DESIGN.md](./06_FRONTEND_DESIGN.md)*
