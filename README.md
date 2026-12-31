# Cover2Bricks

Turn a vinyl cover, or any image, into a LEGO mosaic: live preview, printable
build plan and parts list ready to order.

## Features

- Drop an image, crop it, see the mosaic update live
- 32×32 studs (25.6 cm, one baseplate) or 64×64 (51.2 cm, four baseplates)
- 43 LEGO colours, matched with the CIEDE2000 perceptual colour difference
- Optional colour limit (fewer different parts to buy) and dithering
- PDF plan in English or French: parts checklist, one numbered grid per baseplate,
  assembly page
- CSV parts list with LEGO element numbers
- Realistic interactive 3D view (true part dimensions, glossy plastic, shadows), with the four plates shown apart at 64×64
- Interface in English and French
- Dedicated phone layout: viewer on top, tabs within thumb reach, PDF sharing, can be
  added to the home screen (sharing and installing need HTTPS)

At 64×64, the four baseplates are joined by 1×2 plates laid across the seams. They
replace pairs of 1×1 plates of the same colour, so they do not show. Where no
matching pair exists, one stud is recoloured to its neighbour's colour.

## Quick start

With Docker and its Compose plugin:

```bash
./deploy.sh        # or: docker compose up -d --build
```

Then open **http://localhost:8000**.

To change the port or open the app to the local network, copy `.env.example` to
`.env` and edit it. The app has no login: only expose it on a network you trust.

## Putting it online

On a server with ports 80 and 443 open and a domain name pointing to it:

```bash
echo "DOMAIN=bricks.example.com" >> .env
docker compose -f docker-compose.yml -f docker-compose.public.yml up -d --build
```

[Caddy](https://caddyserver.com/) then obtains and renews the HTTPS certificate. This
setup also limits each visitor's conversions per minute (`RATE_LIMIT_PER_MINUTE`, 120
by default, counted separately by each of the two workers) and the memory the app may use.

The app stores nothing: no account, no database, no cookie, and uploaded images are
discarded once converted. The language choice stays in the browser. Before offering the
service to the public, add the legal notices your country requires.

## Development

Requires Python 3.11+ and Node.js 20.19+ or 22.12+.

```bash
make dev           # backend on :8000, frontend with hot reload on :5173
make test          # backend tests
```

If port 8000 is taken: `BACKEND_PORT=8001 make dev`.

```
backend/
  main.py             API and static files
  mosaic.py           image to mosaic, seam connectors, parts list, preview
  protection.py       security headers, size and rate limits
  color.py            L*a*b* conversion and CIEDE2000
  palette.py          palette loader
  colorspalette.csv   colours, with the element numbers of the 1x1 and 1x2 plates
  pdf_builder.py      PDF plan
frontend/src/
  pieces.ts, studio.ts  3D parts and lighting
  App.vue             single-page interface
  Mosaic3D.vue        3D view (Three.js, loaded on demand)
  i18n.ts             English and French texts
docs/exigences.md     requirements (in French)
```

## API

All endpoints are `POST` with a multipart form. Interactive documentation: `/docs`.

| Endpoint | Returns |
|----------|---------|
| `/convert` | JSON: preview (base64 PNG), matrix, palette, connectors, parts, info |
| `/convert/png` | Preview PNG |
| `/convert/pdf` | PDF plan, or ZIP (plan + CSV) with `include_csv=true` |
| `/convert/bricks.csv` | Parts list |

| Field | Default | Description |
|-------|---------|-------------|
| `file` | required | Image, 25 MB and 25 megapixels maximum |
| `bricks` | `32` | `32` or `64` |
| `max_colors` | none | 2 to 43 |
| `dither` | `false` | Floyd-Steinberg dithering |
| `crop_left`, `crop_top`, `crop_right`, `crop_bottom` | none | Crop in pixels, all four or none |
| `cell_size` | `16` | Pixels per stud in the preview, 4 to 48 |
| `lang` | `en` | PDF language, `en` or `fr` |

## Ordering parts

The CSV has the columns `elementId,quantity`, for the LEGO Pick a Brick list upload.
BrickLink uses other identifiers and does not accept this file. LEGO's range changes
over time: some elements may be unavailable, in which case lowering the colour limit
or picking a neighbouring colour helps. Element numbers were checked against the
[Rebrickable](https://rebrickable.com/downloads/) catalogue in December 2026.

## Credits and licence

Based on the original Cover2Bricks by Mourougen Marimoutou. Licensed under the GNU
GPL v3, see [LICENSE](LICENSE).

LEGO® is a trademark of the LEGO Group, which does not sponsor or endorse this project.
