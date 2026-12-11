// Vista previa de un archivo de una oferta en la misma pantalla, sin descargarlo.
// La API saca lo que sabe leer (`GET …/adjuntos/{id}/vista`): el correo, con sus
// cabeceras y su cuerpo; el Word y los textos, en texto; el Excel, en tablas por hoja. La imagen
// se ve tal cual. Sin el formato original: para verlo igual que el proveedor, «Descargar».
import { useEffect, useRef, useState } from 'react'
import { urlAdjunto, verAdjunto } from '../api/necesidades.js'
import { llevarA } from '../desplazamiento.js'
import { fechaHora } from '../formatos.js'

const AVISO_RECORTADO = 'Es muy largo: solo se ve el principio. Descárgalo para verlo entero.'

function Texto({ texto, recortado }) {
  return (
    <>
      {/* Se desplaza: tiene que poder recibir el foco (regla «scrollable-region-focusable»). */}
      {/* eslint-disable-next-line jsx-a11y-x/no-noninteractive-tabindex */}
      <pre role="region" tabIndex={0} aria-label="Texto del archivo" className="max-h-96 overflow-auto rounded bg-slate-50 p-3 font-sans text-sm whitespace-pre-wrap">
        {texto || '(vacío)'}
      </pre>
      {recortado && <p className="text-xs text-slate-600">{AVISO_RECORTADO}</p>}
    </>
  )
}

function Correo({ vista }) {
  return (
    <>
      <dl className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1">
        {[
          ['De', vista.de],
          ['Fecha', vista.fecha && fechaHora(vista.fecha)],
          ['Asunto', vista.asunto],
          ['Adjuntos', vista.adjuntos.length ? vista.adjuntos.join(', ') : 'Ninguno'],
        ].map(([etiqueta, valor]) => (
          <div key={etiqueta} className="contents">
            <dt className="text-slate-600">{etiqueta}</dt>
            <dd className="break-words">{valor || '—'}</dd>
          </div>
        ))}
      </dl>
      <Texto texto={vista.cuerpo} recortado={vista.recortado} />
    </>
  )
}

// Letra de la columna de Excel (0 → A, 26 → AA): no se sabe si la primera fila es la cabecera.
function letra(n) {
  return n < 26 ? String.fromCharCode(65 + n) : letra(Math.floor(n / 26) - 1) + letra(n % 26)
}

function Tabla({ vista }) {
  return (
    // eslint-disable-next-line jsx-a11y-x/no-noninteractive-tabindex
    <div role="region" tabIndex={0} aria-label="Hojas del libro" className="grid max-h-96 gap-4 overflow-auto">
      {vista.hojas.map((hoja, i) => (
        <table key={`${i}-${hoja.nombre}`} className="text-sm">
          <caption className="mb-1 text-left font-medium">Hoja «{hoja.nombre}»</caption>
          <thead>
            <tr className="text-left text-xs text-slate-500">
              {Array.from({ length: Math.max(0, ...hoja.filas.map((f) => f.length)) }, (_, c) => (
                <th key={c} scope="col" className="px-2 font-normal">
                  {letra(c)}
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {hoja.filas.map((fila, f) => (
              <tr key={f} className="border-b border-slate-100">
                {fila.map((celda, c) => (
                  <td key={c} className="px-2 py-1 align-top">
                    {celda}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      ))}
      {vista.hojas.some((h) => h.mas_filas) && <p className="text-xs text-slate-600">Alguna hoja tiene más filas: solo se ven las primeras.</p>}
      {vista.mas_hojas && <p className="text-xs text-slate-600">El libro tiene más hojas: solo se ven las primeras.</p>}
    </div>
  )
}

export default function VistaPrevia({ necesidadId, archivo, onCerrar }) {
  const [vista, setVista] = useState(null)
  const [error, setError] = useState('')
  const raiz = useRef(null)
  const url = urlAdjunto(necesidadId, archivo.id)

  // Al abrirla, la pantalla baja hasta ella y el foco va a su título.
  useEffect(() => llevarA(raiz.current, { enfocar: true, bloque: 'nearest' }), [])

  useEffect(() => {
    let vigente = true
    verAdjunto(necesidadId, archivo.id)
      .then((datos) => vigente && setVista(datos))
      .catch((e) => vigente && setError(e.message))
    return () => {
      vigente = false
    }
  }, [necesidadId, archivo.id])

  return (
    <section ref={raiz} aria-label={`Vista previa de ${archivo.nombre_archivo}`} className="mt-3 grid gap-3 rounded border border-slate-200 p-4 text-sm">
      <h3 className="font-medium break-words">{archivo.nombre_archivo}</h3>
      {!vista && !error && <p role="status">Preparando la vista previa…</p>}
      {error && (
        <p role="alert" className="text-red-700">
          {error}
        </p>
      )}
      {vista?.tipo === 'imagen' && <img src={`${url}?abrir=true`} alt={archivo.nombre_archivo} className="max-h-96 max-w-full object-contain" />}
      {vista?.tipo === 'pdf' && (
        <p>
          <a className="text-marca-acento hover:underline" href={`${url}?abrir=true`} target="_blank" rel="noopener">
            Abrir el PDF en otra pestaña
          </a>
        </p>
      )}
      {vista?.tipo === 'correo' && <Correo vista={vista} />}
      {vista?.tipo === 'texto' && <Texto texto={vista.texto} recortado={vista.recortado} />}
      {vista?.tipo === 'tabla' && <Tabla vista={vista} />}
      {vista?.tipo === 'no_disponible' && <p className="rounded bg-amber-50 px-4 py-2 text-amber-900">{vista.motivo}</p>}
      {vista && vista.tipo !== 'imagen' && vista.tipo !== 'pdf' && vista.tipo !== 'no_disponible' && (
        <p className="text-xs text-slate-600">Vista sin el formato original: para verlo como lo envió el proveedor, descárgalo.</p>
      )}
      <div className="flex flex-wrap items-center gap-4">
        <a className="text-marca-acento hover:underline" href={url}>
          Descargar
        </a>
        <button type="button" className="text-slate-700 hover:underline" onClick={onCerrar}>
          Cerrar la vista previa
        </button>
      </div>
    </section>
  )
}
