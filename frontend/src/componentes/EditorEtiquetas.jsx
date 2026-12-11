// Etiquetas de un proveedor (mecanizado, utillajes, soldadura…).
// Se escribe una y se añade con Intro, coma o «Añadir» (pegar «A, B» añade las dos); se sugieren
// las que ya existen. Como en el backend, no se repiten por mayúsculas ni tildes: si ya existe, se
// usa con su nombre y su color. Una nueva sale en gris con borde de puntos hasta guardar.
import { useId, useState } from 'react'
import { anadirEtiquetas, claseColor } from '../etiquetas.js'
import { claveEtiqueta } from '../formatos.js'

const PISTA = 'Mecanizado, soldadura…'

// Una etiqueta con su color: {nombre, color}. Con `onQuitar`, lleva su botón para quitarla.
export function ChipEtiqueta({ etiqueta, onQuitar, deshabilitado = false, nueva = false }) {
  return (
    <span
      className={`inline-flex items-center gap-1 rounded-full py-0.5 text-xs font-medium ring-1 ring-inset ${onQuitar ? 'pr-1 pl-2.5' : 'px-2.5'} ${claseColor(etiqueta.color)} ${nueva ? 'border border-dashed border-slate-400' : ''}`}
    >
      {etiqueta.nombre}
      {onQuitar && (
        <button
          type="button"
          className="inline-flex size-4 items-center justify-center rounded-full leading-none hover:bg-black/10 disabled:opacity-50"
          aria-label={`Quitar la etiqueta ${etiqueta.nombre}`}
          disabled={deshabilitado}
          onClick={onQuitar}
        >
          ×
        </button>
      )}
    </span>
  )
}

// Las etiquetas de un proveedor en la lista: [{id, nombre, color}].
export function Chips({ etiquetas }) {
  if (!etiquetas?.length) return null
  return (
    <ul className="mt-1 flex flex-wrap gap-1 not-italic" aria-label="Etiquetas">
      {etiquetas.map((e) => (
        <li key={e.nombre}>
          <ChipEtiqueta etiqueta={e} />
        </li>
      ))}
    </ul>
  )
}

// `etiquetas`: [{id, nombre}]; `sugerencias`: las que ya existen, [{id, nombre, color}]. El texto
// que se está escribiendo lo puede llevar quien lo usa (`texto`, `onTexto`), para no perderlo al
// guardar sin haber pulsado Intro.
export default function EditorEtiquetas({ etiquetas, onCambio, sugerencias = [], deshabilitado = false, texto: textoFuera, onTexto }) {
  const id = useId()
  const [textoPropio, setTextoPropio] = useState('')
  const texto = textoFuera ?? textoPropio
  const setTexto = onTexto ?? setTextoPropio
  const [error, setError] = useState(null)
  // La guardada: por su id (aunque la hayan renombrado) o, si es nueva, por su nombre.
  const guardada = (e) => sugerencias.find((s) => (e.id ? s.id === e.id : claveEtiqueta(s.nombre) === claveEtiqueta(e.nombre)))

  function anadir(nombres) {
    const [nuevas, problema] = anadirEtiquetas(etiquetas, nombres, sugerencias)
    setError(problema)
    if (nuevas.length !== etiquetas.length) onCambio(nuevas)
  }

  function teclas(evento) {
    if ((evento.key === 'Enter' || evento.key === ',') && texto.trim()) {
      evento.preventDefault()
      // Para que Intro no guarde la fila entera mientras se escribe una etiqueta.
      evento.stopPropagation()
      anadir([texto])
      setTexto('')
    }
  }

  // Al pegar o escribir una coma, lo de antes de la última coma se añade como etiquetas.
  function cambiar(valor) {
    const partes = valor.split(',')
    if (partes.length > 1) anadir(partes.slice(0, -1))
    setTexto(partes.at(-1))
  }

  const libres = sugerencias.filter((s) => !etiquetas.some((e) => claveEtiqueta(e.nombre) === claveEtiqueta(s.nombre)))
  return (
    <div className="mt-2 grid gap-1.5 text-sm">
      <label htmlFor={id} className="font-medium">
        Etiquetas
      </label>
      {etiquetas.length > 0 && (
        <ul className="flex flex-wrap gap-1.5">
          {etiquetas.map((e) => {
            const actual = guardada(e)
            return (
              <li key={e.id ?? `nueva-${e.nombre}`}>
                <ChipEtiqueta
                  etiqueta={{ nombre: actual?.nombre ?? e.nombre, color: actual?.color }}
                  nueva={!actual}
                  deshabilitado={deshabilitado}
                  onQuitar={() => onCambio(etiquetas.filter((x) => x !== e))}
                />
              </li>
            )
          })}
        </ul>
      )}
      {/* El campo ocupa el ancho que haya (sin forzar el de la tabla); si no cabe, el botón baja. */}
      <div className="flex flex-wrap items-center gap-2">
        <input
          id={id}
          className="min-w-48 flex-1 rounded-full border border-slate-300 px-3.5 py-1.5 text-sm focus:border-marca-acento focus:outline-none aria-[invalid=true]:border-red-700"
          list={`${id}-sugerencias`}
          placeholder={PISTA}
          aria-invalid={Boolean(error)}
          aria-describedby={error ? `${id}-error` : undefined}
          disabled={deshabilitado}
          value={texto}
          onKeyDown={teclas}
          onChange={(e) => cambiar(e.target.value)}
        />
        <button
          type="button"
          className="shrink-0 rounded-full bg-marca-acento px-4 py-1.5 text-sm font-medium text-white shadow-sm hover:bg-marca-acento-oscuro disabled:opacity-40"
          disabled={deshabilitado || !texto.trim()}
          onClick={() => {
            anadir([texto])
            setTexto('')
          }}
        >
          Añadir
        </button>
      </div>
      <datalist id={`${id}-sugerencias`}>
        {libres.map((s) => (
          <option key={s.id} value={s.nombre} />
        ))}
      </datalist>
      {error && (
        <p id={`${id}-error`} role="alert" className="text-red-700">
          {error}
        </p>
      )}
    </div>
  )
}
