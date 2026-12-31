<script setup lang="ts">
// Upload and crop an image, preview the LEGO mosaic live, download the plan.
import {
  computed, defineAsyncComponent, nextTick, onBeforeUnmount, onMounted, ref, shallowRef, useTemplateRef, watch,
} from 'vue'
import Cropper from 'cropperjs'
import debounce from 'lodash.debounce'
import { initialLang, messages, type Lang } from './i18n'
import ImageSource from './ImageSource.vue'
import type { Mosaic } from './types'

// Three.js is heavy: the page shows first, then fetches it at once. Waiting for the first image
// would let an update of the site remove this very file in the meantime.
const load3d = () => import('./Mosaic3D.vue')
onMounted(() => { load3d().catch(() => { /* tried again when the view opens */ }) })
const Mosaic3D = defineAsyncComponent({
  loader: load3d,
  onError: (e, _retry, fail) => {
    fail()
    on3dFailed(e)
  },
})

const lang = ref<Lang>(initialLang())
const t = computed(() => messages[lang.value])

const fileInput = ref<HTMLInputElement | null>(null)
const cameraInput = ref<HTMLInputElement | null>(null)
const sourceDialog = ref<HTMLDialogElement | null>(null)
const imgEl = ref<HTMLImageElement | null>(null)
const hasImage = ref(false)
const dragging = ref(false)

const bricks = ref('32')
const maxColors = ref('')
const dither = ref(false)

// shallowRef: thousands of cells that never change individually
const result = shallowRef<Mosaic | null>(null)
const view = ref<'2d' | '3d'>('3d')
const exploded = ref(false)
// Small screens show one section at a time, see the mobile part of style.css
const TABS = {
  crop: 'M6 2v16h16M2 6h16v16',
  settings: 'M4 7h9m5 0h2M4 17h2m5 0h9M15.5 4.5v5M8.5 14.5v5',
  parts: 'M4 6h.01M9 6h11M4 12h.01M9 12h11M4 18h.01M9 18h11',
  export: 'M12 3v12m-5-5 5 5 5-5M4 20h16',
}
type Tab = keyof typeof TABS
const tab = ref<Tab>('crop')
const touch = matchMedia('(pointer: coarse)').matches
// Same limits as the phone layout in style.css
const phoneQuery = matchMedia('(max-width: 900px), (max-height: 500px)')
const phone = ref(phoneQuery.matches)
phoneQuery.addEventListener('change', e => { phone.value = e.matches })

const modelKey = ref(0) // changing it rebuilds the 3D view
const viewer = useTemplateRef<{ recenter: () => void }>('viewer')
const away = ref(false) // the camera has left its starting point
const pdfUrl = ref<string | null>(null)
const pdfFile = shallowRef<File | null>(null)
const previewing = ref(false)
const exporting = ref(false)
const error = ref('')

const imageUrl = computed(() => `data:image/png;base64,${result.value?.image_png_base64}`)
// Colours, joints and baseplate are bought and used differently: listed apart
const partGroups = computed(() =>
  (['plate_1x1', 'plate_1x2', 'baseplate'] as const).map(kind => {
    const parts = (result.value?.parts ?? []).filter(p => p.kind === kind)
    return { kind, parts, count: parts.reduce((n, p) => n + p.count, 0) }
  }).filter(group => group.count),
)
const pieces = computed(() =>
  partGroups.value.reduce((n, group) => n + (group.kind === 'baseplate' ? 0 : group.count), 0),
)

let cropper: Cropper | null = null
let cropData: Cropper.Data | undefined // current crop, in pixels of the source image
let sourceUrl = ''
let previewRequest: AbortController | null = null
// Changes with every crop or setting, so that outdated answers can be dropped
let revision = 0

class BusyError extends Error {}

function showError(e: unknown) {
  console.error(e)
  error.value = e instanceof BusyError ? t.value.errorBusy : t.value.errorServer
}

// Hint under the 3D view: until first touched, then for a moment when gestures change
type Hint = 'hint3d' | 'hintTap' | 'hintFull' | 'hintClose'
const hint = ref<Hint | null>(touch ? 'hintTap' : 'hint3d')
let hintTimer = 0
let closeHintSeen = false

function flashHint(name: Hint) {
  hint.value = name
  clearTimeout(hintTimer)
  hintTimer = window.setTimeout(() => { hint.value = null }, 5000)
}

function onClose(close: boolean) {
  if (!touch || !full.value || !close || closeHintSeen) return
  closeHintSeen = true
  flashHint('hintClose')
}

/** The 3D button always leads to the same known view: whole mosaic, assembled, seen from the start. */
async function show3d() {
  exploded.value = false
  if (view.value === '2d') {
    view.value = '3d'
    return
  }
  await nextTick() // the starting point depends on the size of the assembled mosaic
  viewer.value?.recenter()
}

// Full screen. The stage covers the page with CSS, since iPhones refuse the real full
// screen to web pages; where it is available, it also hides the browser's own bars.
const stageEl = ref<HTMLElement | null>(null)
const full = ref(false)

function enterFull() {
  full.value = true
  if (touch && view.value === '3d') flashHint('hintFull')
  history.pushState({ full: true }, '') // the phone's Back gesture must only close this view
  stageEl.value?.requestFullscreen?.().catch(() => { /* the CSS version remains */ })
}

function leaveFull() {
  if (!full.value) return
  full.value = false
  hint.value = null
  if (document.fullscreenElement) document.exitFullscreen()
  if (history.state?.full) history.back()
}

function onFullscreenChange() {
  if (!document.fullscreenElement) leaveFull() // closed by the browser itself
}
const onKeydown = (e: KeyboardEvent) => { if (e.key === 'Escape') leaveFull() }
onMounted(() => {
  addEventListener('popstate', leaveFull)
  addEventListener('keydown', onKeydown)
  document.addEventListener('fullscreenchange', onFullscreenChange)
})
onBeforeUnmount(() => {
  removeEventListener('popstate', leaveFull)
  removeEventListener('keydown', onKeydown)
  document.removeEventListener('fullscreenchange', onFullscreenChange)
})

/** The 3D code could not be fetched: network trouble, or the site was updated meanwhile. */
function on3dFailed(e: unknown) {
  console.error(e)
  view.value = '2d'
  error.value = t.value.errorLoad3d
}

/** A tap on the mosaic, as opposed to a drag or a pinch, opens it in full screen. */
let press: { x: number; y: number; time: number } | null = null
function onPress(e: PointerEvent) {
  if (hint.value === 'hint3d' || hint.value === 'hintTap') hint.value = null
  press = e.isPrimary && touch && !full.value ? { x: e.clientX, y: e.clientY, time: e.timeStamp } : null
}
function onRelease(e: PointerEvent) {
  if (press && e.isPrimary && e.timeStamp - press.time < 350
    && Math.hypot(e.clientX - press.x, e.clientY - press.y) < 10) enterFull()
  press = null
}

// Phones: pinching must zoom the mosaic, never the page. Safari ignores the viewport
// setting for this and needs its own gesture event cancelled.
const stopPageZoom = (e: Event) => { if (touch) e.preventDefault() }

// Nor must a double tap. Buttons are left alone, so that quick presses all count.
let lastTouchEnd = 0
function stopDoubleTap(e: TouchEvent) {
  const quick = e.timeStamp - lastTouchEnd < 400
  lastTouchEnd = e.timeStamp
  const onControl = (e.target as Element).closest?.('button, a, label, select, input')
  if (quick && !onControl && e.cancelable) e.preventDefault()
}
onMounted(() => {
  document.addEventListener('gesturestart', stopPageZoom)
  document.addEventListener('touchend', stopDoubleTap, { passive: false })
})
onBeforeUnmount(() => {
  document.removeEventListener('gesturestart', stopPageZoom)
  document.removeEventListener('touchend', stopDoubleTap)
})

/** Browsers ignore a tap made just after a swipe, taking it for a way to stop the motion.
 *  The buttons over the mosaic must always answer: press them as the finger lifts. */
function onToolTouch(e: TouchEvent) {
  const button = (e.target as Element).closest('button')
  const { clientX, clientY } = e.changedTouches[0]
  if (!button?.contains(document.elementFromPoint(clientX, clientY))) return
  e.preventDefault() // no second click from the browser
  button.click()
}

function on3dUnsupported() {
  view.value = '2d'
  error.value = t.value.error3d
}

/** Send the current crop and settings to the backend; throws on failure. */
async function post(path: string, extra: Record<string, string> = {}, signal?: AbortSignal) {
  // 1024 px is plenty for 64 studs and keeps uploads small
  const canvas = cropper?.getCroppedCanvas({ maxWidth: 1024, maxHeight: 1024, fillColor: '#fff' })
  const blob = canvas && (await new Promise<Blob | null>(done => canvas.toBlob(done, 'image/png')))
  if (!blob) throw new Error('empty crop')

  const form = new FormData()
  form.append('file', blob, 'cropped.png')
  form.append('bricks', bricks.value)
  form.append('dither', String(dither.value))
  if (maxColors.value) form.append('max_colors', maxColors.value)
  for (const [key, value] of Object.entries(extra)) form.append(key, value)

  const resp = await fetch(path, { method: 'POST', body: form, signal })
  if (resp.status === 429 || resp.status === 503) throw new BusyError()
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`)
  return resp
}

const updatePreview = debounce(async () => {
  previewRequest?.abort()
  const request = (previewRequest = new AbortController())
  previewing.value = true
  try {
    const body: Mosaic = await (await post('/convert', {}, request.signal)).json()
    if (request.signal.aborted) return
    result.value = body
    error.value = ''
  } catch (e) {
    if (request.signal.aborted) return
    showError(e)
  } finally {
    if (previewRequest === request) previewing.value = false
  }
}, 300)

function clearPdf() {
  if (pdfUrl.value) URL.revokeObjectURL(pdfUrl.value)
  pdfUrl.value = null
  pdfFile.value = null
}

/** The crop or a setting changed: any PDF shown is outdated. */
function onChange() {
  if (!cropper) return
  revision++
  clearPdf()
  updatePreview()
}

watch([bricks, maxColors, dither], onChange)
watch(lang, value => {
  document.documentElement.lang = value
  try { localStorage.setItem('lang', value) } catch { /* storage blocked: not essential */ }
  revision++
  clearPdf()
}, { flush: 'sync' })
document.documentElement.lang = lang.value

async function loadFile(file?: File) {
  if (!file) return
  const url = URL.createObjectURL(file)
  // Decode first, so that a bad file leaves the current image untouched
  const probe = new Image()
  probe.src = url
  try {
    await probe.decode()
  } catch {
    URL.revokeObjectURL(url)
    error.value = t.value.errorImage
    return
  }

  error.value = ''
  cropper?.destroy()
  cropper = null
  if (sourceUrl) URL.revokeObjectURL(sourceUrl)
  sourceUrl = url
  hasImage.value = true
  tab.value = 'crop'
  await nextTick() // Cropper.js measures its container, which must be visible
  const img = imgEl.value!
  img.src = url
  await img.decode()
  cropData = undefined
  startCropper()
}

function startCropper() {
  cropper = new Cropper(imgEl.value!, {
    aspectRatio: 1,
    viewMode: 1,
    autoCropArea: 1,
    toggleDragModeOnDblclick: false,
    responsive: false, // its own resizing drifts, see onCropResize
    minContainerWidth: 0, // 200 by default, too wide for a phone held sideways
    minContainerHeight: 0,
    data: cropData,
    crop: onCrop,
  })
}

/** Cropper.js also reports a crop when it is merely redrawn: ignore those. */
function onCrop({ detail }: Cropper.CropEvent) {
  const before = cropData
  if (before && (['x', 'y', 'width'] as const).every(k => Math.abs(before[k] - detail[k]) < 1)) return
  cropData = { ...detail }
  onChange()
}

/** The crop area changed size (window resized, phone turned): redraw the same crop. */
let cropWidth = 0
const cropObserver = new ResizeObserver(([{ contentRect }]) => {
  if (!contentRect.width || contentRect.width === cropWidth) return
  cropWidth = contentRect.width
  if (!cropper) return
  cropper.destroy()
  startCropper()
})
onMounted(() => cropObserver.observe(imgEl.value!.parentElement!))

function pickImage(source: 'camera' | 'library') {
  sourceDialog.value?.close()
  ;(source === 'camera' ? cameraInput : fileInput).value?.click()
}

function replaceImage() {
  if (touch) sourceDialog.value?.showModal()
  else fileInput.value?.click()
}

function onFileChange(e: Event) {
  const input = e.target as HTMLInputElement
  loadFile(input.files?.[0])
  input.value = '' // lets the same file be picked again
}

function onDrop(e: DragEvent) {
  dragging.value = false
  loadFile(e.dataTransfer?.files[0])
}

function download(url: string, filename: string) {
  const a = document.createElement('a')
  a.href = url
  a.download = filename
  a.click()
}

// The share sheet only exists on some browsers, and only over HTTPS
const canShare = computed(() =>
  touch && !!pdfFile.value && !!navigator.canShare?.({ files: [pdfFile.value] }))

async function sharePdf() {
  try {
    await navigator.share({ files: [pdfFile.value!] })
  } catch (e) {
    if ((e as Error).name !== 'AbortError') console.error(e) // closed by the user
  }
}

// Large screens read the plan in a window above the page. Phones cannot embed a PDF: they get
// download and share buttons instead.
const pdfDialog = ref<HTMLDialogElement | null>(null)
const pdfOpen = ref(false)

function openPlan() {
  if (!phone.value) {
    pdfOpen.value = true
    pdfDialog.value?.showModal()
  }
  if (!pdfUrl.value) exportPlan(false)
}

async function exportPlan(withCsv: boolean) {
  const requested = revision
  exporting.value = true
  try {
    const resp = await post('/convert/pdf', { lang: lang.value, include_csv: String(withCsv) })
    const blob = await resp.blob()
    const url = URL.createObjectURL(blob)
    if (withCsv) {
      download(url, 'cover2bricks.zip')
      setTimeout(() => URL.revokeObjectURL(url), 10_000)
    } else if (requested === revision) {
      clearPdf()
      pdfUrl.value = url
      pdfFile.value = new File([blob], 'cover2bricks.pdf', { type: 'application/pdf' })
    } else {
      URL.revokeObjectURL(url)
    }
    error.value = ''
  } catch (e) {
    pdfDialog.value?.close() // or it would hide the message
    showError(e)
  } finally {
    exporting.value = false
  }
}

onBeforeUnmount(() => {
  updatePreview.cancel()
  previewRequest?.abort()
  cropObserver.disconnect()
  cropper?.destroy()
  clearPdf()
  if (sourceUrl) URL.revokeObjectURL(sourceUrl)
})
</script>

<template>
  <!-- Dropping next to the zone must not make the browser leave the page -->
  <div
    class="app"
    :class="{ empty: !hasImage, 'pdf-ready': pdfUrl }"
    :data-tab="tab"
    @dragover.prevent="dragging = true"
    @dragleave.self="dragging = false"
    @drop.prevent="onDrop"
  >
    <header class="bar">
      <h1 class="brand">
        <img src="/logo.svg" alt="" />
        Cover2Bricks
      </h1>
      <button class="lang" :aria-label="t.switchLang" @click="lang = lang === 'fr' ? 'en' : 'fr'">
        {{ lang === 'fr' ? 'English' : 'Français' }}
      </button>
    </header>

    <p v-if="error" class="error" role="alert">{{ error }}</p>

    <main class="workspace">
      <div class="stage-area">
        <section ref="stageEl" class="stage" :class="{ dragging, full }">
          <div v-if="!result && (previewing || touch)" class="upload-zone">
            <span v-if="previewing" class="spinner"></span>
            <strong>{{ previewing ? t.generating : t.dropImageTouch }}</strong>
            <ImageSource v-if="!previewing" :camera="t.takePhoto" :library="t.chooseImage" @pick="pickImage" />
          </div>
          <button v-else-if="!result" class="upload-zone" @click="fileInput?.click()">
            <strong>{{ t.dropImage }}</strong>
            <span>{{ t.dropHint }}</span>
          </button>

          <template v-else>
            <div class="viewer" :class="{ busy: previewing }" @pointerdown="onPress" @pointerup="onRelease" @pointercancel="press = null">
              <Mosaic3D
                v-if="view === '3d'"
                ref="viewer"
                :key="modelKey"
                :mosaic="result"
                :exploded="exploded"
                :label="t.view3d"
                @unsupported="on3dUnsupported"
                @restored="modelKey++"
                @away="away = $event"
                @close="onClose"
              />
              <img v-else :src="imageUrl" class="mosaic-img" :alt="t.preview" />
            </div>
            <div class="stage-tools" @touchend="onToolTouch">
              <div class="segmented" role="group" :aria-label="t.preview">
                <button :aria-pressed="view === '3d'" :title="t.recenter" @click="show3d">
                  3D
                  <svg v-if="view === '3d' && (away || exploded)" viewBox="0 0 24 24" role="img" :aria-label="t.recenter">
                    <path d="M4 5v5h5M4.6 10a8 8 0 1 1-.5 4" />
                  </svg>
                </button>
                <button :aria-pressed="view === '2d'" @click="view = '2d'">2D</button>
              </div>
              <button
                v-if="view === '3d' && result.connectors.length"
                class="pill"
                :aria-pressed="exploded"
                :title="t.explodedHint"
                @click="exploded = !exploded"
              >
                {{ t.exploded }}
              </button>
              <button class="pill icon" :aria-label="full ? t.leaveFull : t.enterFull" @click="full ? leaveFull() : enterFull()">
                <svg viewBox="0 0 24 24" aria-hidden="true">
                  <path :d="full ? 'M9 4v5H4M15 4v5h5M9 20v-5H4M15 20v-5h5' : 'M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5'" />
                </svg>
              </button>
            </div>
            <p v-if="view === '3d' && hint" class="stage-hint"><span>{{ t[hint] }}</span></p>
          </template>
        </section>
      </div>

      <input ref="fileInput" type="file" accept="image/*" hidden @change="onFileChange" />
      <input ref="cameraInput" type="file" accept="image/*" capture="environment" hidden @change="onFileChange" />
      <dialog ref="sourceDialog" class="source-dialog" :aria-label="t.replaceImage" @click.self="sourceDialog?.close()">
        <ImageSource :camera="t.takePhoto" :library="t.chooseImage" @pick="pickImage" />
        <button class="link" @click="sourceDialog?.close()">{{ t.cancel }}</button>
      </dialog>
      <dialog
        ref="pdfDialog"
        class="pdf-dialog"
        :aria-label="t.pdf"
        @click.self="pdfDialog?.close()"
        @close="pdfOpen = false"
      >
        <template v-if="pdfOpen">
          <header>
            <h2>{{ t.pdf }}</h2>
            <a v-if="pdfUrl" :href="pdfUrl" download="cover2bricks.pdf" class="btn primary">{{ t.downloadPdf }}</a>
            <button class="btn close" :aria-label="t.close" @click="pdfDialog?.close()">
              <svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12M18 6 6 18" /></svg>
            </button>
          </header>
          <embed v-if="pdfUrl" :src="pdfUrl" type="application/pdf" />
          <p v-else class="pdf-wait"><span class="spinner"></span>{{ t.generatingPdf }}</p>
        </template>
      </dialog>
      <div class="sheet">
        <aside class="panel">
          <div v-show="hasImage" class="field crop">
            <div class="field-head">
              <h2>{{ t.crop }}</h2>
              <button class="link" @click="replaceImage">{{ t.replaceImage }}</button>
            </div>
            <div class="crop-area"><img ref="imgEl" alt="" /></div>
          </div>

          <fieldset class="field setting">
            <legend>{{ t.size }}</legend>
            <div class="segmented wide">
              <label v-for="size in ['32', '64']" :key="size">
                <input v-model="bricks" type="radio" name="bricks" :value="size" />
                <span>{{ size }} × {{ size }}<small>{{ size === '32' ? 26 : 51 }} cm</small></span>
              </label>
            </div>
          </fieldset>

          <div class="field setting row">
            <label for="colors">{{ t.maxColors }}</label>
            <select id="colors" v-model="maxColors">
              <option value="">{{ t.allColors }}</option>
              <option v-for="n in [6, 10, 16, 24]" :key="n" :value="String(n)">{{ n }}</option>
            </select>
          </div>

          <label class="field setting row switch">
            <span>{{ t.dither }}<small>{{ t.ditherHint }}</small></span>
            <input v-model="dither" type="checkbox" />
          </label>

          <div v-if="result" class="exports">
            <p class="mosaic-info">{{ t.summary(pieces, result.info.colors, result.info.size_cm) }}</p>
            <button class="btn primary" :disabled="exporting" @click="openPlan">{{ t.pdf }}</button>
            <button class="btn" :disabled="exporting" @click="exportPlan(true)">{{ t.zip }}</button>
            <a class="btn" :href="imageUrl" download="cover2bricks.png">{{ t.png }}</a>
          </div>
        </aside>

        <section v-if="pdfUrl && phone" class="card pdf-section">
          <div class="field-head">
            <a :href="pdfUrl" download="cover2bricks.pdf" class="btn primary">{{ t.downloadPdf }}</a>
            <button v-if="canShare" class="btn" @click="sharePdf">{{ t.share }}</button>
          </div>
        </section>

        <section v-if="result" class="card parts">
          <h2>{{ t.parts }}</h2>
          <p class="hint">{{ t.partsHint }}</p>
          <div class="parts-scroll">
            <table>
              <thead>
                <tr>
                  <th>{{ t.color }}</th>
                  <th>{{ t.element }}</th>
                  <th class="num">{{ t.quantity }}</th>
                </tr>
              </thead>
              <tbody v-for="group in partGroups" :key="group.kind" :class="group.kind">
                <tr class="part-group">
                  <th colspan="2" scope="rowgroup">
                    {{ t.kinds[group.kind].title }}<small>{{ t.kinds[group.kind].detail }}</small>
                  </th>
                  <td class="num">{{ group.count.toLocaleString(lang) }}</td>
                </tr>
                <tr v-for="p in group.parts" :key="p.code">
                  <td><span class="swatch" :style="{ backgroundColor: `rgb(${p.rgb.join()})` }"></span>{{ p.name }}</td>
                  <td>{{ p.code }}</td>
                  <td class="num">{{ p.count.toLocaleString(lang) }}</td>
                </tr>
              </tbody>
            </table>
          </div>
        </section>

        <footer>
          <p>{{ t.privacy }}</p>
          <p>
            {{ t.legal }}
            <a href="https://github.com/VictorSdy/cover2bricks">{{ t.source }}</a>
          </p>
        </footer>
      </div>

      <nav v-if="hasImage" class="tabs">
        <button v-for="(icon, name) in TABS" :key="name" :aria-pressed="tab === name" @click="tab = name">
          <svg viewBox="0 0 24 24" aria-hidden="true"><path :d="icon" /></svg>
          {{ t.tabs[name] }}
        </button>
      </nav>
    </main>
  </div>
</template>
