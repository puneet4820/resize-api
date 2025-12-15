# Resize API (Desktop + Mobile) for Vercel

## Endpoints
- GET `/health`
- POST `/process-dual` (multipart/form-data)

## POST /process-dual fields
- `file` (binary) **required**
- Optional bbox (0..1000): `bbox_x1`,`bbox_y1`,`bbox_x2`,`bbox_y2` (defaults to full image)
- Optional sizes:
  - `desktop_w`,`desktop_h` (defaults 1920x1080)
  - `mobile_w`,`mobile_h` (defaults 1080x1920)
- Optional: `jpg_quality` (50..95, default 90)

Response: a `.zip` containing two JPEGs (desktop + mobile).

## n8n tip
In the HTTP Request node:
- Send Body: Form-Data (Multipart)
- Add Binary Field:
  - Name: `file`
  - Input Data Field Name: (your incoming binary property, often `data`)
- Response: File (Binary), e.g. property `zip`
