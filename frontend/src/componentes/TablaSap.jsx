// CU-005 — Tabla para SAP con las columnas y los formatos exactos, y botones para copiar sus filas
// (separadas por tabuladores) o una sola columna (un valor por línea), para pegarlas en SAP.
import { useState } from 'react'
import { MENSAJE_SIN_COPIAR, useCopiar } from '../portapapeles.js'
import { COLUMNAS_SAP as COLUMNAS, columnaComoTexto, filasComoTexto } from '../sap.js'

const titulos = Object.fromEntries(COLUMNAS)

export default function TablaSap({ filas }) {
  const [copiado, copiar] = useCopiar()
  // Qué se copió la última vez: 'filas' o la clave de una columna.
  const [que, setQue] = useState(null)

  function copiarLo(clave, texto) {
    setQue(clave)
    copiar(texto)
  }

  if (!filas.length) return <p className="text-sm text-slate-600">La oferta no tiene líneas.</p>
  return (
    <div>
      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead>
            <tr className="text-left">
              {COLUMNAS.map(([clave, titulo]) => (
                <th key={clave} className="pt-2 pr-4 align-bottom font-medium">
                  {titulo}
                </th>
              ))}
            </tr>
            {/* Los botones en su propia fila, para que el título de cada columna sea solo su
                nombre al leerlo con un lector de pantalla. */}
            <tr className="border-b border-slate-200 text-left">
              {COLUMNAS.map(([clave, titulo]) => (
                <td key={clave} className="pr-4 pb-2">
                  <button
                    type="button"
                    aria-label={`Copiar la columna ${titulo}`}
                    className="text-xs text-marca-acento hover:underline"
                    onClick={() => copiarLo(clave, columnaComoTexto(filas, clave))}
                  >
                    {copiado === 'ok' && que === clave ? 'Copiada' : 'Copiar'}
                  </button>
                </td>
              ))}
            </tr>
          </thead>
          <tbody className="font-mono">
            {filas.map((fila, i) => (
              <tr key={i} className="border-b border-slate-100">
                {COLUMNAS.map(([clave]) => (
                  <td key={clave} className="py-1 pr-4">
                    {fila[clave]}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <button type="button" className="mt-2 text-sm text-marca-acento hover:underline" onClick={() => copiarLo('filas', filasComoTexto(filas))}>
        {copiado === 'ok' && que === 'filas' ? 'Filas copiadas' : 'Copiar las filas'}
      </button>
      {/* El texto del botón cambia, pero eso no se anuncia: lo dice esta región. */}
      <p role="status" className="sr-only">
        {copiado === 'ok' && (que === 'filas' ? 'Filas copiadas' : `Columna ${titulos[que]} copiada`)}
      </p>
      {copiado === 'error' && (
        <p role="alert" className="text-sm text-red-700">
          {MENSAJE_SIN_COPIAR}
        </p>
      )}
    </div>
  )
}
