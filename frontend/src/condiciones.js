// CU-004 — Condiciones de la oferta: estados y cómo se leen. La lista de condiciones y
// sus nombres vienen de la API (`oferta.condiciones`, en orden); los estados son los mismos que
// en `backend/app/servicios/condiciones.py`.
export const ESTADOS_CONDICION = [
  ['no_especificado', 'No especificado'],
  ['especificado', 'Especificado'],
  ['incluido', 'Incluido'],
  ['no_incluido', 'No incluido'],
  ['no_aplica', 'No aplica'],
]
const NOMBRE_ESTADO = Object.fromEntries(ESTADOS_CONDICION)

// El texto si está especificada; si no, su estado y, si lo hay, el texto.
export function textoCondicion(condicion) {
  if (!condicion) return NOMBRE_ESTADO.no_especificado
  if (condicion.estado === 'especificado') return condicion.texto
  const estado = NOMBRE_ESTADO[condicion.estado] ?? NOMBRE_ESTADO.no_especificado
  return condicion.texto ? `${estado}: ${condicion.texto}` : estado
}

// ADR 0020: las filas de la comparativa son las condiciones que alguna oferta menciona (sin filas
// vacías), como `mencionadas` del backend: las fijas en el orden de la API y detrás las nuevas
// (garantía, certificados…) por nombre.
export function condicionesMencionadas(ofertas) {
  const filas = new Map()
  const orden = new Map()
  for (const oferta of ofertas)
    for (const [i, c] of (oferta.condiciones ?? []).entries()) {
      const fija = c.fija !== false
      if (fija && !orden.has(c.clave)) orden.set(c.clave, i)
      if (c.estado !== 'no_especificado' && !filas.has(c.clave)) filas.set(c.clave, { clave: c.clave, nombre: c.nombre, fija })
    }
  return [...filas.values()].sort((a, b) => {
    if (a.fija !== b.fija) return a.fija ? -1 : 1
    if (a.fija) return orden.get(a.clave) - orden.get(b.clave)
    // Como el backend (`_sin_tildes`): sin tildes ni «ñ» aparte, para que el editor y la
    // comparativa las pongan en el mismo orden.
    const [x, y] = [sinTildes(a.nombre), sinTildes(b.nombre)]
    return x < y ? -1 : x > y ? 1 : 0
  })
}

// En minúsculas y sin tildes; «ß» como «ss» y la sigma final como la otra, como `casefold` de
// Python («Maße» y «Masse» son la misma aquí y en el backend).
function sinTildes(texto) {
  return texto.normalize('NFKD').replace(/\p{M}/gu, '').toLowerCase().replace(/ß/g, 'ss').replace(/ς/g, 'σ')
}

// ADR 0020: la clave de una condición nueva sale de su nombre, como `clave_de` del backend (sin
// tildes, en minúsculas y con «_» entre palabras; las letras de otros alfabetos se quedan). Sin
// letras ni números, vacía. El backend es quien decide; aquí sirve para avisar antes de guardar.
export function claveCondicion(nombre) {
  return sinTildes(nombre)
    .replace(/[^\p{L}\p{N}]+/gu, '_')
    .replace(/^_+|_+$/g, '')
}

export const MAXIMO_OTRAS = 20

// El primer problema de las condiciones nuevas que el backend no guardaría:
// { mensaje, fila, campos } o null. `fijas`: las nueve de la oferta.
export function problemaCondicionesNuevas(otras, fijas) {
  const deFijas = new Set(fijas.flatMap((c) => [c.clave, claveCondicion(c.nombre)]))
  const vistas = new Set()
  for (const [fila, c] of otras.entries()) {
    const nombre = c.nombre.trim()
    const clave = claveCondicion(nombre)
    if (!clave) return { mensaje: 'Cada condición nueva necesita un nombre con letras o números.', fila, campos: ['nombre'] }
    if (deFijas.has(clave)) return { mensaje: `«${nombre}» ya es una de las condiciones de la tabla: rellénala en su fila.`, fila, campos: ['nombre'] }
    if (vistas.has(clave)) return { mensaje: `La condición «${nombre}» está repetida: déjala una sola vez.`, fila, campos: ['nombre'] }
    vistas.add(clave)
    if (c.estado === 'no_especificado' || (c.estado === 'especificado' && !c.texto.trim()))
      return {
        mensaje: 'Cada condición nueva tiene que decir algo: elige su estado o escribe qué dice la oferta, o quítala.',
        fila,
        campos: ['estado', 'texto'],
      }
  }
  return null
}
