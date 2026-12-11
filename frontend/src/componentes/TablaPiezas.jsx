// ADR 0019 — Tabla de «Repartir»: las piezas en filas y los proveedores en columnas, como la
// comparativa de las ofertas, para elegir la mejor oferta de cada pieza. En cada celda, las líneas
// de esa oferta para esa pieza, con su casilla para adjudicarla, y el mejor (verde) y el peor
// (rojo) precio unitario y entrega de la pieza. Con «Corregir la agrupación», cada línea lleva una
// lista para elegir su pieza y un botón «Mover»: la lista sola no guarda, porque una flecha sobre
// ella ya la cambiaría (WCAG 3.2.2). Una línea no se deja «Sin agrupar»: la
// IA la volvería a agrupar.
import { useEffect, useRef, useState } from 'react'
import { cantidad, fechaCorta, importeEn } from '../formatos.js'
import { marcadasEnVarios, nombresDePiezas } from '../piezas.js'
import { claseBotonSecundario, claseEntrada } from './Campo.jsx'

// El color va siempre con su texto: no basta con el color (WCAG 1.4.1), como en la comparativa.
const DESTACADO = {
  mejor: { clase: 'bg-green-50 text-green-900', texto: 'Mejor' },
  peor: { clase: 'bg-red-50 text-red-900', texto: 'Peor' },
}

// Valor de «Pieza aparte» en la lista: una pieza nueva solo para la línea (el nombre lo pone el
// backend, sin chocar con otra).
const APARTE = '\u0001aparte'

// Fecha de una línea: la suya o, si no la trae, la de su oferta (ADR 0017).
function entregaDeLinea(linea, oferta) {
  if (linea.fecha_entrega) return fechaCorta(linea.fecha_entrega)
  return oferta.fecha_entrega_estimada ? `${fechaCorta(oferta.fecha_entrega_estimada)} (la de la oferta)` : '—'
}

function Dato({ marca, children }) {
  const destacado = DESTACADO[marca]
  return (
    <span className={`block w-fit rounded px-1 tabular-nums ${destacado?.clase ?? 'text-slate-700'}`}>
      {children}
      {destacado && <span className="ml-1 text-xs font-medium">· {destacado.texto}</span>}
    </span>
  )
}

function Corregir({ linea, oferta, fila, piezas, bloqueado, enfocar, onMover }) {
  // La pieza de la fila (la de la línea puede diferir solo en mayúsculas); vacía, sin agrupar.
  const actual = fila.sinAgrupar ? '' : fila.nombre
  const [eleccion, setEleccion] = useState(actual)
  const lista = useRef(null)
  // Tras moverla, la línea sale en otra fila: el foco vuelve a su lista.
  useEffect(() => {
    if (enfocar) lista.current?.focus()
  }, [enfocar])
  const nombre = `«${linea.descripcion}» (${oferta.proveedor.nombre})`
  return (
    <div className="ml-5 flex flex-wrap items-center gap-2">
      <select
        ref={lista}
        aria-label={`Pieza de ${nombre}`}
        className={`${claseEntrada} w-auto max-w-full py-1 text-xs`}
        value={eleccion}
        disabled={bloqueado}
        onChange={(e) => setEleccion(e.target.value)}
      >
        {actual === '' && (
          <option value="" disabled>
            Sin agrupar
          </option>
        )}
        {piezas.map((p) => (
          <option key={p} value={p}>
            {p}
          </option>
        ))}
        <option value={APARTE}>Pieza aparte</option>
      </select>
      <button
        type="button"
        className={`${claseBotonSecundario} py-1 text-xs`}
        aria-label={`Mover ${nombre}`}
        disabled={bloqueado || eleccion === actual}
        onClick={() => onMover(eleccion === APARTE ? { aparte: true } : { pieza: eleccion })}
      >
        Mover
      </button>
    </div>
  )
}

function Linea({ linea, oferta, fila, marcada, onAlternar, corrigiendo, ...correccion }) {
  return (
    <div className="grid gap-0.5">
      <label className="flex items-baseline gap-2">
        {/* Con el proveedor: la misma descripción puede salir en varias columnas. */}
        <input type="checkbox" aria-label={`${linea.descripcion} (${oferta.proveedor.nombre})`} checked={marcada} onChange={onAlternar} />
        <span>{linea.descripcion}</span>
      </label>
      <div className="pl-5 text-xs">
        <Dato marca={fila.marcas.precio.get(linea.id)}>
          {cantidad(linea.cantidad)} × {importeEn(linea.precio_unitario, oferta.moneda)}
        </Dato>
        <Dato marca={fila.marcas.entrega.get(linea.id)}>entrega {entregaDeLinea(linea, oferta)}</Dato>
      </div>
      {corrigiendo && <Corregir linea={linea} oferta={oferta} fila={fila} {...correccion} />}
    </div>
  )
}

export default function TablaPiezas({ ofertas, filas, marcadas, onAlternar, corrigiendo, bloqueado, enfocar, onMover }) {
  const piezas = nombresDePiezas(filas)
  const repetidas = new Set(marcadasEnVarios(filas, marcadas).map((f) => f.clave))
  return (
    // Una zona que se desplaza tiene que poder recibir el foco (axe-core
    // «scrollable-region-focusable»), aunque no sea un control.
    // eslint-disable-next-line jsx-a11y-x/no-noninteractive-tabindex
    <div role="region" aria-label="Comparación por pieza" tabIndex={0} className="-mx-1 overflow-x-auto px-1 print:overflow-visible">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b border-slate-200 text-left align-bottom">
            <th scope="col" className="sticky left-0 z-10 bg-white py-2 pr-4 font-medium">
              Pieza
            </th>
            {ofertas.map((o) => (
              <th key={o.id} scope="col" className="min-w-48 py-2 pr-4 pl-2 font-medium">
                {o.proveedor.nombre}
                {o.numero_oferta && <span className="block font-normal text-slate-600">Oferta {o.numero_oferta}</span>}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {filas.map((fila) => (
            <tr key={fila.clave} className={`border-b border-slate-100 align-top ${repetidas.has(fila.clave) ? 'bg-amber-50' : ''}`}>
              <th scope="row" className={`sticky left-0 z-10 max-w-56 py-2 pr-4 text-left font-medium break-words ${repetidas.has(fila.clave) ? 'bg-amber-50' : 'bg-white'}`}>
                {fila.nombre}
                {fila.sinAgrupar && <span className="mt-1 block w-fit rounded bg-slate-100 px-2 py-0.5 text-xs font-normal text-slate-700">Sin agrupar</span>}
                {repetidas.has(fila.clave) && (
                  <span className="mt-1 block w-fit rounded bg-amber-100 px-2 py-0.5 text-xs font-normal text-amber-900">Marcada en más de un proveedor</span>
                )}
              </th>
              {ofertas.map((o) => {
                const lineas = fila.lineas.get(o.id) ?? []
                return (
                  <td key={o.id} className="py-2 pr-4 pl-2">
                    {lineas.length === 0 ? (
                      <span className="text-slate-500">
                        —<span className="sr-only">No la ofrece</span>
                      </span>
                    ) : (
                      <div className="grid gap-2">
                        {lineas.map((li) => (
                          <Linea
                            key={li.id}
                            linea={li}
                            oferta={o}
                            fila={fila}
                            marcada={marcadas[o.id]?.includes(li.id) ?? false}
                            onAlternar={() => onAlternar(o, li)}
                            corrigiendo={corrigiendo}
                            piezas={piezas}
                            bloqueado={bloqueado}
                            enfocar={enfocar === li.id}
                            onMover={(cambio) => onMover(o, li, cambio)}
                          />
                        ))}
                      </div>
                    )}
                  </td>
                )
              })}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}
