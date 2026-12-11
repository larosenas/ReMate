// Elegir proveedores con filtro por etiquetas (mecanizado,
// soldadura…) y buscador por nombre o correo. Con varias etiquetas, salen los que llevan alguna.
// Los elegidos siguen elegidos aunque el filtro los oculte, y se listan debajo.
import { useId, useState } from 'react'
import { claseColorSinAro } from '../etiquetas.js'
import { claveEtiqueta } from '../formatos.js'
import { ChipEtiqueta } from './EditorEtiquetas.jsx'
import { claseEntrada } from './Campo.jsx'

export default function ElegirProveedores({ proveedores, elegidos, onAlternar, deshabilitado = false }) {
  const id = useId()
  const [texto, setTexto] = useState('')
  const [filtro, setFiltro] = useState([])

  // Las etiquetas de los proveedores que se pueden elegir ({nombre, color}), de la A a la Z.
  const porNombre = new Map(proveedores.flatMap((p) => p.etiquetas ?? []).map((e) => [e.nombre, e]))
  const etiquetas = [...porNombre.values()].sort((a, b) => a.nombre.localeCompare(b.nombre, 'es'))
  const buscado = claveEtiqueta(texto)
  // Con el borrador preparado (`deshabilitado`) no se filtra: el filtro ya no se ve.
  const visibles = proveedores.filter(
    (p) =>
      deshabilitado ||
      ((!buscado || claveEtiqueta(`${p.nombre} ${p.email}`).includes(buscado)) &&
        (!filtro.length || (p.etiquetas ?? []).some((e) => filtro.includes(e.nombre)))),
  )
  const filtrando = !deshabilitado && Boolean(buscado || filtro.length)
  const nombresElegidos = proveedores.filter((p) => elegidos.includes(p.id)).map((p) => p.nombre)

  return (
    <div className="grid gap-3">
      {!deshabilitado && proveedores.length > 0 && (
        <div className="grid gap-2">
          <div className="max-w-sm text-sm">
            <label htmlFor={`${id}-buscar`} className="mb-1 block font-medium">
              Buscar proveedor
            </label>
            <input id={`${id}-buscar`} type="search" className={claseEntrada} value={texto} onChange={(e) => setTexto(e.target.value)} />
          </div>
          {etiquetas.length > 0 && (
            <div role="group" aria-labelledby={`${id}-etiquetas`} className="flex flex-wrap items-center gap-1.5 text-sm">
              <span id={`${id}-etiquetas`} className="mr-1 font-medium">
                Etiquetas:
              </span>
              {etiquetas.map((e) => {
                const activa = filtro.includes(e.nombre)
                // Marcada: con su color y un aro oscuro; sin marcar, en blanco con borde.
                return (
                  <button
                    key={e.nombre}
                    type="button"
                    aria-pressed={activa}
                    className={`rounded-full px-3 py-0.5 text-xs font-medium ${
                      activa ? `${claseColorSinAro(e.color)} ring-2 ring-marca-oscuro` : 'bg-white text-slate-700 ring-1 ring-slate-300 hover:ring-slate-500'
                    }`}
                    onClick={() => setFiltro(activa ? filtro.filter((x) => x !== e.nombre) : [...filtro, e.nombre])}
                  >
                    {e.nombre}
                  </button>
                )
              })}
            </div>
          )}
          {filtrando && (
            <p className="text-sm text-slate-600" aria-live="polite">
              {visibles.length} de {proveedores.length} proveedores.{' '}
              <button
                type="button"
                className="text-marca-acento hover:underline"
                onClick={() => {
                  setTexto('')
                  setFiltro([])
                }}
              >
                Quitar filtros
              </button>
            </p>
          )}
        </div>
      )}
      <div className="grid gap-1 sm:grid-cols-2">
        {visibles.map((p) => (
          <label key={p.id} className="flex items-start gap-2 text-sm">
            <input type="checkbox" className="mt-1" checked={elegidos.includes(p.id)} disabled={deshabilitado} onChange={() => onAlternar(p.id)} />
            <span>
              {p.nombre} <span className="text-slate-600">({p.email})</span>
              {p.etiquetas?.length > 0 && (
                <span className="mt-0.5 flex flex-wrap gap-1">
                  {p.etiquetas.map((e) => (
                    <ChipEtiqueta key={e.nombre} etiqueta={e} />
                  ))}
                </span>
              )}
            </span>
          </label>
        ))}
        {filtrando && visibles.length === 0 && <p className="text-sm text-slate-600">Ningún proveedor con este filtro.</p>}
      </div>
      {nombresElegidos.length > 0 && (
        <p className="text-sm">
          <span className="font-medium">Elegidos ({nombresElegidos.length}):</span> {nombresElegidos.join(', ')}
        </p>
      )}
    </div>
  )
}
