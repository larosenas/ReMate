// Pestañas «Español | Inglés» sobre el cuerpo de un correo a un proveedor. Cada pestaña es su propia versión: la primera llega con el borrador (`inicial`:
// { cuerpo, idioma }) y la otra se pide a la API al abrir su pestaña (`preparar(idioma)` →
// { cuerpo, idioma, avisos? }); no se traduce el texto, se prepara en ese idioma. Lo que se edita
// en una no pasa a la otra. Vale el cuerpo de la pestaña abierta: el padre lo recibe en
// `onCambio({ cuerpo, idioma, editado })`, con `editado` si se ha cambiado alguna de las dos.
// `inicial.avisos`: los de la primera versión, que se ven solo en su pestaña. `onCargando(sí/no)`:
// mientras se prepara la otra, el padre desactiva lo que enviaría o rehará el correo (así
// una respuesta tardía no pisa el borrador nuevo).
import { useEffect, useId, useRef, useState } from 'react'
import Campo, { claseEntrada } from './Campo.jsx'

const IDIOMAS = [
  ['es', 'Español'],
  ['en', 'Inglés'],
]
const NOMBRE = { es: 'español', en: 'inglés' }
const AYUDA = 'Cada pestaña es su propio borrador: lo que cambies en una no pasa a la otra. Se usa el de la pestaña abierta.'

const version = (datos) => ({ propuesto: datos.cuerpo, cuerpo: datos.cuerpo, idioma: datos.idioma, avisos: datos.avisos ?? [] })

export default function CuerpoPorIdioma({ inicial, preparar, onCambio, onCargando, etiqueta, error, filas = 14, className = '', autoFocus = false }) {
  // Sin idioma (no debería pasar con la API actual), español, como siempre.
  const primero = inicial.idioma ?? 'es'
  const [versiones, setVersiones] = useState(() => ({ [primero]: version({ ...inicial, idioma: primero }) }))
  const [activo, setActivo] = useState(primero)
  // Idioma que se está preparando: mientras, no se cambia de pestaña ni se edita (no se pierde
  // nada de lo escrito al llegar la otra versión).
  const [cargando, setCargando] = useState(null)
  const [errorIdioma, setErrorIdioma] = useState('')
  const id = useId()
  const pestanas = useRef({})
  // Si se cierra o se vuelve a preparar el correo mientras llega la otra versión, se descarta.
  const montado = useRef(true)
  useEffect(() => {
    montado.current = true
    return () => {
      montado.current = false
    }
  }, [])

  function avisar(nuevas, idioma) {
    const editado = Object.values(nuevas).some((v) => v.cuerpo !== v.propuesto)
    onCambio({ cuerpo: nuevas[idioma].cuerpo, idioma, editado })
  }

  // Devuelve si se ha pasado a esa pestaña. `deNuevo`: la vuelve a pedir aunque ya esté (la que
  // llegó en otro idioma porque falló la IA).
  async function abrir(idioma, deNuevo = false) {
    if ((idioma === activo && !deNuevo) || cargando) return false
    setErrorIdioma('')
    if (versiones[idioma] && !deNuevo) {
      setActivo(idioma)
      avisar(versiones, idioma)
      return true
    }
    setCargando(idioma)
    onCargando?.(true)
    try {
      const datos = await preparar(idioma)
      if (!montado.current) return false
      const nuevas = { ...versiones, [idioma]: version(datos) }
      setVersiones(nuevas)
      setActivo(idioma)
      avisar(nuevas, idioma)
      return true
    } catch (e) {
      if (montado.current) setErrorIdioma(`No se ha podido preparar el correo en ${NOMBRE[idioma]}: ${e.message}`)
      return false
    } finally {
      if (montado.current) {
        setCargando(null)
        onCargando?.(false)
      }
    }
  }

  // Patrón de pestañas: con las flechas se pasa a la otra; el foco va a ella solo si se ha
  // podido abrir (si no, se quedaría en una pestaña sin seleccionar).
  async function teclas(evento) {
    if (evento.key !== 'ArrowRight' && evento.key !== 'ArrowLeft') return
    evento.preventDefault()
    const otro = activo === 'es' ? 'en' : 'es'
    if (await abrir(otro)) pestanas.current[otro]?.focus()
  }

  const actual = versiones[activo]
  return (
    <div className="grid gap-2 text-sm">
      <div role="tablist" aria-label="Idioma del correo" className="flex gap-1 border-b border-slate-200">
        {IDIOMAS.map(([clave, nombre]) => (
          <button
            key={clave}
            ref={(boton) => {
              pestanas.current[clave] = boton
            }}
            type="button"
            role="tab"
            id={`${id}-${clave}`}
            aria-selected={activo === clave}
            aria-controls={`${id}-panel`}
            tabIndex={activo === clave ? 0 : -1}
            className={`-mb-px border-b-2 px-3 py-1.5 ${activo === clave ? 'border-marca-acento font-medium text-slate-900' : 'border-transparent text-slate-600 hover:text-slate-900'}`}
            onKeyDown={teclas}
            onClick={() => abrir(clave)}
          >
            {nombre}
          </button>
        ))}
      </div>
      {cargando && <p role="status">Preparando el correo en {NOMBRE[cargando]}…</p>}
      {errorIdioma && (
        <p role="alert" className="text-red-700">
          {errorIdioma}
        </p>
      )}
      <div role="tabpanel" id={`${id}-panel`} aria-labelledby={`${id}-${activo}`} className="grid gap-2">
        {actual.idioma !== activo && (
          <p role="status" className="rounded bg-amber-50 px-4 py-2 text-amber-900">
            Sin la IA no se ha podido preparar en {NOMBRE[activo]}: va en {NOMBRE[actual.idioma]}. Tradúcelo a mano si hace falta
            o{' '}
            <button type="button" className="text-marca-acento underline disabled:opacity-50" disabled={Boolean(cargando)} onClick={() => abrir(activo, true)}>
              vuelve a intentarlo
            </button>
            .
          </p>
        )}
        {actual.avisos.length > 0 && (
          <div role="status" className="rounded bg-amber-50 px-4 py-2 text-amber-900">
            <ul>
              {actual.avisos.map((aviso) => (
                <li key={aviso}>{aviso}</li>
              ))}
            </ul>
          </div>
        )}
        <Campo etiqueta={etiqueta} error={error} ayuda={AYUDA}>
          {(props) => (
            <textarea
              {...props}
              // Al pasar a revisar el correo, el foco puede ir directo al cuerpo.
              autoFocus={autoFocus}
              rows={filas}
              readOnly={Boolean(cargando)}
              className={`${claseEntrada} ${className}`}
              value={actual.cuerpo}
              onChange={(e) => {
                const nuevas = { ...versiones, [activo]: { ...actual, cuerpo: e.target.value } }
                setVersiones(nuevas)
                avisar(nuevas, activo)
              }}
            />
          )}
        </Campo>
      </div>
    </div>
  )
}
