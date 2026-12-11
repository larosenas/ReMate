// Modo admin (ADR 0015): buscar una necesidad por su código y deshacer su último paso, corregir
// datos cerrados o borrarla con todo lo suyo (escribiendo su código para confirmar).
import { useEffect, useRef, useState } from 'react'
import { borrarNecesidad, corregirNecesidad, deshacerPaso } from '../api/admin.js'
import { listar } from '../api/listas.js'
import { listarNecesidades, obtenerNecesidad } from '../api/necesidades.js'
import { ESTADOS } from '../estados.js'
import Campo, { claseBoton, claseBotonSecundario, claseEntrada } from './Campo.jsx'

const CAMPOS = [
  ['fecha_entrega_prevista', 'Fecha de entrega prevista', 'date'],
  ['fecha_entrega_real', 'Fecha en que llegó', 'date'],
  ['numero_pedido_sap', 'Número de pedido SAP', 'text'],
  ['comentario_entrega', 'Comentario de la entrega', 'textarea'],
]

const valoresDe = (n) => Object.fromEntries(CAMPOS.map(([c]) => [c, n[c] ?? '']))

export default function AdminNecesidad({ alCaducarSesion }) {
  const [codigo, setCodigo] = useState('')
  const [necesidad, setNecesidad] = useState(null)
  const [valores, setValores] = useState({})
  const [confirmarDeshacer, setConfirmarDeshacer] = useState(false)
  // Si al deshacer se vuelve a abrir y su peticionario está dado de baja, el servidor pide a quién
  // pasa: aquí, la lista de activos y el elegido.
  const [reasignar, setReasignar] = useState(null)
  const [reasignarA, setReasignarA] = useState('')
  const [codigoBorrado, setCodigoBorrado] = useState('')
  const [mensaje, setMensaje] = useState(null)
  const [error, setError] = useState(null)
  // Error de un campo concreto al corregir (`detalles.campo` de la API).
  const [errorCampo, setErrorCampo] = useState({})
  const [ocupado, setOcupado] = useState(false)
  const [enfocar, setEnfocar] = useState(false)
  const cabecera = useRef(null)

  async function hacer(accion) {
    setOcupado(true)
    setError(null)
    setErrorCampo({})
    setMensaje(null)
    try {
      await accion()
    } catch (e) {
      if (e.estado === 401) alCaducarSesion()
      else if (e.detalles?.campo === 'reasignar_a') {
        const activos = await listar('/api/peticionarios').catch(() => [])
        setReasignar({ mensaje: e.message, peticionarios: activos.filter((p) => p.activo) })
      }
      else if (CAMPOS.some(([c]) => c === e.detalles?.campo)) setErrorCampo({ [e.detalles.campo]: e.message })
      else setError(e.message)
    } finally {
      setOcupado(false)
    }
  }

  function mostrar(n) {
    setNecesidad(n)
    setValores(valoresDe(n))
    setConfirmarDeshacer(false)
    setCodigoBorrado('')
    setReasignar(null)
    setReasignarA('')
  }

  const buscar = (evento) => {
    evento.preventDefault()
    // La letra de una parte, en mayúscula aunque se escriba en minúscula («2026113001-a»).
    const buscado = codigo.trim().toUpperCase()
    hacer(async () => {
      const lista = await listarNecesidades()
      const encontrada = lista.find((n) => n.codigo === buscado)
      if (encontrada) return mostrar(await obtenerNecesidad(encontrada.id))
      // ADR 0017: las partes de un reparto cerrado no salen en la lista del panel;
      // se buscan en su original.
      const original = lista.find((n) => n.codigos_partes?.includes(buscado))
      const parte = original && (await obtenerNecesidad(original.id)).partes?.find((p) => p.codigo === buscado)
      if (!parte) {
        setNecesidad(null)
        throw new Error(`No hay ninguna necesidad con el código ${buscado}.`)
      }
      mostrar(await obtenerNecesidad(parte.id))
    })
  }

  // Abre en el admin una parte o la original de un reparto. El botón pulsado desaparece: el foco
  // pasa a la necesidad abierta y se anuncia.
  const abrir = (id) =>
    hacer(async () => {
      const otra = await obtenerNecesidad(id)
      setCodigo(otra.codigo)
      mostrar(otra)
      setMensaje(`Abierta la necesidad ${otra.codigo}.`)
      setEnfocar(true)
    })

  useEffect(() => {
    if (enfocar && necesidad) {
      cabecera.current?.focus()
      setEnfocar(false)
    }
  }, [enfocar, necesidad])

  const ultimo = necesidad?.historial?.at(-1)
  // ADR 0017: el reparto solo se deshace con todas sus partes en «En evaluación» (lo comprueba el
  // servidor); si alguna ha avanzado, no se ofrece y se lleva a sus partes.
  const partesAvanzadas = (necesidad?.partes ?? []).filter((p) => p.estado !== 'en_evaluacion')
  const sePuedeDeshacer =
    ultimo?.estado_anterior &&
    ultimo.estado_nuevo === necesidad.estado &&
    necesidad.estado !== 'necesidad_creada' &&
    !(necesidad.estado === 'repartida' && partesAvanzadas.length > 0)

  const deshacer = () =>
    hacer(async () => {
      mostrar(await deshacerPaso(necesidad.id, necesidad.estado, reasignarA ? Number(reasignarA) : null))
      setMensaje(`Paso deshecho: ahora está en «${ESTADOS[ultimo.estado_anterior]}».`)
    })

  const corregir = () =>
    hacer(async () => {
      const cambios = Object.fromEntries(
        CAMPOS.filter(([c]) => (valores[c] ?? '') !== (necesidad[c] ?? '')).map(([c]) => [c, valores[c] === '' ? null : valores[c]]),
      )
      if (!Object.keys(cambios).length) throw new Error('No has cambiado nada.')
      mostrar(await corregirNecesidad(necesidad.id, cambios))
      setMensaje('Datos corregidos.')
    })

  const borrar = () =>
    hacer(async () => {
      const resultado = await borrarNecesidad(necesidad.id, codigoBorrado.trim())
      setNecesidad(null)
      setCodigo('')
      setMensaje(
        `Necesidad ${resultado.codigo} borrada, con ${resultado.archivos} archivo(s)` +
          (resultado.no_borrados ? ` (${resultado.no_borrados} no se han podido borrar del disco).` : '.'),
      )
    })

  return (
    <section aria-labelledby="admin-necesidad" className="grid gap-4 rounded-lg border border-slate-200 p-5">
      <h2 id="admin-necesidad" className="text-xl font-normal">
        Necesidad
      </h2>
      <form onSubmit={buscar} className="flex flex-wrap items-end gap-3">
        <div className="w-56">
          <Campo etiqueta="Código de la necesidad">
            {(props) => <input {...props} className={claseEntrada} value={codigo} onChange={(e) => setCodigo(e.target.value)} />}
          </Campo>
        </div>
        <button type="submit" className={claseBotonSecundario} disabled={ocupado || !codigo.trim()}>
          Buscar
        </button>
      </form>
      {mensaje && (
        <p role="status" className="text-sm text-green-800">
          {mensaje}
        </p>
      )}
      {error && (
        <p role="alert" className="text-sm text-red-700">
          {error}
        </p>
      )}

      {necesidad && (
        <div className="grid gap-5">
          <p ref={cabecera} tabIndex={-1} className="text-sm focus-visible:outline-2 focus-visible:outline-marca-acento">
            <span className="font-medium">
              {necesidad.codigo} {necesidad.titulo}
            </span>{' '}
            · {necesidad.estado_texto ?? ESTADOS[necesidad.estado]}
          </p>
          {necesidad.origen && (
            <p className="text-sm">
              Parte de la necesidad repartida {necesidad.origen.codigo}.{' '}
              <button type="button" className="text-marca-acento underline hover:text-marca-acento-oscuro disabled:opacity-50" disabled={ocupado} onClick={() => abrir(necesidad.origen.id)}>
                Abrir {necesidad.origen.codigo} en el admin
              </button>
            </p>
          )}
          {necesidad.partes?.length > 0 && (
            <div className="grid gap-2">
              <h3 className="font-medium">Partes del reparto</h3>
              <ul className="grid gap-1 text-sm">
                {necesidad.partes.map((p) => (
                  <li key={p.id} className="flex flex-wrap items-center gap-x-3">
                    <span className="tabular-nums">{p.codigo}</span>
                    <span>
                      {p.proveedor ?? '—'} · {p.estado_texto}
                    </span>
                    <button type="button" className="text-marca-acento underline hover:text-marca-acento-oscuro disabled:opacity-50" disabled={ocupado} onClick={() => abrir(p.id)}>
                      Abrir {p.codigo} en el admin
                    </button>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid gap-2">
            <h3 className="font-medium">Deshacer el último paso</h3>
            {sePuedeDeshacer ? (
              confirmarDeshacer ? (
                <div className="flex flex-wrap items-center gap-3 text-sm">
                  <span>
                    Volverá a «{ESTADOS[ultimo.estado_anterior]}» y se quitará lo que guardó el paso (correos y archivos generados,
                    fechas…). Los retrasos registrados se mantienen.
                  </span>
                  {reasignar && (
                    <div className="w-full max-w-sm">
                      <Campo etiqueta="Pasa a" ayuda={reasignar.mensaje}>
                        {(props) => (
                          <select {...props} className={claseEntrada} value={reasignarA} onChange={(e) => setReasignarA(e.target.value)}>
                            <option value="">Elige un peticionario</option>
                            {reasignar.peticionarios.map((p) => (
                              <option key={p.id} value={p.id}>
                                {p.nombre_completo}
                              </option>
                            ))}
                          </select>
                        )}
                      </Campo>
                    </div>
                  )}
                  <button type="button" className={claseBoton} disabled={ocupado || (reasignar && !reasignarA)} onClick={deshacer}>
                    Sí, deshacer
                  </button>
                  <button type="button" className={claseBotonSecundario} onClick={() => setConfirmarDeshacer(false)}>
                    No
                  </button>
                </div>
              ) : (
                <div>
                  <button type="button" className={claseBotonSecundario} onClick={() => setConfirmarDeshacer(true)}>
                    Deshacer «{ESTADOS[ultimo.estado_anterior]}» → «{ESTADOS[necesidad.estado]}»
                  </button>
                </div>
              )
            ) : necesidad.estado === 'repartida' && partesAvanzadas.length > 0 ? (
              <p className="text-sm text-slate-600">
                {partesAvanzadas.map((p) => p.codigo).join(', ')} ya {partesAvanzadas.length === 1 ? 'ha' : 'han'} pasado de «En
                evaluación»: el reparto solo se deshace con todas sus partes en «En evaluación». Para volver atrás en una parte, ábrela
                en «Partes del reparto».
              </p>
            ) : (
              <p className="text-sm text-slate-600">No hay ningún paso que deshacer.</p>
            )}
          </div>

          <div className="grid gap-3">
            <h3 className="font-medium">Corregir datos</h3>
            <div className="grid gap-3 sm:grid-cols-2">
              {CAMPOS.map(([campo, etiqueta, tipo]) => (
                <Campo key={campo} etiqueta={etiqueta} error={errorCampo[campo]}>
                  {(props) =>
                    tipo === 'textarea' ? (
                      <textarea {...props} rows={2} maxLength={1000} className={claseEntrada} value={valores[campo]} onChange={(e) => setValores({ ...valores, [campo]: e.target.value })} />
                    ) : (
                      <input {...props} type={tipo} className={claseEntrada} value={valores[campo]} onChange={(e) => setValores({ ...valores, [campo]: e.target.value })} />
                    )
                  }
                </Campo>
              ))}
            </div>
            <div>
              <button type="button" className={claseBotonSecundario} disabled={ocupado} onClick={corregir}>
                Guardar las correcciones
              </button>
            </div>
          </div>

          <div className="grid gap-3 rounded border border-red-300 bg-red-50 p-4">
            <h3 className="font-medium text-red-900">Borrar la necesidad</h3>
            <p className="text-sm text-red-900">
              Se borra de verdad, con sus ofertas, archivos, historial, retrasos y comentarios. No se puede deshacer.
            </p>
            <div className="flex flex-wrap items-end gap-3">
              <div className="w-56">
                <Campo etiqueta={`Escribe ${necesidad.codigo} para confirmar`}>
                  {(props) => <input {...props} className={claseEntrada} value={codigoBorrado} onChange={(e) => setCodigoBorrado(e.target.value)} />}
                </Campo>
              </div>
              <button type="button" className={claseBoton} disabled={ocupado || codigoBorrado.trim() !== necesidad.codigo} onClick={borrar}>
                Borrar definitivamente
              </button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}
