// Pedir oferta a más proveedores después de la primera
// solicitud y hasta adjudicar. El mismo correo, un .eml nuevo solo con ellos en copia oculta; se
// suman a los consultados y queda en el historial. No salen los que ya tienen la petición.
import { useEffect, useRef, useState } from 'react'
import { descargar } from '../api/descargar.js'
import { listar } from '../api/listas.js'
import { ampliarSolicitud, prepararAmpliacion, urlAdjunto } from '../api/necesidades.js'
import { useFocoDeVuelta } from '../foco.js'
import { usePeticionarios } from '../usePeticionarios.js'
import Campo, { claseBoton, claseEntrada } from './Campo.jsx'
import CuerpoPorIdioma from './CuerpoPorIdioma.jsx'
import ElegirProveedores from './ElegirProveedores.jsx'

export default function AmpliarSolicitud({ necesidad, onActualizada }) {
  const [abierto, setAbierto] = useState(false)
  // null mientras se carga la lista.
  const [proveedores, setProveedores] = useState(null)
  const [recargas, setRecargas] = useState(0)
  const [errorProveedores, setErrorProveedores] = useState(null)
  const [elegidos, setElegidos] = useState([])
  const [quitados, setQuitados] = useState([])
  const { peticionarios, peticionarioId, setPeticionarioId, errorPeticionarios } = usePeticionarios(necesidad.peticionario.id)
  const [borrador, setBorrador] = useState(null)
  const [cuerpo, setCuerpo] = useState('')
  const [cargandoIdioma, setCargandoIdioma] = useState(false)
  const [error, setError] = useState(null)
  const [mensaje, setMensaje] = useState(null)
  const [ocupado, setOcupado] = useState(false)
  // Al abrir, el foco va al título del formulario; al cerrar, vuelve al botón que lo abrió; con
  // «Volver a elegir», a «Preparar correo».
  const boton = useRef(null)
  const titulo = useRef(null)
  const volver = useRef(false)
  const botonPreparar = useFocoDeVuelta(Boolean(borrador))

  useEffect(() => {
    if (abierto) titulo.current?.focus()
    else if (volver.current) boton.current?.focus()
    volver.current = false
  }, [abierto])

  const yaPedidos = necesidad.proveedores_solicitados.map((p) => p.id)
  const nuevos = proveedores?.filter((p) => !yaPedidos.includes(p.id))
  const adjuntoIds = necesidad.adjuntos.map((a) => a.id).filter((id) => !quitados.includes(id))

  useEffect(() => {
    if (!abierto) return
    let vigente = true
    listar('/api/proveedores')
      .then((lista) => vigente && setProveedores(lista))
      .catch((e) => vigente && setError(`No se ha podido cargar la lista de proveedores: ${e.message}`))
    return () => {
      vigente = false
    }
  }, [abierto, recargas])

  const alternar = (lista, setLista, id) => setLista(lista.includes(id) ? lista.filter((x) => x !== id) : [...lista, id])

  function cerrar() {
    volver.current = true
    setAbierto(false)
    setBorrador(null)
    setProveedores(null)
    setElegidos([])
    setQuitados([])
    setError(null)
    setErrorProveedores(null)
  }

  async function preparar() {
    if (!elegidos.length) {
      setErrorProveedores('Elige al menos un proveedor.')
      return
    }
    setOcupado(true)
    setError(null)
    setErrorProveedores(null)
    try {
      const datos = await prepararAmpliacion(necesidad.id, adjuntoIds)
      setBorrador(datos)
      setCuerpo(datos.cuerpo)
    } catch (e) {
      setError(e.message)
    } finally {
      setOcupado(false)
    }
  }

  async function generar() {
    if (!cuerpo.trim()) {
      setError('El cuerpo del correo está vacío.')
      return
    }
    setOcupado(true)
    setError(null)
    try {
      const actualizada = await ampliarSolicitud(necesidad.id, {
        peticionario_id: Number(peticionarioId),
        proveedor_ids: elegidos,
        adjunto_ids: adjuntoIds,
        cuerpo,
      })
      const nuevo = actualizada.solicitudes_eml.at(-1)
      if (nuevo) descargar(urlAdjunto(necesidad.id, nuevo.id), nuevo.nombre_archivo)
      cerrar()
      setMensaje('Petición generada: abre el .eml con Outlook y envíalo.')
      await onActualizada(actualizada)
    } catch (e) {
      if (e.detalles?.campo === 'proveedor_ids') {
        // Uno ya tiene la petición o se ha dado de baja: se vuelve a elegir con la lista al día.
        setBorrador(null)
        setErrorProveedores(e.message)
        setRecargas((n) => n + 1)
      } else setError(e.message)
    } finally {
      setOcupado(false)
    }
  }

  if (!abierto) {
    return (
      <div className="mt-4 grid gap-2">
        <div>
          <button
            ref={boton}
            type="button"
            className="text-sm text-marca-acento hover:underline"
            onClick={() => {
              setMensaje(null)
              setAbierto(true)
            }}
          >
            Pedir oferta a más proveedores
          </button>
        </div>
        {mensaje && (
          <p role="status" className="text-sm text-green-800">
            {mensaje}
          </p>
        )}
      </div>
    )
  }

  return (
    <div className="mt-4 grid gap-4 rounded border border-slate-200 p-4">
      <h3 ref={titulo} tabIndex={-1} className="font-medium">
        Pedir oferta a más proveedores
      </h3>
      <fieldset aria-describedby={errorProveedores ? 'error-ampliar-proveedores' : undefined}>
        <legend className="mb-2 text-sm font-medium">Proveedores nuevos (irán en copia oculta)</legend>
        {!nuevos ? (
          <p className="text-sm text-slate-600">Cargando proveedores…</p>
        ) : nuevos.length === 0 ? (
          <p className="text-sm text-slate-600">
            Ya se ha pedido oferta a todos los proveedores activos. Para pedírsela a otro, añádelo antes en «Listas».
          </p>
        ) : (
          <ElegirProveedores
            proveedores={nuevos}
            elegidos={elegidos}
            deshabilitado={Boolean(borrador)}
            onAlternar={(id) => alternar(elegidos, setElegidos, id)}
          />
        )}
        {errorProveedores && (
          <p id="error-ampliar-proveedores" role="alert" className="mt-1 text-sm text-red-700">
            {errorProveedores}
          </p>
        )}
      </fieldset>
      <fieldset>
        <legend className="mb-2 text-sm font-medium">Adjuntos del correo</legend>
        {necesidad.adjuntos.length === 0 && <p className="text-sm text-slate-600">La necesidad no tiene adjuntos.</p>}
        {necesidad.adjuntos.map((a) => (
          <label key={a.id} className="flex items-center gap-2 text-sm">
            <input type="checkbox" checked={!quitados.includes(a.id)} disabled={Boolean(borrador)} onChange={() => alternar(quitados, setQuitados, a.id)} />
            {a.nombre_archivo}
          </label>
        ))}
      </fieldset>
      <div className="max-w-sm">
        <Campo etiqueta="Quién hace la solicitud">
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
      {!borrador ? (
        <div className="flex items-center gap-4">
          <button ref={botonPreparar} type="button" className={claseBoton} disabled={ocupado || !nuevos?.length} onClick={preparar}>
            {ocupado ? 'Preparando…' : 'Preparar correo'}
          </button>
          <button type="button" className="text-sm text-slate-700 hover:underline disabled:opacity-50" disabled={ocupado} onClick={cerrar}>
            Cancelar
          </button>
        </div>
      ) : (
        <div className="grid gap-4">
          <p className="text-sm">
            <span className="font-medium">Asunto:</span> {borrador.asunto}
          </p>
          <CuerpoPorIdioma
            inicial={borrador}
            preparar={(idioma) => prepararAmpliacion(necesidad.id, adjuntoIds, idioma)}
            onCambio={(c) => setCuerpo(c.cuerpo)}
            onCargando={setCargandoIdioma}
            etiqueta="Cuerpo del correo (revísalo y edítalo si hace falta)"
            filas={14}
            className="font-mono"
            autoFocus
          />
          <div className="flex gap-4">
            <button type="button" className={claseBoton} disabled={ocupado || cargandoIdioma} onClick={generar}>
              {ocupado ? 'Generando…' : 'Generar la petición'}
            </button>
            <button type="button" className="text-sm text-slate-700 hover:underline disabled:opacity-50" disabled={ocupado || cargandoIdioma} onClick={() => setBorrador(null)}>
              Volver a elegir
            </button>
          </div>
        </div>
      )}
      {(error || errorPeticionarios) && (
        <p role="alert" className="text-sm text-red-700">
          {error || errorPeticionarios}
        </p>
      )}
    </div>
  )
}
