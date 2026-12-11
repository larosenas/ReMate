// ADR 0017 — Repartir una necesidad entre varios proveedores; ADR 0019 — con la tabla por pieza
// (la API se simula).
import { fireEvent, render, screen, within } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it, vi } from 'vitest'
import { cuerpoDe, llamadas, respuestaJson, simularFetch } from '../pruebas/api.js'
import { problemasDeAccesibilidad } from '../pruebas/accesibilidad.js'
import PistaProceso from './PistaProceso.jsx'
import Repartir from './Repartir.jsx'

const ANA = { id: 1, nombre_completo: 'Ana Prueba' }
const NECESIDAD = { id: 7, estado: 'en_evaluacion', peticionario: ANA }
const linea = (id, descripcion, { fecha = null, precio = '10.00', pieza = null } = {}) => ({
  id,
  descripcion,
  cantidad: '1',
  precio_unitario: precio,
  fecha_entrega: fecha,
  pieza,
})
const OFERTAS = [
  {
    id: 30,
    moneda: 'EUR',
    numero_oferta: 'OF-1',
    fecha_entrega_estimada: '2026-11-15',
    proveedor: { id: 2, nombre: 'FICMEC' },
    lineas: [linea(1, 'Útil X'), linea(2, 'Útil Y', { fecha: '2026-11-20' })],
  },
  { id: 31, moneda: 'EUR', numero_oferta: null, fecha_entrega_estimada: '2026-11-30', proveedor: { id: 3, nombre: 'Acme' }, lineas: [linea(3, 'Util Y (acero)', { precio: '8.00' })] },
  { id: 32, moneda: 'EUR', numero_oferta: null, fecha_entrega_estimada: null, proveedor: { id: 4, nombre: 'Zeta' }, lineas: [] },
]
// Lo que devuelve la IA: «Útil Y» de FICMEC y «Util Y (acero)» de Acme son la misma pieza.
const PIEZAS = { 1: 'Útil X', 2: 'Útil Y', 3: 'Útil Y' }
const agrupadas = (ofertas) => ofertas.map((o) => ({ ...o, lineas: o.lineas.map((li) => ({ ...li, pieza: PIEZAS[li.id] })) }))

// Como SeccionOfertas: las ofertas viven en el padre, que las cambia al agrupar o corregir.
function ConOfertas({ iniciales, onRepartida }) {
  const [ofertas, setOfertas] = useState(iniciales)
  return <Repartir necesidad={NECESIDAD} ofertas={ofertas} onCancelar={vi.fn()} onRepartida={onRepartida} onCambiarOfertas={setOfertas} />
}

function pintar({
  iniciales = OFERTAS,
  piezas = () => respuestaJson({ ofertas: agrupadas(OFERTAS), avisos: [] }),
  reparto = () => respuestaJson({ ...NECESIDAD, estado: 'repartida' }),
  mas = [],
} = {}) {
  const onRepartida = vi.fn()
  simularFetch([
    ['GET', '/api/peticionarios', () => respuestaJson([{ ...ANA, activo: true }])],
    ['POST', '/api/necesidades/7/reparto', reparto],
    ['POST', '/api/necesidades/7/piezas', piezas],
    ...mas,
  ])
  render(
    <main>
      <ConOfertas iniciales={iniciales} onRepartida={onRepartida} />
    </main>,
  )
  return onRepartida
}

const fila = (nombre) => screen.getByRole('rowheader', { name: new RegExp(`^${nombre}`) }).closest('tr')

describe('Repartir', () => {
  it('agrupa las líneas por pieza con la IA, marca la mejor y reparte', async () => {
    const onRepartida = pintar()
    await screen.findByRole('option', { name: 'Ana Prueba' })
    // La IA agrupa al abrir: «Útil Y» de los dos proveedores queda en la misma fila.
    await vi.waitFor(() => expect(within(fila('Útil Y')).getAllByRole('checkbox')).toHaveLength(2))
    expect(llamadas('POST', '/api/necesidades/7/piezas')).toHaveLength(1)
    const utilY = within(fila('Útil Y'))
    // Acme es más barata (verde) y FICMEC entrega antes; el texto va con el color.
    expect(utilY.getByText(/8,00/)).toHaveTextContent('Mejor')
    expect(utilY.getByText(/10,00/)).toHaveTextContent('Peor')
    expect(utilY.getByText(/entrega 20\.11\.2026/)).toHaveTextContent('Mejor')
    // Una línea sin fecha propia muestra la de su oferta.
    expect(utilY.getByText(/entrega 30\.11\.2026 \(la de la oferta\)/)).toHaveTextContent('Peor')
    // «Útil X» solo la oferta FICMEC: no se compara.
    expect(within(fila('Útil X')).queryByText(/Mejor|Peor/)).toBeNull()
    expect(screen.getByText(/Las ofertas sin líneas no se pueden repartir/)).toBeInTheDocument()
    expect(await problemasDeAccesibilidad()).toEqual([])

    fireEvent.click(screen.getByRole('checkbox', { name: 'Útil X (FICMEC)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre proveedores' }))
    expect(screen.getByRole('alert')).toHaveTextContent('al menos dos proveedores')

    fireEvent.click(screen.getByRole('checkbox', { name: 'Util Y (acero) (Acme)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' }))
    // «Repartida» no se deshace: se confirma, con el foco en «No».
    expect(screen.getByRole('button', { name: 'No' })).toHaveFocus()
    expect(screen.getByText(/Se crearán 2 necesidades/)).not.toHaveTextContent('Ojo')
    expect(await problemasDeAccesibilidad()).toEqual([])
    fireEvent.click(screen.getByRole('button', { name: 'Sí, repartir' }))
    await vi.waitFor(() => expect(onRepartida).toHaveBeenCalledWith(expect.objectContaining({ estado: 'repartida' })))
    expect(cuerpoDe('POST', '/api/necesidades/7/reparto')).toEqual({
      peticionario_id: 1,
      partes: [
        { oferta_id: 30, linea_ids: [1] },
        { oferta_id: 31, linea_ids: [3] },
      ],
    })
  })

  it('avisa si una pieza se marca en más de un proveedor', async () => {
    pintar()
    await vi.waitFor(() => expect(within(fila('Útil Y')).getAllByRole('checkbox')).toHaveLength(2))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Útil Y (FICMEC)' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Util Y (acero) (Acme)' }))
    expect(within(fila('Útil Y')).getByText('Marcada en más de un proveedor')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' }))
    expect(screen.getByText(/Se crearán 2 necesidades/)).toHaveTextContent('Ojo: «Útil Y» está marcada en más de un proveedor.')
  })

  // Dos piezas, cada una en las dos ofertas, ya agrupadas (no llama a la IA).
  const DOS_PIEZAS = [
    { ...OFERTAS[0], lineas: [linea(1, 'A1', { pieza: 'Útil A' }), linea(2, 'B1', { pieza: 'Útil B' })] },
    { ...OFERTAS[1], lineas: [linea(3, 'A2', { pieza: 'Útil A' }), linea(4, 'B2', { pieza: 'Útil B' })] },
  ]

  it('con varias piezas repetidas, la confirmación va en plural', async () => {
    pintar({ iniciales: DOS_PIEZAS })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    for (const nombre of ['A1 (FICMEC)', 'B1 (FICMEC)', 'A2 (Acme)', 'B2 (Acme)']) {
      fireEvent.click(screen.getByRole('checkbox', { name: nombre }))
    }
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' }))
    expect(screen.getByText(/Se crearán 2 necesidades/)).toHaveTextContent(
      'Ojo: «Útil A», «Útil B» están marcadas en más de un proveedor. Se crearán 2 necesidades',
    )
  })

  it('si cambia lo marcado mientras se confirma, la confirmación se cierra', async () => {
    pintar({ iniciales: DOS_PIEZAS })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    fireEvent.click(screen.getByRole('checkbox', { name: 'A1 (FICMEC)' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'B2 (Acme)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' }))
    expect(screen.getByRole('button', { name: 'Sí, repartir' })).toBeInTheDocument()
    fireEvent.click(screen.getByRole('checkbox', { name: 'B2 (Acme)' }))
    expect(screen.queryByRole('button', { name: 'Sí, repartir' })).not.toBeInTheDocument()
    expect(screen.queryByText(/Se crearán/)).not.toBeInTheDocument()
    expect(llamadas('POST', '/api/necesidades/7/reparto')).toHaveLength(0)
  })

  it('con una sola oferta con líneas no habla de la IA ni de los colores', async () => {
    pintar({ iniciales: [OFERTAS[0], OFERTAS[2]] })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    expect(screen.queryByText(/La IA agrupa/)).not.toBeInTheDocument()
    expect(llamadas('POST', '/api/necesidades/7/piezas')).toHaveLength(0)
  })

  it('con todo agrupado no llama a la IA; una línea se mueve de pieza con «Mover»', async () => {
    const corregida = { ...agrupadas(OFERTAS)[1] }
    corregida.lineas = [{ ...corregida.lineas[0], pieza: 'Util Y (acero) (Acme)' }]
    pintar({
      iniciales: agrupadas(OFERTAS),
      mas: [['PATCH', '/api/necesidades/7/ofertas/31/lineas/3', () => respuestaJson(corregida)]],
    })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    expect(llamadas('POST', '/api/necesidades/7/piezas')).toHaveLength(0)

    fireEvent.click(screen.getByRole('button', { name: 'Corregir la agrupación' }))
    expect(await problemasDeAccesibilidad()).toEqual([])
    const lista = screen.getByRole('combobox', { name: 'Pieza de «Util Y (acero)» (Acme)' })
    expect(lista).toHaveValue('Útil Y')
    // No se puede dejar «Sin agrupar»: la IA la volvería a agrupar.
    expect(within(lista).queryByRole('option', { name: 'Sin agrupar' })).toBeNull()
    const mover = screen.getByRole('button', { name: 'Mover «Util Y (acero)» (Acme)' })
    expect(mover).toBeDisabled()
    // Elegir en la lista no guarda (una flecha ya la cambia): se guarda con «Mover».
    fireEvent.change(lista, { target: { value: within(lista).getByRole('option', { name: 'Pieza aparte' }).value } })
    expect(llamadas('PATCH')).toHaveLength(0)
    fireEvent.click(mover)
    await screen.findByRole('rowheader', { name: /^Util Y \(acero\) \(Acme\)/ })
    expect(cuerpoDe('PATCH', '/api/necesidades/7/ofertas/31/lineas/3')).toEqual({ aparte: true })
    // El foco vuelve a la lista de la línea, que está en otra fila, y se anuncia adónde ha ido.
    expect(screen.getByRole('combobox', { name: 'Pieza de «Util Y (acero)» (Acme)' })).toHaveFocus()
    expect(screen.getAllByRole('status')[0]).toHaveTextContent('«Util Y (acero)» (Acme) está ahora en «Util Y (acero) (Acme)».')
    expect(screen.queryByRole('button', { name: 'Agrupar con la IA' })).toBeNull()
  })

  it('si la oferta cambia de líneas, lo marcado de las viejas no se reparte', async () => {
    const { rerender } = render(
      <Repartir necesidad={NECESIDAD} ofertas={agrupadas(OFERTAS)} onCancelar={vi.fn()} onRepartida={vi.fn()} onCambiarOfertas={vi.fn()} />,
    )
    simularFetch([['GET', '/api/peticionarios', () => respuestaJson([{ ...ANA, activo: true }])]])
    fireEvent.click(screen.getByRole('checkbox', { name: 'Útil X (FICMEC)' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Util Y (acero) (Acme)' }))
    expect(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' })).toBeInTheDocument()
    // Se guarda la oferta de Acme en «Revisar»: su línea tiene otro id.
    const rehechas = agrupadas(OFERTAS).map((o) => (o.id === 31 ? { ...o, lineas: [{ ...o.lineas[0], id: 99 }] } : o))
    rerender(<Repartir necesidad={NECESIDAD} ofertas={rehechas} onCancelar={vi.fn()} onRepartida={vi.fn()} onCambiarOfertas={vi.fn()} />)
    expect(screen.getByRole('button', { name: 'Repartir entre proveedores' })).toBeInTheDocument()
  })

  it('si falla la petición de agrupar, sale el error', async () => {
    pintar({ piezas: () => respuestaJson({ mensaje: 'Ya se están agrupando las líneas de esta necesidad.' }, 409) })
    expect(await screen.findByRole('alert')).toHaveTextContent('Ya se están agrupando las líneas de esta necesidad.')
  })

  it('si la IA falla, las líneas salen sin agrupar y se puede repetir', async () => {
    pintar({
      piezas: () => respuestaJson({ ofertas: OFERTAS, avisos: ['No se han podido agrupar las líneas por pieza con la IA.'] }),
    })
    expect(await screen.findByText('No se han podido agrupar las líneas por pieza con la IA.')).toBeInTheDocument()
    expect(screen.getAllByText('Sin agrupar')).toHaveLength(3)
    fireEvent.click(screen.getByRole('button', { name: 'Volver a intentarlo' }))
    await vi.waitFor(() => expect(llamadas('POST', '/api/necesidades/7/piezas')).toHaveLength(2))
  })

  it('si la API rechaza el reparto, dice por qué', async () => {
    pintar({
      iniciales: agrupadas(OFERTAS),
      reparto: () => respuestaJson({ mensaje: 'Revisa todas las ofertas antes de repartir.' }, 400),
    })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    fireEvent.click(screen.getByRole('checkbox', { name: 'Útil X (FICMEC)' }))
    fireEvent.click(screen.getByRole('checkbox', { name: 'Util Y (acero) (Acme)' }))
    fireEvent.click(screen.getByRole('button', { name: 'Repartir entre 2 proveedores' }))
    fireEvent.click(screen.getByRole('button', { name: 'Sí, repartir' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Revisa todas las ofertas antes de repartir.')
  })
})

describe('PistaProceso de una repartida', () => {
  it('dice que sigue en sus partes', () => {
    render(<PistaProceso estado="repartida" />)
    expect(screen.getByText('Repartida entre varios proveedores: sigue en sus partes')).toBeInTheDocument()
  })
})
