// Etiquetas de los proveedores, con cuántos proveedores las llevan.
// Se renombran, se cambian de color o se borran para todos; se ponen al editar cada proveedor.
// `version` cambia cuando cambian las de un proveedor, y `alCambiar` avisa de un cambio hecho aquí.
import { useEffect, useId, useRef, useState } from 'react'
import { borrarEtiqueta, cambiarEtiqueta, listarEtiquetas } from '../api/listas.js'
import { COLORES_ETIQUETA } from '../etiquetas.js'
import { ChipEtiqueta } from './EditorEtiquetas.jsx'

const proveedores = (n) => (n === 1 ? '1 proveedor' : `${n} proveedores`)
const claseAccion = 'text-marca-acento hover:underline disabled:opacity-50'

function ElegirColor({ etiqueta, deshabilitado, onElegir }) {
  return (
    <div role="group" aria-label={`Color de ${etiqueta.nombre}`} className="flex flex-wrap gap-1.5">
      {Object.entries(COLORES_ETIQUETA).map(([clave, color]) => (
        <button
          key={clave}
          type="button"
          aria-pressed={etiqueta.color === clave}
          aria-label={color.nombre}
          title={color.nombre}
          disabled={deshabilitado}
          className={`size-6 rounded-full ${color.muestra} ring-offset-2 hover:ring-2 hover:ring-slate-400 disabled:opacity-50 ${
            etiqueta.color === clave ? 'ring-2 ring-marca-oscuro' : ''
          }`}
          onClick={() => onElegir(clave)}
        />
      ))}
    </div>
  )
}

export default function GestionEtiquetas({ version = 0, alCambiar }) {
  const idTitulo = useId()
  const [etiquetas, setEtiquetas] = useState(null)
  const [error, setError] = useState(null)
  const [mensaje, setMensaje] = useState(null)
  const [editando, setEditando] = useState(null)
  const [coloreando, setColoreando] = useState(null)
  const [borrando, setBorrando] = useState(null)
  const [enviando, setEnviando] = useState(false)
  const [recargas, setRecargas] = useState(0)
  const seccion = useRef(null)
  const titulo = useRef(null)
  // Adónde va el foco cuando desaparece el botón o el campo que lo tenía: «titulo» o el
  // `data-foco` de un botón. Se aplica en cuanto ese botón está en pantalla.
  const focoPendiente = useRef(null)

  useEffect(() => {
    const destino = focoPendiente.current
    if (!destino) return
    const elemento = destino === 'titulo' ? titulo.current : seccion.current?.querySelector(`[data-foco="${destino}"]`)
    if (elemento && !elemento.disabled) {
      elemento.focus()
      focoPendiente.current = null
    }
  })

  useEffect(() => {
    let vigente = true
    listarEtiquetas()
      .then((lista) => vigente && setEtiquetas(lista))
      .catch((e) => vigente && setError(e.message))
    return () => {
      vigente = false
    }
  }, [version, recargas])

  async function hacer(accion, texto, foco) {
    setEnviando(true)
    setError(null)
    setMensaje(null)
    try {
      await accion()
      focoPendiente.current = foco
      setEditando(null)
      setColoreando(null)
      setBorrando(null)
      setMensaje(texto)
      setRecargas((n) => n + 1)
      alCambiar?.()
    } catch (e) {
      setError(e.message)
    } finally {
      setEnviando(false)
    }
  }

  function empezar(cambio) {
    setMensaje(null)
    setEditando(null)
    setColoreando(null)
    setBorrando(null)
    cambio()
  }

  const renombrar = () =>
    hacer(
      () => cambiarEtiqueta(editando.id, { nombre: editando.nombre }),
      `Etiqueta renombrada a «${editando.nombre.trim()}».`,
      `renombrar-${editando.id}`,
    )
  const colorear = (e, color) =>
    hacer(() => cambiarEtiqueta(e.id, { color }), `«${e.nombre}» ahora es ${COLORES_ETIQUETA[color].nombre.toLowerCase()}.`, `color-${e.id}`)
  // Al borrarla desaparece su fila: el foco va al título de la sección.
  const borrar = () => hacer(() => borrarEtiqueta(borrando.id), `Etiqueta «${borrando.nombre}» borrada.`, 'titulo')

  function dejarDeRenombrar() {
    focoPendiente.current = `renombrar-${editando.id}`
    setEditando(null)
  }

  // Al decir que no, el foco vuelve a su «Borrar».
  function noBorrar() {
    focoPendiente.current = `borrar-${borrando.id}`
    setBorrando(null)
  }

  return (
    <section ref={seccion} aria-labelledby={idTitulo} className="rounded-lg border border-slate-200 bg-white p-5">
      <h2 ref={titulo} id={idTitulo} tabIndex={-1} className="mb-1 text-xl font-medium">
        Etiquetas de proveedores
      </h2>
      <p className="mb-3 text-sm text-slate-600">
        Se ponen al editar cada proveedor. Lo que cambies aquí vale para todos.
      </p>
      {error && (
        <p role="alert" className="mb-3 text-sm text-red-700">
          {error}
        </p>
      )}
      {mensaje && (
        <p role="status" className="mb-3 text-sm text-green-800">
          {mensaje}
        </p>
      )}
      {etiquetas === null && !error && <p className="text-sm text-slate-600">Cargando…</p>}
      {etiquetas?.length === 0 && <p className="text-sm text-slate-600">Todavía no hay etiquetas.</p>}
      {etiquetas?.length > 0 && (
        <ul className="grid text-sm">
          {etiquetas.map((e) => (
            <li key={e.id} className="grid gap-2 border-b border-slate-100 py-2">
              {editando?.id === e.id ? (
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    aria-label={`Nuevo nombre de la etiqueta ${e.nombre}`}
                    className="w-full max-w-xs rounded-full border border-slate-300 px-3.5 py-1.5 text-sm focus:border-marca-acento focus:outline-none"
                    maxLength={50}
                    autoFocus
                    value={editando.nombre}
                    onChange={(ev) => setEditando({ ...editando, nombre: ev.target.value })}
                    onKeyDown={(ev) => {
                      // Como el botón: ni dos veces ni con el nombre vacío.
                      if (ev.key === 'Enter' && !enviando && editando.nombre.trim()) renombrar()
                      if (ev.key === 'Escape') dejarDeRenombrar()
                    }}
                  />
                  <button type="button" className={claseAccion} disabled={enviando || !editando.nombre.trim()} onClick={renombrar}>
                    Guardar
                  </button>
                  <button type="button" className="text-slate-700 hover:underline disabled:opacity-50" disabled={enviando} onClick={dejarDeRenombrar}>
                    Cancelar
                  </button>
                </div>
              ) : borrando?.id === e.id ? (
                <div className="flex flex-wrap items-center gap-3">
                  <span>
                    ¿Borrar «{e.nombre}»? Se quitará de {proveedores(e.proveedores)}.
                  </span>
                  <button type="button" className="font-medium text-red-700 hover:underline disabled:opacity-50" disabled={enviando} onClick={borrar}>
                    Sí, borrar
                  </button>
                  <button type="button" autoFocus className="text-slate-700 hover:underline disabled:opacity-50" disabled={enviando} onClick={noBorrar}>
                    No
                  </button>
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-x-3 gap-y-1">
                  <ChipEtiqueta etiqueta={e} />
                  <span className="text-slate-600">{proveedores(e.proveedores)}</span>
                  <span className="ml-auto flex gap-3">
                    <button
                      type="button"
                      className={claseAccion}
                      aria-label={`Color de ${e.nombre}`}
                      data-foco={`color-${e.id}`}
                      aria-expanded={coloreando === e.id}
                      disabled={enviando}
                      onClick={() => (coloreando === e.id ? setColoreando(null) : empezar(() => setColoreando(e.id)))}
                    >
                      Color
                    </button>
                    <button
                      type="button"
                      className={claseAccion}
                      aria-label={`Renombrar ${e.nombre}`}
                      data-foco={`renombrar-${e.id}`}
                      disabled={enviando}
                      onClick={() => empezar(() => setEditando({ id: e.id, nombre: e.nombre }))}
                    >
                      Renombrar
                    </button>
                    <button
                      type="button"
                      className="text-red-700 hover:underline disabled:opacity-50"
                      aria-label={`Borrar ${e.nombre}`}
                      data-foco={`borrar-${e.id}`}
                      disabled={enviando}
                      onClick={() => empezar(() => setBorrando(e))}
                    >
                      Borrar
                    </button>
                  </span>
                </div>
              )}
              {coloreando === e.id && <ElegirColor etiqueta={e} deshabilitado={enviando} onElegir={(color) => colorear(e, color)} />}
            </li>
          ))}
        </ul>
      )}
    </section>
  )
}
