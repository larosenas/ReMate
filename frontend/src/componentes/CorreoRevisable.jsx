// Correo a un proveedor que redacta la IA y que se revisa y se descarga como .eml para enviarlo
// a mano; no se guarda en ReMate. Lo usan la petición de los datos que faltan (CU-004) y el
// correo a los proveedores no elegidos (CU-005).
// `preparar(idioma)` devuelve el borrador ({para, asunto, cuerpo, idioma, avisos}); sin idioma, el
// del proveedor, y con 'es' o 'en', el de su pestaña. `generar(cuerpo)`, el archivo
// ({blob, nombre}).
import { useEffect, useState } from 'react'
import { descargar } from '../api/descargar.js'
import { claseBoton } from './Campo.jsx'
import CuerpoPorIdioma from './CuerpoPorIdioma.jsx'

export default function CorreoRevisable({ etiqueta, titulo, preparar, generar, onCerrar }) {
  const [borrador, setBorrador] = useState(null)
  const [cuerpo, setCuerpo] = useState('')
  const [error, setError] = useState('')
  const [errorCuerpo, setErrorCuerpo] = useState('')
  const [ocupado, setOcupado] = useState(false)
  const [descargado, setDescargado] = useState(false)
  const [cargandoIdioma, setCargandoIdioma] = useState(false)

  useEffect(() => {
    let vigente = true
    preparar()
      .then((datos) => {
        if (!vigente) return
        setBorrador(datos)
        setCuerpo(datos.cuerpo)
      })
      .catch((e) => vigente && setError(e.message))
    return () => {
      vigente = false
    }
  }, [preparar])

  async function descargarEml() {
    if (!cuerpo.trim()) {
      setErrorCuerpo('El cuerpo del correo está vacío.')
      return
    }
    setErrorCuerpo('')
    setError('')
    setOcupado(true)
    try {
      const { blob, nombre } = await generar(cuerpo)
      const url = URL.createObjectURL(blob)
      descargar(url, nombre)
      // Se libera después: algunos navegadores empiezan la descarga tras el clic.
      setTimeout(() => URL.revokeObjectURL(url), 1000)
      setDescargado(true)
    } catch (e) {
      if (e.detalles?.campo === 'cuerpo') setErrorCuerpo(e.message)
      else setError(e.message)
    } finally {
      setOcupado(false)
    }
  }

  return (
    <section aria-label={etiqueta} className="grid gap-3 rounded border border-slate-200 p-4 text-sm">
      <h4 className="font-medium">{titulo}</h4>
      {!borrador && !error && <p role="status">Preparando el correo…</p>}
      {borrador && (
        <>
          <p>
            <span className="font-medium">Para:</span> {borrador.para}
          </p>
          <p>
            <span className="font-medium">Asunto:</span> {borrador.asunto}
          </p>
          <CuerpoPorIdioma
            inicial={borrador}
            preparar={preparar}
            onCambio={(c) => {
              setCuerpo(c.cuerpo)
              setDescargado(false)
            }}
            onCargando={setCargandoIdioma}
            etiqueta="Cuerpo del correo (revísalo y edítalo si hace falta)"
            error={errorCuerpo}
            className="font-mono"
          />
          {descargado && <p role="status">Correo descargado: ábrelo con Outlook y envíalo. No se guarda en ReMate.</p>}
        </>
      )}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      <div className="flex flex-wrap items-center gap-4">
        {borrador && (
          <button type="button" className={claseBoton} disabled={ocupado || cargandoIdioma} onClick={descargarEml}>
            {ocupado ? 'Generando…' : 'Descargar el .eml'}
          </button>
        )}
        <button type="button" className="text-slate-700 hover:underline" onClick={onCerrar}>
          Cerrar
        </button>
      </div>
    </section>
  )
}
