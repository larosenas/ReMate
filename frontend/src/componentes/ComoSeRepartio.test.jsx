// «Cómo se repartió» (ADR 0017): sus textos.
import { render, screen } from '@testing-library/react'
import { MemoryRouter } from 'react-router'
import { describe, expect, it } from 'vitest'
import ComoSeRepartio from './ComoSeRepartio.jsx'

const parte = (id, estado, estado_texto) => ({
  id,
  codigo: `2026113002-${id}`,
  estado,
  estado_texto,
  proveedor: 'Norte',
  lineas: [],
  importe_sin_iva: '20.00',
  moneda: 'EUR',
  numero_pedido_sap: null,
  fecha_entrega_prevista: null,
  fecha_entrega_real: null,
})

function pintar(necesidad) {
  render(
    <MemoryRouter>
      <ComoSeRepartio necesidad={necesidad} />
    </MemoryRouter>,
  )
}

describe('ComoSeRepartio', () => {
  it('cuenta las partes en singular y en plural', () => {
    // Con el modo admin se puede quedar en una sola parte («Repartida entre 1 proveedores»).
    pintar({ reparto_cerrado: 'entregado', partes: [parte(1, 'entregado', 'Entregado')] })
    expect(screen.getByText(/^Repartida en 1 parte\./)).toBeInTheDocument()
  })

  it('no dice «adjudicado» mientras haya partes sin adjudicar', () => {
    pintar({ reparto_cerrado: null, partes: [parte(1, 'en_evaluacion', 'En evaluación'), parte(2, 'en_evaluacion', 'En evaluación')] })
    expect(screen.getByText(/^Repartida en 2 partes\./)).toBeInTheDocument()
    expect(screen.getByRole('rowheader', { name: 'Total' })).toBeInTheDocument()
    expect(screen.queryByText(/adjudicado/i)).not.toBeInTheDocument()
    expect(screen.getByText('40,00 €')).toBeInTheDocument()
  })

  it('cantidades con punto de miles, y dice por qué no hay total', () => {
    pintar({
      reparto_cerrado: null,
      partes: [
        { ...parte(1, 'en_evaluacion', 'En evaluación'), lineas: [{ descripcion: 'Tornillo', cantidad: '1500' }] },
        { ...parte(2, 'en_evaluacion', 'En evaluación'), moneda: 'USD' },
      ],
    })
    expect(screen.getByText('1.500 × Tornillo')).toBeInTheDocument()
    expect(screen.queryByRole('rowheader', { name: 'Total' })).not.toBeInTheDocument()
    expect(screen.getByText(/Sin total: las partes están en monedas distintas/)).toBeInTheDocument()
  })
})
