# Cover2Bricks — Spécification des Exigences (SRS)
> Version 2.0 — Première version complète (décembre 2026)

---

## 1. Architecture

Backend Python (FastAPI, Pillow, numpy, ReportLab) + Frontend Vue 3 avec Cropper.js.
Déploiement Docker multi-stage (Node build → Python 3.12-slim-bookworm), un seul port.

Choix du langage : Python. Un aperçu ou un plan est calculé en moins d'une seconde ; un portage en Rust n'apporterait pas de gain perceptible et obligerait à réécrire le PDF.

---

## 2. Exigences Fonctionnelles

### 2.1 Upload & Crop

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-01 | Uploader une image (PNG, JPEG, WebP) via clic ou glisser-déposer | Haute | L'image s'affiche dans la zone de crop |
| F-02 | Crop carré (aspect ratio 1:1) sur l'image uploadée | Haute | Cropper.js actif avec cadre carré |
| F-03 | Redimensionner et déplacer librement le cadre de crop | Haute | Drag + resize fonctionnels |
| F-04 | L'image et le crop restent visibles après upload | Haute | Crop toujours affiché |

### 2.2 Résolution & Palette

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-05 | Résolution 32×32 ou 64×64 briques | Haute | Matrice de la taille choisie |
| F-06 | Palette LEGO officielle (couleurs les plus proches, voir F-09) | Haute | Correspondance aux couleurs du CSV |

### 2.3 Génération Mosaïque

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-08 | Mosaïque LEGO affichée automatiquement dès qu'une image est chargée | Haute | Aperçu visible sans clic |
| F-09 | Mapping couleur LEGO par distance CIEDE2000 (espace LAB) | Haute | Couleurs dominantes correctes |
| F-10 | Téléchargement de la mosaïque en PNG | Haute | Lien download fonctionnel |
| F-11 | Changer cadrage ou réglage → nouvel aperçu | Haute | Mise à jour automatique |
| F-12 | Indicateur pendant la génération | Haute | Spinner, puis aperçu précédent atténué |
| F-17 | Nombre maximum de couleurs (réduit la commande) | Haute | Nombre de couleurs ≤ limite |
| F-18 | Tramage optionnel | Basse | Moyenne des tons conservée |
| F-19 | En 64×64, plaques 1×2 à cheval sur les jonctions, une par tronçon de 4 tenons, de la couleur du motif | Haute | 32 connecteurs, aucune case couverte deux fois |

### 2.4 Génération PDF & CSV

| ID | Exigence | Priorité | Test |
|----|----------|----------|------|
| F-13 | "PDF Plan" → liste de pièces, grilles numérotées par couleur, page d'assemblage en 64×64 | Haute | PDF valide en EN et FR, 32 et 64 |
| F-14 | "PDF + CSV" → ZIP avec les deux fichiers | Haute | ZIP téléchargeable |
| F-15 | Embed PDF visible dans l'interface | Basse | Preview du PDF |
| F-16 | PDF/CSV utilisent le cadrage et les réglages actuels | Haute | Un PDF périmé disparaît |
| F-20 | CSV composé uniquement de numéros d'élément LEGO | Haute | Codes présents dans la palette |
| F-21 | Liste des pièces affichée dans l'interface | Moyenne | Tableau visible |
| F-24 | Vue 3D interactive, plaques séparables en 64×64 | Moyenne | Rotation, zoom, éclaté |
| F-22 | Interface et PDF en français et en anglais | Haute | Bascule de langue |
| F-23 | Fichier invalide ou trop gros → message clair | Haute | Erreur 400, 413 ou 422, jamais 500 |

---

## 3. Exigences Non-Fonctionnelles

| ID | Exigence | Priorité |
|----|----------|----------|
| NF-01 | Déploiement : `docker compose up` → app sur localhost | Haute |
| NF-02 | Image Docker multi-stage < 500 MB | Haute |
| NF-03 | Port configurable via `COVER2BRICKS_PORT` | Haute |
| NF-04 | UI responsive (1 colonne ≤ 720px) | Moyenne |
| NF-05 | Temps réponse < 5s (32×32), < 15s (64×64) | Haute |
| NF-06 | Application locale par défaut (bind 127.0.0.1), ouverture au réseau par `COVER2BRICKS_BIND` | Haute |
| NF-07 | Mise en ligne : HTTPS, limite de débit et de mémoire, en-têtes de sécurité | Haute |
| NF-08 | Aucune image conservée côté serveur | Haute |

---

## 4. Exigences UI

### 4.1 Principes

| ID | Élément | Spécification |
|----|---------|---------------|
| UI-01 | Thème | Clair ou sombre selon le réglage du système, couleurs en variables CSS |
| UI-02 | Couleur d'accent | Rouge `#d3121d`, réservé à l'action principale et aux états actifs |
| UI-03 | Typographie | Police du système |
| UI-04 | Disposition | Grande scène avec la mosaïque, panneau de réglages à droite ; la scène suit le défilement à côté des réglages, sans jamais recouvrir la liste des pièces |
| UI-05 | Mobile | Voir 4.5 |
| UI-06 | Accessibilité | Utilisable au clavier, focus visible, animations réduites si demandé |

### 4.2 Composants

| ID | Composant | Spécification |
|----|-----------|---------------|
| UI-07 | Dépôt d'image | Ordinateur : toute la scène, puis « Remplacer » dans le panneau. Tactile : deux boutons au centre, « Choisir une image » et « Prendre une photo » ; « Remplacer » les ouvre dans une fenêtre centrée |
| UI-34 | Liste des pièces | Trois groupes titrés avec sous-total : couleurs (1×1), joints (1×2), plaque de base ; pastilles dessinées avec un tenon, deux tenons, une grille de tenons |
| UI-08 | Cadrage | Carré, dans le panneau |
| UI-09 | Vue | 3D par défaut, bascule 2D ; l'aperçu précédent reste visible, atténué, pendant le calcul |
| UI-10 | Actions | Plan PDF (principale), PDF + CSV, image PNG |
| UI-11 | Langue | Bouton EN/FR dans la barre du haut |

### 4.3 Rendu 3D

| ID | Élément | Spécification |
|----|---------|---------------|
| UI-12 | Cotes | Celles des vraies pièces : pas 8 mm, plaque 3,2 mm, tenon Ø 4,8 × 1,7 mm, jeu 0,2 mm, arêtes arrondies |
| UI-13 | Matière | Plastique ABS brillant, reflets d'un studio photo (softboxes) |
| UI-14 | Lumière | Ombres portées, joints assombris, couleurs proches de la palette à l'écran |
| UI-15 | Naturel | Très légère inclinaison et variation de teinte propre à chaque pièce |
| UI-16 | Vue éclatée | 64×64 : plaques écartées, pièces 1×2 soulevées, tenons gris de la plaque de base visibles |
| UI-17 | Marque | Pas de logo LEGO sur les tenons |
| UI-18 | Énergie | Rien n'est redessiné quand la vue est immobile |

### 4.4 Navigation 3D

| ID | Élément | Spécification |
|----|---------|---------------|
| UI-26 | Gestes | Un doigt : tourner, ou déplacer en vue rapprochée. Deux doigts : zoomer à l'endroit visé, déplacer et pivoter |
| UI-33 | Boutons en plein écran | En bas de l'écran sur téléphone |
| UI-27 | Garde-fous | Jamais à l'envers ni de dos ; en dézoomant, la mosaïque revient au centre |
| UI-28 | Recentrage | Appuyer sur « 3D » mène toujours à la même vue initiale : mosaïque entière et assemblée, sous le même angle partout, plein écran compris ; même juste après un geste ou si l'on touche l'écran pendant le retour |
| UI-35 | Logo | Brique 2×2 rouge en volume, sans inscription ; la même pour l'onglet et l'écran d'accueil |
| UI-36 | Lecture du plan | Ordinateur : fenêtre par-dessus la page, avec téléchargement ; fermeture par la croix, Échap ou un clic à côté |
| UI-29 | Plein écran | Bouton dédié, ou toucher la mosaïque sur téléphone ; sortie par le bouton, Échap ou le geste Retour du téléphone |

### 4.5 Mobile (largeur ≤ 900px ou hauteur ≤ 500px)

| ID | Élément | Spécification |
|----|---------|---------------|
| UI-19 | Écran fixe | La page ne défile pas ; mosaïque en haut, volet défilant en dessous |
| UI-20 | Onglets | Cadrage, Réglages, Pièces, Plan, en bas de l'écran |
| UI-21 | Paysage | Mosaïque à gauche, volet et onglets à droite |
| UI-22 | Tactile | Cibles ≥ 40px, champs ≥ 16px (pas de zoom iOS), marges des encoches respectées |
| UI-23 | PDF | Téléchargement ou partage natif à la place de l'aperçu intégré |
| UI-24 | Installation | Manifeste et icônes pour l'écran d'accueil |
| UI-30 | Zoom de page | Désactivé, au pincement comme au double appui : seul le contenu de la vue 3D se zoome |
| UI-31 | Mise à jour du site | La page est toujours revalidée et charge la 3D dès l'ouverture ; une page restée ancienne se recharge seule ; si la 3D ne se charge pas, message et vue 2D |
| UI-25 | Rotation | Cadrage et mosaïque conservés, sans nouveau calcul |

---

## 5. REST API

| Méthode | Endpoint | Réponse |
|---------|----------|---------|
| POST | `/convert` | JSON : aperçu, matrice, pièces, infos |
| POST | `/convert/png` | `image/png` |
| POST | `/convert/pdf` | `application/pdf` ou `application/zip` |
| POST | `/convert/bricks.csv` | `text/csv` |
| GET | `/health` | JSON, utilisé par Docker |
| GET | `/` | `text/html` (SPA) |

---

## 6. Tests

`make test` lance les tests de `backend/tests/test_backend.py` : couleurs (valeurs de
référence CIEDE2000), palette, image, connecteurs, liste de pièces, PDF et API.
