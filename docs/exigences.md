# Cover2Bricks — Spécification des Exigences (SRS)
> Version 1.0

---

## 1. Architecture

Backend Python (FastAPI, Pillow, numpy, scikit-image, ReportLab) + Frontend Vue 3 avec Cropper.js.
Déploiement Docker multi-stage (Node build → Python 3.12-slim-bookworm), un seul port.

---

## 2. Exigences Fonctionnelles

### 2.1 Upload & Crop

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-01 | Uploader une image (PNG, JPEG, WebP) via clic | Haute | L'image s'affiche dans la zone de crop |
| F-02 | Crop carré (aspect ratio 1:1) sur l'image uploadée | Haute | Cropper.js actif avec cadre carré |
| F-03 | Redimensionner et déplacer librement le cadre de crop | Haute | Drag + resize fonctionnels |
| F-04 | L'image et le crop restent visibles après upload | Haute | Crop toujours affiché |

### 2.2 Résolution & Palette

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-05 | Résolution 32×32 ou 64×64 briques | Haute | Matrice de la taille choisie |
| F-06 | Palette LEGO officielle (couleurs les plus proches via distance LAB) | Haute | Correspondance aux couleurs du CSV |

### 2.3 Génération Mosaïque

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-08 | "Generate Preview" → mosaïque LEGO affichée | Haute | Image PNG retournée |
| F-09 | Mapping couleur LEGO par distance LAB | Haute | Couleurs dominantes correctes |
| F-10 | Téléchargement de la mosaïque en PNG | Haute | Lien download fonctionnel |
| F-11 | Changer crop/résolution → nouvelle preview | Haute | Mise à jour après clic |
| F-12 | Spinner de chargement pendant génération | Haute | Indicateur visible |

### 2.4 Génération PDF & CSV

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-13 | "PDF Plan" → grille couleur + liste de pièces | Haute | PDF non vide, valide |
| F-14 | "PDF + CSV" → ZIP avec les deux fichiers | Haute | ZIP téléchargeable |
| F-15 | Embed PDF visible dans l'interface | Basse | Preview du PDF |
| F-16 | PDF/CSV utilisent le crop et la résolution actuels | Haute | Données cohérentes |

---

## 3. Exigences Non-Fonctionnelles

| ID | Exigence | Priorité |
|----|----------|----------|
| NF-01 | Déploiement : `docker compose up` → app sur localhost | Haute |
| NF-02 | Image Docker multi-stage < 500 MB | Haute |
| NF-03 | Port configurable via `COVER2BRICKS_PORT` | Haute |
| NF-04 | UI responsive (1 colonne ≤ 720px) | Moyenne |
| NF-05 | Temps réponse < 5s (32×32), < 15s (64×64) | Haute |
| NF-06 | Application locale uniquement (bind 127.0.0.1) | Haute |

---

## 4. REST API

| Méthode | Endpoint | Réponse |
|---------|----------|---------|
| POST | `/convert/png` | `image/png` |
| POST | `/convert/pdf` | `application/pdf` ou `application/zip` |
| POST | `/convert/bricks.csv` | `text/csv` |
| GET | `/` | `text/html` (SPA) |

---

## 5. Tests Unitaires

### Backend (pytest)

| ID | Test | Description |
|----|------|-------------|
| T-01 | `test_32_bricks` | Image 256×256 → matrice 32×32 |
| T-02 | `test_64_bricks` | Image 512×512 → matrice 64×64 |
| T-03 | `test_with_crop` | Crop_box → matrice recadrée |
| T-04 | `test_red_uniform_color` | Couleur unie → mapping palette correct |
| T-05 | `test_uniform_image_counts` | Matrice unie → count = bricks² |
| T-06 | `test_expand_dimensions` | Matrice × cell_size → bonnes dimensions |
| T-07 | `test_palette_non_empty` | Palette CSV chargée non vide |
| T-08 | `test_palette_metadata_fields` | Metadonnées (code, name, rgb) présentes |
| T-09 | `test_pdf_non_empty` | PDF généré avec header %PDF- |
| T-10 | `test_csv_format` | CSV avec elementId, quantity |
| T-11 | `test_convert_png_endpoint` | POST /convert/png → 200 image/png |
| T-12 | `test_convert_pdf_endpoint` | POST /convert/pdf → 200 application/pdf |
| T-13 | `test_convert_pdf_zip_endpoint` | POST /convert/pdf (include_csv) → ZIP |
| T-14 | `test_static_files_served` | GET / → 200 ou 404 sans crash |
| T-15 | `test_crop_region_accuracy` | Crop région → couleurs dominantes correctes |