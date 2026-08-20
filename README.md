# Cover2Bricks

A web application that converts vinyl cover images or regular images into LEGO mosaic building instructions.

## Features

- Upload and crop images
- Convert images to LEGO-compatible colors
- Generate building instructions in PDF format
- Export brick parts list in CSV format
- Support for 32x32 bricks (~25x25 cm) and 64x64 bricks (~50x50 cm) builds
- Real-time preview of the mosaic

## Quick Start (Docker — recommended)

Requires Docker. One command:

```bash
~/cover2bricks
```

Or from the project directory:

```bash
cd ~/dev/python/cover2bricks
docker compose up -d
```

Open **http://localhost:8000** in your browser.

The first run builds the Docker image automatically (multi-stage: Node build → Python slim runtime).

### Custom port

```bash
COVER2BRICKS_PORT=9000 docker compose up -d
```

Or copy `.env.example` to `.env` and edit.

## Development (hot-reload)

Requires Node.js 16+ and Python 3.8+ locally.

```bash
cd ~/dev/python/cover2bricks
bash backend/dev.sh
```

This starts:
- Backend on http://localhost:8000 (uvicorn with --reload)
- Frontend on http://localhost:5173 (Vite dev server with API proxy)

## Project Structure

```
cover2bricks/
├── Dockerfile              # Multi-stage build for production
├── docker-compose.yml      # One-command deployment
├── .env.example            # Configuration template
├── deploy.sh               # Build & deploy script
├── Makefile                # Convenience commands
├── backend/
│   ├── main.py             # FastAPI app
│   ├── utils.py            # Image processing utilities
│   ├── palette.py          # LEGO color palette loader
│   ├── colorspalette.csv   # LEGO color database
│   └── requirements.txt    # Python dependencies
├── frontend/
│   ├── src/App.vue         # Vue 3 SPA
│   ├── src/main.ts         # Entry point
│   └── vite.config.ts      # Vite configuration
└── output/                 # Generated PDFs and CSVs
```

## Output Files

- **PDF**: Building instructions with color grid and parts list
- **CSV**: Parts list compatible with BrickLink/LEGO ordering systems

The PDF file can be downloaded on its own or in a zip file with the parts list file.

## Technical Requirements

### Production (Docker)
- Docker Engine 24+

### Development (local)
- Python 3.8+
- Node.js 16+
- npm

## TODO

- [ ] Automatic addition of 1x2 bricks to connect the 32x32 plates together