export type RGB = [number, number, number]
export type Cell = [row: number, column: number]

export interface Part {
  kind: 'plate_1x1' | 'plate_1x2' | 'baseplate'
  code: number
  name: string
  rgb: RGB
  count: number
}

/** Response of POST /convert */
export interface Mosaic {
  image_png_base64: string
  matrix: number[][]
  palette: RGB[]
  connectors: [Cell, Cell][]
  parts: Part[]
  info: { bricks: number; size_cm: number; colors: number }
}
