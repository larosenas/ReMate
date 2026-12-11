// CU-004 — Paso 3 ya hecho: las ofertas que se recibieron, solo para consultarlas (desde la
// adjudicación en adelante). La adjudicada se marca. A las demás se les puede preparar el correo
// que explica por qué no se eligieron (CU-005), salvo si la necesidad se canceló.
import { Fragment, useEffect, useState } from 'react'
import { listarOfertas } from '../api/ofertas.js'
import { importeEn } from '../formatos.js'
import CorreoNoSeleccion from './CorreoNoSeleccion.jsx'
import EntregaOferta from './EntregaOferta.jsx'
import { claseBotonSecundario } from './Campo.jsx'

export default function ResumenOfertas({ necesidad }) {
  // null mientras carga, para no decir «No se recibieron ofertas» antes de saberlo.
  const [ofertas, setOfertas] = useState(null)
  const [error, setError] = useState(null)
  const [escribiendo, setEscribiendo] = useState(null)
  // ADR 0017: en una repartida no hay una oferta adjudicada; el correo es para quien no tiene parte.
  const repartida = necesidad.estado === 'repartida'
  // Por el id: el nombre de un proveedor se puede repetir.
  const conParte = new Set((necesidad.partes ?? []).map((p) => p.proveedor_id))
  const conCorreo = (necesidad.oferta_adjudicada_id || repartida) && necesidad.estado !== 'cancelada'
  const elegida = (o) => (repartida ? conParte.has(o.proveedor.id) : o.id === necesidad.oferta_adjudicada_id)

  useEffect(() => {
    let vigente = true
    listarOfertas(necesidad.id)
      .then((lista) => vigente && setOfertas(lista))
      .catch((e) => vigente && setError(e.message))
    return () => {
      vigente = false
    }
  }, [necesidad.id])

  if (error)
    return (
      <p role="alert" className="text-sm text-red-700">
        {error}
      </p>
    )
  if (ofertas === null) return <p className="text-sm text-slate-600">Cargando…</p>
  if (ofertas.length === 0) return <p className="text-sm text-slate-600">No se recibieron ofertas.</p>
  return (
    <table className="w-full text-sm">
      <thead>
        <tr className="border-b border-slate-200 text-left">
          <th className="py-2 font-medium">Proveedor</th>
          <th className="font-medium">Oferta</th>
          <th className="font-medium">Importe sin IVA</th>
          <th className="font-medium">Entrega</th>
          <th className="font-medium">Condiciones de pago</th>
          {conCorreo && (
            <th className="font-medium">
              <span className="sr-only">Correo de no selección</span>
            </th>
          )}
        </tr>
      </thead>
      <tbody>
        {ofertas.map((o) => (
          <Fragment key={o.id}>
            <tr className="border-b border-slate-100">
              <td className="py-2">
                {o.proveedor.nombre}
                {elegida(o) && (
                  <span className="ml-2 rounded bg-green-100 px-2 py-0.5 text-xs text-green-800">{repartida ? 'Con parte' : 'Adjudicada'}</span>
                )}
              </td>
              <td>{o.numero_oferta ?? '—'}</td>
              <td>{importeEn(o.importe_sin_iva, o.moneda)}</td>
              <td>
                <EntregaOferta oferta={o} />
              </td>
              <td>{o.condiciones_pago ?? '—'}</td>
              {conCorreo && (
                <td className="text-right">
                  {!elegida(o) && escribiendo !== o.id && (
                    <button type="button" className={claseBotonSecundario} onClick={() => setEscribiendo(o.id)}>
                      Correo de no selección
                    </button>
                  )}
                </td>
              )}
            </tr>
            {escribiendo === o.id && (
              <tr>
                <td colSpan={6} className="py-3">
                  <CorreoNoSeleccion necesidadId={necesidad.id} oferta={o} onCerrar={() => setEscribiendo(null)} />
                </td>
              </tr>
            )}
          </Fragment>
        ))}
      </tbody>
    </table>
  )
}
