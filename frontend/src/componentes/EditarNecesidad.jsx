// Después de pedir ofertas y hasta adjudicar, cambiar
// la descripción o añadir adjuntos sin volver atrás. El título y el proyecto no cambian: van en
// el asunto de todos los correos. Cada cambio queda en el historial, con quién lo hizo.
import { useEffect, useRef, useState } from 'react'
import { anadirAdjuntos, cambiarDescripcion } from '../api/necesidades.js'
import { usePeticionarios } from '../usePeticionarios.js'
import Campo, { claseBoton, claseEntrada } from './Campo.jsx'
import SelectorArchivo from './SelectorArchivo.jsx'

const MAX_ADJUNTO = 25 * 1024 * 1024
const claseEnlace = 'text-sm text-marca-acento hover:underline disabled:opacity-50'

export default function EditarNecesidad({ necesidad, onActualizada }) {
  const { peticionarios, peticionarioId, setPeticionarioId, errorPeticionarios } = usePeticionarios(necesidad.peticionario.id)
  // null, 'descripcion' o 'adjuntos'
  const [editando, setEditando] = useState(null)
  const [descripcion, setDescripcion] = useState(necesidad.descripcion)
  const [error, setError] = useState(null)
  // El error de la descripción va junto a su campo.
  const [errorDescripcion, setErrorDescripcion] = useState(null)
  const campoDescripcion = useRef(null)
  const [mensaje, setMensaje] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  // Al cerrar, el botón pulsado desaparece: el foco vuelve al que abrió el panel.
  const botonDescripcion = useRef(null)
  const botonAdjuntos = useRef(null)
  const volverA = useRef(null)

  useEffect(() => {
    if (editando || !volverA.current) return
    ;(volverA.current === 'adjuntos' ? botonAdjuntos : botonDescripcion).current?.focus()
    volverA.current = null
  }, [editando])

  function cerrar() {
    volverA.current = editando
    setEditando(null)
  }

  function empezar(que) {
    setError(null)
    setErrorDescripcion(null)
    setMensaje(null)
    setDescripcion(necesidad.descripcion)
    setEditando(que)
  }

  function errorEnDescripcion(texto) {
    setErrorDescripcion(texto)
    campoDescripcion.current?.focus()
  }

  async function hacer(accion, texto) {
    setOcupado(true)
    setError(null)
    setErrorDescripcion(null)
    let resultado
    try {
      resultado = await accion()
    } catch (e) {
      if (e.detalles?.campo === 'descripcion') errorEnDescripcion(e.message)
      else setError(e.message)
      return
    } finally {
      setOcupado(false)
    }
    // Ya está guardado: si falla la recarga se dice, sin dejar el panel abierto para repetirlo
    // (repetir una subida duplicaría los adjuntos).
    cerrar()
    setMensaje(texto)
    try {
      await onActualizada(resultado)
    } catch {
      setMensaje(null)
      setError(`${texto.slice(0, -1)}, pero no se ha podido recargar la página: recárgala.`)
    }
  }

  const guardarDescripcion = () => {
    if (!descripcion.trim()) {
      errorEnDescripcion('La descripción es obligatoria.')
      return
    }
    hacer(() => cambiarDescripcion(necesidad.id, descripcion, Number(peticionarioId)), 'Descripción cambiada.')
  }

  function subir(evento) {
    const archivos = Array.from(evento.target.files ?? [])
    evento.target.value = ''
    if (!archivos.length) return
    const grande = archivos.find((a) => a.size > MAX_ADJUNTO)
    if (grande) {
      setError(`«${grande.name}» supera el máximo de 25 MB.`)
      return
    }
    // Devuelve los adjuntos, no la necesidad: se recarga.
    hacer(async () => {
      await anadirAdjuntos(necesidad.id, archivos, Number(peticionarioId))
      return undefined
    }, archivos.length === 1 ? 'Adjunto añadido.' : `${archivos.length} adjuntos añadidos.`)
  }

  const quien = (
    <div className="max-w-sm">
      <Campo etiqueta="Quién hace el cambio">
        {(props) => (
          <select {...props} className={claseEntrada} value={peticionarioId} onChange={(e) => setPeticionarioId(e.target.value)}>
            {peticionarios.map((p) => (
              <option key={p.id} value={p.id}>
                {p.nombre_completo}
              </option>
            ))}
          </select>
        )}
      </Campo>
    </div>
  )

  return (
    <div className="mt-5 grid gap-3 border-t border-slate-200 pt-4">
      {!editando && (
        <div className="flex flex-wrap gap-4">
          <button ref={botonDescripcion} type="button" className={claseEnlace} onClick={() => empezar('descripcion')}>
            Cambiar la descripción
          </button>
          <button ref={botonAdjuntos} type="button" className={claseEnlace} onClick={() => empezar('adjuntos')}>
            Añadir adjuntos
          </button>
        </div>
      )}
      {editando && (
        <p className="text-sm text-slate-600">
          El título y el proyecto ya no cambian (van en el asunto de los correos). Si los proveedores tienen que saber el
          cambio, escríbeles tú.
        </p>
      )}
      {editando === 'descripcion' && (
        <div className="grid gap-3">
          <Campo etiqueta="Nueva descripción" error={errorDescripcion}>
            {(props) => (
              <textarea
                {...props}
                ref={campoDescripcion}
                autoFocus
                rows={5}
                className={claseEntrada}
                value={descripcion}
                onChange={(e) => setDescripcion(e.target.value)}
              />
            )}
          </Campo>
          {quien}
          <div className="flex gap-4">
            <button type="button" className={claseBoton} disabled={ocupado} onClick={guardarDescripcion}>
              {ocupado ? 'Guardando…' : 'Guardar la descripción'}
            </button>
            <button type="button" className="text-sm text-slate-700 hover:underline" disabled={ocupado} onClick={cerrar}>
              Cancelar
            </button>
          </div>
        </div>
      )}
      {editando === 'adjuntos' && (
        <div className="grid gap-3">
          {quien}
          <SelectorArchivo etiqueta="Elige los archivos" multiple mostrarSeleccion={false} disabled={ocupado} autoFocus onChange={subir} />
          <div>
            <button type="button" className="text-sm text-slate-700 hover:underline" disabled={ocupado} onClick={cerrar}>
              Cancelar
            </button>
          </div>
        </div>
      )}
      {mensaje && (
        <p role="status" className="text-sm text-green-800">
          {mensaje}
        </p>
      )}
      {(error || errorPeticionarios) && (
        <p role="alert" className="text-sm text-red-700">
          {error || errorPeticionarios}
        </p>
      )}
    </div>
  )
}
