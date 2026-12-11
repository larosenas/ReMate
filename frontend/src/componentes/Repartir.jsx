// ADR 0017 — Repartir la necesidad entre varios proveedores: se marcan
// las líneas de cada oferta que se adjudican (líneas enteras) y, al confirmar, ReMate crea una
// necesidad por proveedor, «En evaluación», que después se adjudica como siempre. La original
// pasa a «Repartida».
// ADR 0019: las líneas se marcan en una tabla por pieza, para elegir la mejor oferta
// de cada una. Al abrir, la IA agrupa las líneas sin pieza, y la agrupación se puede corregir.
import { useEffect, useRef, useState } from 'react'
import { repartir } from '../api/adjudicacion.js'
import { agruparPiezas, cambiarPieza } from '../api/ofertas.js'
import { llevarA } from '../desplazamiento.js'
import { filasPorPieza, marcadasEnVarios } from '../piezas.js'
import { usePeticionarios } from '../usePeticionarios.js'
import Campo, { claseBoton, claseBotonSecundario, claseEntrada } from './Campo.jsx'
import TablaPiezas from './TablaPiezas.jsx'

// `onCambiarOfertas`: recibe la lista nueva o una función que la calcula (como `setOfertas`), al
// agrupar o corregir las piezas.
export default function Repartir({ necesidad, ofertas, onCancelar, onRepartida, onCambiarOfertas }) {
  // { [oferta_id]: [linea_id, …] } con lo marcado.
  const [marcadas, setMarcadas] = useState({})
  const { peticionarios, peticionarioId, setPeticionarioId, errorPeticionarios } = usePeticionarios(necesidad.peticionario.id)
  const [error, setError] = useState('')
  const [enviando, setEnviando] = useState(false)
  // «Repartida» es final y crea varias necesidades: se confirma, con el foco en «No».
  const [confirmando, setConfirmando] = useState(false)
  const raiz = useRef(null)
  useEffect(() => llevarA(raiz.current, { enfocar: true }), [])

  const conLineas = ofertas.filter((o) => o.lineas.length > 0)
  // Solo los ids que siguen en la oferta: si se guarda la oferta mientras tanto, sus líneas se
  // rehacen con otros ids.
  const partes = conLineas
    .map((o) => ({ oferta_id: o.id, linea_ids: (marcadas[o.id] ?? []).filter((id) => o.lineas.some((li) => li.id === id)) }))
    .filter((p) => p.linea_ids.length > 0)
  const filas = filasPorPieza(conLineas)
  const repetidas = marcadasEnVarios(filas, marcadas)

  // Agrupar por pieza (ADR 0019): al abrir, si hay líneas sin pieza y al menos dos ofertas con
  // líneas, una sola vez (cada llamada a la IA se paga). Si falla, «Volver a intentarlo».
  const [agrupando, setAgrupando] = useState(false)
  const [avisosPiezas, setAvisosPiezas] = useState([])
  const [corrigiendo, setCorrigiendo] = useState(false)
  const [guardandoPieza, setGuardandoPieza] = useState(false)
  // Errores de agrupar o mover (en rojo, junto a la tabla) y lo que se anuncia al mover.
  const [errorPiezas, setErrorPiezas] = useState('')
  const [movida, setMovida] = useState(null)
  const porAgrupar = conLineas.length >= 2 && conLineas.some((o) => o.lineas.some((li) => !li.pieza))
  const pedida = useRef(false)
  // Una respuesta que llega después de cerrar «Repartir» no cambia las ofertas: la página puede
  // ser ya la de otra necesidad.
  const montado = useRef(true)
  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
    }
  }, [])

  async function agrupar() {
    setAgrupando(true)
    setAvisosPiezas([])
    setErrorPiezas('')
    try {
      const { ofertas: nuevas, avisos } = await agruparPiezas(necesidad.id)
      if (!montado.current) return
      onCambiarOfertas(nuevas)
      setAvisosPiezas(avisos)
    } catch (e) {
      if (montado.current) setErrorPiezas(e.message)
    } finally {
      if (montado.current) setAgrupando(false)
    }
  }

  useEffect(() => {
    if (!porAgrupar || pedida.current) return
    pedida.current = true
    agrupar()
    // Solo al abrir: después, a mano («Volver a intentarlo»).
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  // `cambio`: { pieza } o { aparte: true }.
  async function moverLinea(oferta, linea, cambio) {
    setGuardandoPieza(true)
    setErrorPiezas('')
    try {
      const guardada = await cambiarPieza(necesidad.id, oferta.id, linea.id, cambio)
      if (!montado.current) return
      onCambiarOfertas((lista) => lista?.map((o) => (o.id === guardada.id ? guardada : o)) ?? lista)
      const pieza = guardada.lineas.find((li) => li.id === linea.id)?.pieza
      setMovida({ id: linea.id, texto: `«${linea.descripcion}» (${oferta.proveedor.nombre}) está ahora en «${pieza}».` })
    } catch (e) {
      if (montado.current) setErrorPiezas(e.message)
    } finally {
      if (montado.current) setGuardandoPieza(false)
    }
  }

  function alternar(oferta, linea) {
    const actuales = marcadas[oferta.id] ?? []
    // Lo que se confirma tiene que ser lo marcado: si cambia, se vuelve a pedir.
    setConfirmando(false)
    setMarcadas({
      ...marcadas,
      [oferta.id]: actuales.includes(linea.id) ? actuales.filter((i) => i !== linea.id) : [...actuales, linea.id],
    })
  }

  function pedirConfirmacion() {
    if (partes.length < 2) {
      setError('Marca líneas de al menos dos proveedores. Con uno solo, elige su oferta y adjudícala.')
      return
    }
    setError('')
    setConfirmando(true)
  }

  async function confirmar() {
    if (enviando || partes.length < 2) return
    setEnviando(true)
    try {
      await onRepartida(await repartir(necesidad.id, { peticionario_id: Number(peticionarioId), partes }))
    } catch (e) {
      setError(e.message)
      setConfirmando(false)
    } finally {
      setEnviando(false)
    }
  }

  return (
    <div className="mt-4 grid gap-4 rounded border border-marca-acento/40 bg-white p-4 text-sm">
      <h4 ref={raiz} className="scroll-mt-6 text-lg font-medium">
        Repartir entre proveedores
      </h4>
      {/* Con una sola oferta con líneas no hay nada que agrupar ni que comparar. */}
      {conLineas.length > 1 && (
        <p className="text-slate-600">
          La IA agrupa las líneas por pieza: comprueba que lo ha hecho bien. En verde, el mejor precio unitario y la mejor entrega de
          cada pieza; en rojo, el peor.
        </p>
      )}
      {/* Regiones vivas siempre montadas (no ocultas con display: none): se anuncia cuando
          cambia su texto. */}
      <div className="grid gap-2">
        <p role="status" className="text-slate-700">
          {agrupando ? 'Agrupando las líneas por pieza con la IA…' : (movida?.texto ?? '')}
        </p>
        <div role="status" className={avisosPiezas.length > 0 ? 'grid gap-1 rounded bg-amber-50 px-4 py-2 text-amber-900' : ''}>
          {avisosPiezas.map((a, i) => (
            <p key={i}>{a}</p>
          ))}
        </div>
        {errorPiezas && (
          <p role="alert" className="text-red-700">
            {errorPiezas}
          </p>
        )}
      </div>
      {conLineas.length > 0 && (
        <TablaPiezas
          ofertas={conLineas}
          filas={filas}
          marcadas={marcadas}
          onAlternar={alternar}
          corrigiendo={corrigiendo}
          // Mientras la IA agrupa no se corrige: sus respuestas se pisarían.
          bloqueado={guardandoPieza || agrupando}
          enfocar={movida?.id}
          onMover={moverLinea}
        />
      )}
      {conLineas.length > 1 && (
        <div className="flex flex-wrap items-center gap-4">
          <button type="button" className={claseBotonSecundario} disabled={agrupando} onClick={() => setCorrigiendo(!corrigiendo)}>
            {corrigiendo ? 'Terminar de corregir' : 'Corregir la agrupación'}
          </button>
          {porAgrupar && !agrupando && (
            <button type="button" className="text-marca-acento hover:underline" onClick={agrupar}>
              {avisosPiezas.length > 0 ? 'Volver a intentarlo' : 'Agrupar con la IA'}
            </button>
          )}
        </div>
      )}
      {ofertas.length > conLineas.length && (
        <p className="text-slate-600">Las ofertas sin líneas no se pueden repartir: añádelas en «Revisar» si hace falta.</p>
      )}
      <div className="max-w-sm">
        <Campo etiqueta="Quién reparte">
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
      {(error || errorPeticionarios) && (
        <p role="alert" className="text-red-700">
          {error || errorPeticionarios}
        </p>
      )}
      {confirmando ? (
        <div role="group" aria-labelledby="pregunta-reparto" className="grid gap-2 rounded border border-amber-300 bg-amber-50 p-3">
          <p id="pregunta-reparto">
            {repetidas.length > 0 && (
              <>
                Ojo: {repetidas.map((f) => `«${f.nombre}»`).join(', ')} {repetidas.length === 1 ? 'está marcada' : 'están marcadas'} en más de un
                proveedor.{' '}
              </>
            )}
            Se crearán {partes.length} necesidades, una por proveedor, que después se adjudican como siempre, y esta pasará a «Repartida», sin vuelta atrás. ¿Repartir?
          </p>
          <div className="flex flex-wrap items-center gap-4">
            <button type="button" className={claseBoton} disabled={enviando} onClick={confirmar}>
              {enviando ? 'Repartiendo…' : 'Sí, repartir'}
            </button>
            <button type="button" autoFocus className="text-slate-700 hover:underline" disabled={enviando} onClick={() => setConfirmando(false)}>
              No
            </button>
          </div>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-4">
          <button type="button" className={claseBoton} onClick={pedirConfirmacion}>
            {partes.length >= 2 ? `Repartir entre ${partes.length} proveedores` : 'Repartir entre proveedores'}
          </button>
          <button type="button" className="text-slate-700 hover:underline" onClick={onCancelar}>
            Cancelar
          </button>
        </div>
      )}
    </div>
  )
}
