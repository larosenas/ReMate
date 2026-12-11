// ADR 0019 — Comparar por pieza las líneas de las ofertas al repartir.
// La pieza de cada línea la propone la IA y se puede corregir a mano; aquí se arman las filas de
// la tabla (una por pieza, con las líneas de cada oferta) y su mejor y peor valor. Se calcula en
// la pantalla, no en el backend, para que cada corrección se vea al momento sin pedir nada más.

// Fecha con la que se compara una línea: la suya o, si no la trae, la de su oferta (ADR 0017).
export const entregaParaComparar = (linea, oferta) => linea.fecha_entrega ?? oferta.fecha_entrega_estimada ?? null

// Las mismas reglas que `_mejor_y_peor` de backend/app/servicios/comparativa.py: el menor valor es
// el mejor; solo con al menos dos valores distintos; en un empate se marcan todos; sin dato, sin
// marca. `valores`: [[clave, valor]]. Devuelve Map(clave → 'mejor' | 'peor').
export function mejorYPeor(valores) {
  const conDato = valores.filter(([, v]) => v !== null && v !== undefined && !Number.isNaN(v))
  const distintos = [...new Set(conDato.map(([, v]) => v))]
  if (distintos.length < 2) return new Map()
  const menor = distintos.reduce((a, b) => (b < a ? b : a))
  const mayor = distintos.reduce((a, b) => (b > a ? b : a))
  return new Map(conDato.filter(([, v]) => v === menor || v === mayor).map(([k, v]) => [k, v === menor ? 'mejor' : 'peor']))
}

// Mejor y peor precio unitario y entrega de las líneas de una fila. Solo si la pieza la ofrecen
// al menos dos ofertas; el precio, solo si todas están en la misma moneda (ADR 0010).
function marcasDeFila(fila, porId) {
  if (fila.lineas.size < 2) return { precio: new Map(), entrega: new Map() }
  const entradas = [...fila.lineas].flatMap(([ofertaId, lineas]) => lineas.map((li) => [li, porId.get(ofertaId)]))
  const unaMoneda = new Set(entradas.map(([, o]) => o.moneda ?? null)).size === 1
  return {
    precio: unaMoneda ? mejorYPeor(entradas.map(([li]) => [li.id, Number(li.precio_unitario)])) : new Map(),
    entrega: mejorYPeor(entradas.map(([li, o]) => [li.id, entregaParaComparar(li, o)])),
  }
}

// Una pieza con otro uso de mayúsculas es la misma (como en el backend).
const clavePieza = (pieza) => pieza.toLocaleLowerCase('es')

// Filas de la tabla, en el orden en que aparecen las piezas en las ofertas: { clave, nombre,
// sinAgrupar, lineas: Map(oferta_id → [línea]), marcas: { precio, entrega } }. Las líneas sin
// pieza van al final, cada una en su fila («Sin agrupar»).
export function filasPorPieza(ofertas) {
  const agrupadas = new Map()
  const sueltas = []
  for (const o of ofertas) {
    for (const li of o.lineas) {
      if (!li.pieza) {
        sueltas.push({ clave: `linea-${li.id}`, nombre: li.descripcion, sinAgrupar: true, lineas: new Map([[o.id, [li]]]) })
        continue
      }
      const clave = clavePieza(li.pieza)
      if (!agrupadas.has(clave)) agrupadas.set(clave, { clave, nombre: li.pieza, sinAgrupar: false, lineas: new Map() })
      const fila = agrupadas.get(clave)
      fila.lineas.set(o.id, [...(fila.lineas.get(o.id) ?? []), li])
    }
  }
  const porId = new Map(ofertas.map((o) => [o.id, o]))
  return [...agrupadas.values(), ...sueltas].map((fila) => ({ ...fila, marcas: marcasDeFila(fila, porId) }))
}

// Nombres de las piezas, para corregir la agrupación.
export const nombresDePiezas = (filas) => filas.filter((f) => !f.sinAgrupar).map((f) => f.nombre)

// Piezas con líneas marcadas en más de un proveedor: se avisa, por si se adjudica dos veces lo
// mismo. `marcadas`: { oferta_id: [linea_id] }.
export function marcadasEnVarios(filas, marcadas) {
  return filas.filter((f) => [...f.lineas].filter(([ofertaId, lineas]) => lineas.some((li) => marcadas[ofertaId]?.includes(li.id))).length > 1)
}
