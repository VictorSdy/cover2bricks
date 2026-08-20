<script setup lang="ts">
// English comments: main app to upload, crop, and submit to FastAPI backend.
// Now includes real-time preview using debounce.
// 'npm run dev' to start the frontend server.

import { ref } from 'vue'
import Cropper from 'cropperjs'
import debounce from 'lodash.debounce'

const fileInput = ref<HTMLInputElement | null>(null)
const imgEl = ref<HTMLImageElement | null>(null)
let cropper: Cropper | null = null

// In production (static serve), API is on the same origin
// In dev mode, Vite proxy forwards /convert to the backend
const backendUrl = ''

const bricksPerSide = ref(32)
const cellSize = ref(24)

const resultPngUrl = ref<string | null>(null)
const pdfBlobUrl = ref<string | null>(null)
const loading = ref(false)

/**
 * Send current cropped image to backend and update PNG preview in real time.
 * Debounced to avoid too many requests.
 */
const updatePreview = debounce(async () => {
  if (!cropper) return
  const canvas = cropper.getCroppedCanvas()
  if (!canvas) return

  const blob = await new Promise<Blob | null>(res => canvas.toBlob(b => res(b), 'image/png'))
  if (!blob) return

  const form = new FormData()
  form.append('file', blob, 'cropped.png')
  form.append('bricks', String(bricksPerSide.value))
  form.append('cell_size', String(cellSize.value))

  loading.value = true
  try {
    const resp = await fetch(`${backendUrl}/convert/png`, { method: 'POST', body: form })
    console.log('Réponse du serveur:', resp.status)
    if (resp.ok) {
      const blobResp = await resp.blob()
      if (resultPngUrl.value) URL.revokeObjectURL(resultPngUrl.value)
      resultPngUrl.value = URL.createObjectURL(blobResp)
      console.log('Nouvelle URL générée:', resultPngUrl.value)
    } else {
      console.error('Backend returned non-ok:', resp.status, resp.statusText)
    }
  } catch (error) {
    console.error('Erreur fetch:', error)
  } finally {
    loading.value = false
  }
}, 400)

/**
 * Handle file upload and initialize cropper.
 */
function onFileChange(e: Event) {
  const target = e.target as HTMLInputElement
  const f = target.files?.[0]
  if (!f) return
  const url = URL.createObjectURL(f)

  if (imgEl.value) {
    imgEl.value.src = url
    if (cropper) cropper.destroy()
    imgEl.value.onload = () => {
      cropper = new Cropper(imgEl.value as HTMLImageElement, {
        aspectRatio: 1,
        viewMode: 1,
        autoCropArea: 1,
        crop: () => updatePreview(), // auto-update preview when cropping
      })
    }
  }
}

/**
 * Generate PNG manually (button action, same endpoint as live preview).
 */
async function submitForPng() {
  if (!cropper) {
    alert('Please upload and crop an image first.')
    return
  }

  const canvas = cropper.getCroppedCanvas()
  if (!canvas) return
  const blob = await new Promise<Blob | null>(res => canvas.toBlob(b => res(b), 'image/png'))
  if (!blob) return

  const form = new FormData()
  form.append('file', blob, 'cropped.png')
  form.append('bricks', String(bricksPerSide.value))
  form.append('cell_size', String(cellSize.value))

  const resp = await fetch(`${backendUrl}/convert/png`, { method: 'POST', body: form })
  if (!resp.ok) {
    alert('Error from backend: ' + resp.statusText)
    return
  }
  const blobResp = await resp.blob()
  if (resultPngUrl.value) URL.revokeObjectURL(resultPngUrl.value)
  resultPngUrl.value = URL.createObjectURL(blobResp)
}

/**
 * Generate a PDF instruction plan from the cropped image.
 */
async function requestPdf() {
  if (!cropper) {
    alert('Please upload and crop an image first.')
    return
  }
  const canvas = cropper.getCroppedCanvas()
  if (!canvas) return
  const blob = await new Promise<Blob | null>(res => canvas.toBlob(b => res(b), 'image/png'))
  if (!blob) return

  const form = new FormData()
  form.append('file', blob, 'cropped.png')
  form.append('bricks', String(bricksPerSide.value))
  form.append('cell_size_mm', String(7.0))

  const resp = await fetch(`${backendUrl}/convert/pdf`, { method: 'POST', body: form })
  if (!resp.ok) {
    alert('Error from backend: ' + resp.statusText)
    return
  }
  const blobResp = await resp.blob()
  if (pdfBlobUrl.value) URL.revokeObjectURL(pdfBlobUrl.value)
  pdfBlobUrl.value = URL.createObjectURL(blobResp)
}

/**
 * Generate a PDF instruction plan with CSV from the cropped image.
 */
async function requestPdfWithCsv() {
  if (!cropper) {
    alert('Please upload and crop an image first.')
    return
  }
  const canvas = cropper.getCroppedCanvas()
  if (!canvas) return
  const blob = await new Promise<Blob | null>(res => canvas.toBlob(b => res(b), 'image/png'))
  if (!blob) return

  const form = new FormData()
  form.append('file', blob, 'cropped.png')
  form.append('bricks', String(bricksPerSide.value))
  form.append('cell_size_mm', String(7.0))
  form.append('include_csv', 'true')

  const resp = await fetch(`${backendUrl}/convert/pdf`, { method: 'POST', body: form })
  if (!resp.ok) {
    alert('Error from backend: ' + resp.statusText)
    return
  }
  const blobResp = await resp.blob()
  const downloadUrl = URL.createObjectURL(blobResp)
  
  // Créer un lien temporaire pour déclencher le téléchargement
  const a = document.createElement('a')
  a.href = downloadUrl
  a.download = 'lego_plan_with_parts.zip'
  document.body.appendChild(a)
  a.click()
  document.body.removeChild(a)
  URL.revokeObjectURL(downloadUrl)
}
</script>

<template>
  <div class="app">
    <!-- Header -->
    <header class="header">
      <div class="logo">
        <div class="logo-icon"><div class="stud"></div></div>
        <div>
          <h1>Cover<span>2</span>Bricks</h1>
          <small>Image → LEGO Mosaic</small>
        </div>
      </div>
      <span class="badge">✦ v2.0</span>
    </header>

    <!-- Main -->
    <div class="main-grid">
      <!-- Left: controls -->
      <div>
        <!-- Upload -->
        <div class="upload-zone" @click="fileInput?.click()">
          <div class="brick-icon"></div>
          <h3>Drop an image here</h3>
          <p>or click to browse · PNG, JPEG, WebP</p>
          <input type="file" accept="image/*" @change="onFileChange" ref="fileInput" hidden />
        </div>

        <!-- Controls -->
        <div class="controls">
          <div class="control-row">
            <div class="control-group">
              <label>🧩 Resolution</label>
              <select v-model="bricksPerSide">
                <option value="32">32 × 32 (1 baseplate)</option>
                <option value="64">64 × 64 (4 baseplates)</option>
              </select>
            </div>
            <div class="control-group">
              <label>🔍 Cell size (px)</label>
              <input type="number" v-model.number="cellSize" min="4" max="64" />
            </div>
          </div>
        </div>

        <!-- Actions -->
        <div class="actions">
          <button class="btn btn-primary" @click="submitForPng" :disabled="loading">
            <span v-if="loading">⏳</span><span v-else>🔄</span> Generate Preview
          </button>
          <button class="btn btn-gold" @click="requestPdf" :disabled="loading">📄 PDF Plan</button>
          <button class="btn btn-secondary" @click="requestPdfWithCsv" :disabled="loading">📦 PDF + CSV</button>
        </div>

        <!-- Crop area -->
        <div class="crop-section">
          <h3>✂️ Crop (square)</h3>
          <div class="crop-area">
            <img ref="imgEl" />
          </div>
        </div>
      </div>

      <!-- Right: mosaic preview -->
      <div class="mosaic-card">
        <h3>✦ Mosaic Preview</h3>

        <div v-if="loading" class="loading-state">
          <div class="brick-spinner"></div>
          <span>Generating mosaic...</span>
        </div>

        <template v-if="resultPngUrl && !loading">
          <div class="mosaic-container">
            <img :src="resultPngUrl" class="mosaic-img" />
          </div>
          <div class="mosaic-links">
            <a :href="resultPngUrl" download="lego_preview.png" class="download-link">⬇ Download PNG</a>
          </div>
        </template>

        <div v-if="!resultPngUrl && !loading" class="empty-state">
          <div class="empty-brick"></div>
          <span>Upload an image to see preview</span>
        </div>

        <!-- PDF section -->
        <div v-if="pdfBlobUrl && !loading" class="pdf-section">
          <h3>📄 PDF Plan</h3>
          <div class="pdf-actions">
            <a :href="pdfBlobUrl" download="lego_plan.pdf" class="btn btn-primary">⬇ Download PDF</a>
          </div>
          <div class="pdf-preview">
            <embed :src="pdfBlobUrl" type="application/pdf" />
          </div>
        </div>
      </div>
    </div>
  </div>
</template>

<style>
/* ── Reset & base ─────────────────────────────────────── */
*, *::before, *::after { box-sizing: border-box; }

body {
  margin: 0;
  background: radial-gradient(ellipse at 50% 0%, #1a1a30 0%, #0a0a12 100%);
  font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
  color: #eee;
  min-height: 100vh;
}

/* ── App card ──────────────────────────────────────────── */
.app {
  max-width: 1060px;
  margin: 24px auto;
  padding: 28px;
  background: linear-gradient(150deg, #14142a 0%, #1a1a32 60%, #121224 100%);
  border-radius: 28px;
  box-shadow:
    0 25px 80px rgba(0,0,0,0.7),
    0 0 0 1px rgba(255,255,255,0.04),
    inset 0 1px 0 rgba(255,255,255,0.03);
  border: 1px solid rgba(255,255,255,0.04);
}

/* ── Header ───────────────────────────────────────────── */
.header {
  display: flex;
  justify-content: space-between;
  align-items: center;
  margin-bottom: 28px;
  padding-bottom: 16px;
  border-bottom: 2px solid rgba(227,0,11,0.20);
}

.logo { display: flex; align-items: center; gap: 16px; }

.logo-icon {
  width: 44px; height: 44px;
  background: #E3000B;
  border-radius: 5px;
  position: relative;
  display: flex;
  align-items: center; justify-content: center;
  flex-shrink: 0;
  box-shadow:
    0 4px 0 #a00008,
    0 6px 12px rgba(227,0,11,0.3);
  transform: perspective(400px) rotateX(3deg);
}
.logo-icon .stud {
  width: 18px; height: 18px;
  border-radius: 50%;
  background: radial-gradient(circle at 40% 35%, #ff3a3a, #c50009 60%, #8a0006);
  box-shadow: inset 0 -2px 3px rgba(0,0,0,0.4), 0 1px 2px rgba(255,255,255,0.15);
}
.logo-icon::before {
  content: '';
  position: absolute;
  top: 6px; left: 6px;
  width: 10px; height: 10px;
  border-radius: 50%;
  background: radial-gradient(circle at 40% 30%, #ff6b6b, transparent 70%);
  opacity: 0.5;
}
.logo-icon::after {
  content: '';
  position: absolute;
  bottom: 0; left: 10%; width: 80%; height: 5px;
  background: linear-gradient(to bottom, transparent, rgba(0,0,0,0.15));
  border-radius: 0 0 4px 4px;
}

.logo h1 {
  font-size: 22px; font-weight: 800;
  letter-spacing: -0.5px;
  text-shadow: 0 2px 8px rgba(0,0,0,0.3);
  margin: 0;
}
.logo h1 span { color: #E3000B; }
.logo small {
  display: block; font-size: 11px;
  color: #777; font-weight: 400;
  letter-spacing: 0.3px;
}

.badge {
  background: rgba(255,213,0,0.1);
  color: #FFD500; font-size: 12px;
  padding: 6px 16px; border-radius: 20px;
  border: 1px solid rgba(255,213,0,0.15);
  font-weight: 600;
  white-space: nowrap;
}

/* ── Layout ───────────────────────────────────────────── */
.main-grid {
  display: grid;
  grid-template-columns: 1.1fr 0.9fr;
  gap: 28px;
}

/* ── Upload zone ──────────────────────────────────────── */
.upload-zone {
  background: rgba(255,255,255,0.02);
  border: 2px dashed rgba(255,255,255,0.08);
  border-radius: 18px;
  padding: 32px 20px;
  text-align: center;
  cursor: pointer;
  transition: all 0.3s;
  position: relative;
  overflow: hidden;
}
.upload-zone::before {
  content: '';
  position: absolute;
  inset: 0;
  background: radial-gradient(circle at 50% 30%, rgba(227,0,11,0.03), transparent 70%);
  opacity: 0;
  transition: opacity 0.3s;
}
.upload-zone:hover::before { opacity: 1; }
.upload-zone:hover {
  border-color: rgba(227,0,11,0.3);
  background: rgba(227,0,11,0.02);
}

.brick-icon {
  width: 48px; height: 20px;
  background: #E3000B;
  border-radius: 3px;
  margin: 0 auto 10px;
  position: relative;
  box-shadow: 0 3px 0 #a00008;
  opacity: 0.7;
  transition: all 0.3s;
}
.brick-icon::after {
  content: '';
  position: absolute;
  top: -5px; left: 8px; right: 8px; height: 9px;
  background: #E3000B;
  border-radius: 50%;
  box-shadow: inset 0 -2px 3px rgba(0,0,0,0.3);
}
.upload-zone:hover .brick-icon {
  opacity: 1;
  transform: translateY(-2px);
}

.upload-zone h3 { font-size: 16px; font-weight: 500; margin: 0 0 4px; }
.upload-zone p { font-size: 13px; color: #777; margin: 0; }

/* ── Controls ─────────────────────────────────────────── */
.controls { margin-top: 18px; }

.control-row {
  display: flex;
  gap: 14px;
  flex-wrap: wrap;
}

.control-group {
  flex: 1;
  min-width: 130px;
}
.control-group label {
  display: block;
  font-size: 11px;
  color: #888;
  margin-bottom: 6px;
  text-transform: uppercase;
  letter-spacing: 0.8px;
  font-weight: 600;
}
.control-group select,
.control-group input {
  width: 100%;
  background: rgba(255,255,255,0.04);
  border: 1px solid rgba(255,255,255,0.08);
  border-radius: 10px;
  padding: 10px 14px;
  color: #eee;
  font-size: 14px;
  outline: none;
  transition: border 0.2s;
}
.control-group select:focus,
.control-group input:focus {
  border-color: #E3000B;
}
.control-group select option { background: #1a1a2e; color: #eee; }

/* ── Crop section ─────────────────────────────────────── */
.crop-section {
  margin-top: 20px;
}
.crop-section h3 {
  font-size: 13px; color: #999;
  margin: 0 0 10px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.crop-area {
  width: 100%;
  aspect-ratio: 1;
  border: 1px solid rgba(255,255,255,0.06);
  border-radius: 12px;
  overflow: hidden;
  background: rgba(0,0,0,0.3);
  max-height: 300px;
}
.crop-area img {
  max-width: 100%;
  max-height: 100%;
  display: block;
}

/* ── Mosaic preview card ──────────────────────────────── */
.mosaic-card {
  background: rgba(0,0,0,0.25);
  border-radius: 18px;
  padding: 18px;
  text-align: center;
  border: 1px solid rgba(255,255,255,0.03);
}
.mosaic-card h3 {
  font-size: 13px; color: #888;
  margin: 0 0 14px;
  text-transform: uppercase;
  letter-spacing: 0.8px;
}

.mosaic-container {
  background: #2a2a2a;
  border-radius: 8px;
  padding: 8px;
  box-shadow:
    inset 0 2px 6px rgba(0,0,0,0.4),
    0 4px 16px rgba(0,0,0,0.3);
  margin-bottom: 10px;
}
.mosaic-img {
  width: 100%;
  display: block;
  border-radius: 4px;
}

.mosaic-links { margin-bottom: 8px; }
.download-link {
  color: #FFD500;
  font-size: 13px;
  font-weight: 600;
  text-decoration: none;
  transition: opacity 0.2s;
}
.download-link:hover { opacity: 0.8; }

/* ── Empty / Loading states ───────────────────────────── */
.empty-state, .loading-state {
  padding: 40px 20px;
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 12px;
  color: #666;
  font-size: 14px;
}
.empty-brick {
  width: 40px; height: 16px;
  background: #333;
  border-radius: 2px;
  opacity: 0.4;
}
.empty-brick::after {
  content: '';
  display: block;
  width: 28px; height: 6px;
  background: #333;
  border-radius: 50%;
  margin: -4px auto 0;
}

@keyframes brickSpin {
  0% { transform: perspective(400px) rotateX(3deg) rotateZ(0deg); }
  100% { transform: perspective(400px) rotateX(3deg) rotateZ(360deg); }
}
.brick-spinner {
  width: 32px; height: 32px;
  background: #E3000B;
  border-radius: 4px;
  animation: brickSpin 1.2s linear infinite;
  box-shadow: 0 3px 0 #a00008;
}

/* ── PDF section ───────────────────────────────────────── */
.pdf-section {
  border-top: 1px solid rgba(255,255,255,0.06);
  padding-top: 16px;
  margin-top: 16px;
}
.pdf-section h3 {
  font-size: 13px; color: #999;
  margin: 0 0 12px;
  text-transform: uppercase;
  letter-spacing: 0.5px;
}
.pdf-actions { margin-bottom: 12px; }
.pdf-preview {
  height: 400px;
  border-radius: 10px;
  overflow: hidden;
  border: 1px solid rgba(255,255,255,0.06);
}
.pdf-preview embed {
  width: 100%;
  height: 100%;
}

/* ── Buttons ─────────────────────────────────────────── */
.actions {
  display: flex;
  gap: 10px;
  margin-top: 20px;
  flex-wrap: wrap;
}

.btn {
  padding: 10px 20px;
  border-radius: 12px;
  border: none;
  font-size: 13px;
  font-weight: 600;
  cursor: pointer;
  transition: all 0.2s;
  display: inline-flex;
  align-items: center;
  gap: 8px;
  font-family: inherit;
}
.btn:disabled {
  opacity: 0.5;
  cursor: not-allowed;
  transform: none !important;
}

.btn-primary {
  background: linear-gradient(135deg, #E3000B 0%, #b80009 100%);
  color: white;
  box-shadow: 0 4px 14px rgba(227,0,11,0.35);
}
.btn-primary:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 6px 24px rgba(227,0,11,0.5);
}

.btn-gold {
  background: linear-gradient(135deg, #FFD500 0%, #e6bf00 100%);
  color: #1a1a2e;
  box-shadow: 0 4px 14px rgba(255,213,0,0.25);
}
.btn-gold:hover:not(:disabled) {
  transform: translateY(-2px);
  box-shadow: 0 6px 20px rgba(255,213,0,0.35);
}

.btn-secondary {
  background: rgba(255,255,255,0.05);
  color: #bbb;
  border: 1px solid rgba(255,255,255,0.08);
}
.btn-secondary:hover:not(:disabled) {
  background: rgba(255,255,255,0.1);
  color: white;
}

/* ── Responsive ───────────────────────────────────────── */
@media (max-width: 720px) {
  .app { padding: 16px; margin: 12px; }
  .main-grid { grid-template-columns: 1fr; }
}
</style>
