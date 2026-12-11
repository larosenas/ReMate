// ADR 0017: en la necesidad repartida, cómo se repartió. Una fila por parte, con su proveedor, lo
// que se le adjudicó, el importe, el pedido SAP, la entrega y el estado. Cuando se cierran todas,
// la original lo cuenta todo y es la única que sale en el panel.
import { Link } from 'react-router'
import { cantidad, fechaCorta, importeEn } from '../formatos.js'

function Entrega({ parte }) {
  if (parte.fecha_entrega_real) return <>Entregado el {fechaCorta(parte.fecha_entrega_real)}</>
  if (parte.fecha_entrega_prevista) return <>Prevista el {fechaCorta(parte.fecha_entrega_prevista)}</>
  return '—'
}

// Lo adjudicado sin las partes canceladas, si todas están en la misma moneda y con importe.
function total(partes) {
  const vivas = partes.filter((p) => p.estado !== 'cancelada')
  const monedas = new Set(vivas.map((p) => p.moneda))
  if (vivas.length === 0 || monedas.size !== 1 || vivas.some((p) => p.importe_sin_iva == null)) return null
  const suma = vivas.reduce((s, p) => s + Number(p.importe_sin_iva), 0)
  return importeEn(suma.toFixed(2), vivas[0].moneda)
}

export default function ComoSeRepartio({ necesidad }) {
  const { partes } = necesidad
  const suma = total(partes)
  return (
    <section aria-labelledby="como-se-repartio" className="rounded-lg border-l-4 border-sky-400 bg-sky-50 px-4 py-3 text-sm">
      <h2 id="como-se-repartio" className="font-medium">
        Cómo se repartió
      </h2>
      <p className="mt-1">
        Repartida en {partes.length} {partes.length === 1 ? 'parte' : 'partes'}.{' '}
        {necesidad.reparto_cerrado ? 'Todas las partes están cerradas.' : 'Cada parte sigue por su cuenta.'}
      </p>
      <div className="mt-2 overflow-x-auto">
        <table className="w-full text-left">
          <thead>
            <tr className="border-b border-sky-200">
              <th className="py-1.5 pr-3 font-medium">Parte</th>
              <th className="py-1.5 pr-3 font-medium">Proveedor</th>
              {/* «Líneas», no «Lo adjudicado»: puede haber partes sin adjudicar. */}
              <th className="py-1.5 pr-3 font-medium">Líneas</th>
              <th className="py-1.5 pr-3 text-right font-medium">Importe sin IVA</th>
              <th className="py-1.5 pr-3 font-medium">Pedido SAP</th>
              <th className="py-1.5 pr-3 font-medium">Entrega</th>
              <th className="py-1.5 font-medium">Estado</th>
            </tr>
          </thead>
          <tbody>
            {partes.map((p) => (
              <tr key={p.id} className="border-b border-sky-100 align-top">
                <td className="py-1.5 pr-3">
                  <Link to={`/necesidades/${p.id}`} className="font-medium text-marca-acento tabular-nums hover:underline">
                    {p.codigo}
                  </Link>
                </td>
                <td className="py-1.5 pr-3">{p.proveedor ?? '—'}</td>
                <td className="py-1.5 pr-3">
                  {p.lineas?.length > 0 ? (
                    <ul>
                      {p.lineas.map((l, i) => (
                        <li key={i}>
                          {cantidad(l.cantidad)} × {l.descripcion}
                        </li>
                      ))}
                    </ul>
                  ) : (
                    '—'
                  )}
                </td>
                <td className="py-1.5 pr-3 text-right tabular-nums">{importeEn(p.importe_sin_iva, p.moneda)}</td>
                <td className="py-1.5 pr-3 tabular-nums">{p.numero_pedido_sap ?? '—'}</td>
                <td className="py-1.5 pr-3 tabular-nums">
                  <Entrega parte={p} />
                </td>
                <td className="py-1.5">{p.estado_texto}</td>
              </tr>
            ))}
          </tbody>
          {suma && (
            <tfoot>
              <tr>
                <th scope="row" colSpan={3} className="py-1.5 pr-3 font-medium">
                  {/* «Total», no «adjudicado»: puede haber partes sin adjudicar todavía. */}
                  Total{partes.some((p) => p.estado === 'cancelada') && ' (sin las partes canceladas)'}
                </th>
                <td className="py-1.5 pr-3 text-right font-medium tabular-nums">{suma}</td>
                <td colSpan={3} />
              </tr>
            </tfoot>
          )}
        </table>
      </div>
      {!suma && partes.some((p) => p.estado !== 'cancelada') && (
        <p className="mt-1 text-slate-600">Sin total: las partes están en monedas distintas o alguna no tiene importe.</p>
      )}
    </section>
  )
}
