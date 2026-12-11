// ADR 0019 — Filas y mejor y peor valor de la comparación por pieza.
import { describe, expect, it } from 'vitest'
import { filasPorPieza, marcadasEnVarios, mejorYPeor } from './piezas.js'

const oferta = (id, moneda, lineas, fecha = null) => ({ id, moneda, fecha_entrega_estimada: fecha, lineas })
const linea = (id, pieza, precio, fecha = null) => ({ id, descripcion: `L${id}`, pieza, precio_unitario: precio, fecha_entrega: fecha })

describe('mejorYPeor', () => {
  it('como la comparativa: menor es mejor, empates marcados, sin dato sin marca', () => {
    expect(mejorYPeor([['a', 1], ['b', 3], ['c', 1], ['d', null], ['e', 2]])).toEqual(
      new Map([
        ['a', 'mejor'],
        ['b', 'peor'],
        ['c', 'mejor'],
      ]),
    )
    expect(mejorYPeor([['a', 5], ['b', 5]])).toEqual(new Map())
    expect(mejorYPeor([['a', '2026-12-01'], ['b', '2026-11-30']])).toEqual(
      new Map([
        ['a', 'peor'],
        ['b', 'mejor'],
      ]),
    )
  })
})

describe('filasPorPieza', () => {
  it('agrupa por pieza sin distinguir mayúsculas y deja al final las líneas sin agrupar', () => {
    const filas = filasPorPieza([
      oferta(1, 'EUR', [linea(1, 'Rodamiento', '10'), linea(2, null, '1')]),
      oferta(2, 'EUR', [linea(3, 'rodamiento', '12', '2026-12-01')], '2026-12-20'),
    ])
    expect(filas.map((f) => [f.nombre, f.sinAgrupar])).toEqual([
      ['Rodamiento', false],
      ['L2', true],
    ])
    const [rodamiento] = filas
    expect(rodamiento.marcas.precio).toEqual(
      new Map([
        [1, 'mejor'],
        [3, 'peor'],
      ]),
    )
    // La línea 1 no tiene fecha: se compara con la de su oferta, que no tiene; sin marca.
    expect(rodamiento.marcas.entrega).toEqual(new Map())
  })

  it('no compara precios en monedas distintas ni una pieza de una sola oferta', () => {
    const filas = filasPorPieza([
      oferta(1, 'EUR', [linea(1, 'A', '10', '2026-12-01'), linea(2, 'B', '5')]),
      oferta(2, 'USD', [linea(3, 'A', '12', '2026-12-05')]),
    ])
    expect(filas[0].marcas.precio).toEqual(new Map())
    expect(filas[0].marcas.entrega.get(1)).toBe('mejor')
    expect(filas[1].marcas).toEqual({ precio: new Map(), entrega: new Map() })
  })
})

describe('marcadasEnVarios', () => {
  it('solo las piezas marcadas en más de una oferta', () => {
    const filas = filasPorPieza([oferta(1, 'EUR', [linea(1, 'A', '1'), linea(2, 'B', '1')]), oferta(2, 'EUR', [linea(3, 'A', '1'), linea(4, 'B', '1')])])
    expect(marcadasEnVarios(filas, { 1: [1, 2], 2: [3] }).map((f) => f.nombre)).toEqual(['A'])
  })
})
