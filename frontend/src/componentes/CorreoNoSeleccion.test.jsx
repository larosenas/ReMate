// CU-005 — Correo a los proveedores no elegidos, desde el resumen de ofertas del
// paso 3 (la API se simula con fetch).
import { fireEvent, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { descargar } from '../api/descargar.js'
import { llamada, llamadas, respuestaJson, simularFetch } from '../pruebas/api.js'
import { problemasDeAccesibilidad } from '../pruebas/accesibilidad.js'
import ResumenOfertas from './ResumenOfertas.jsx'

vi.mock('../api/descargar.js', () => ({ descargar: vi.fn() }))

const oferta = (id, nombre) => ({
  id,
  proveedor: { id, nombre },
  numero_oferta: null,
  importe_sin_iva: '100.00',
  moneda: 'EUR',
  fecha_entrega_estimada: '2026-12-01',
  lineas: [],
  condiciones_pago: null,
})
const OFERTAS = [oferta(1, 'FICMEC'), oferta(2, 'Acme')]
const NECESIDAD = { id: 7, estado: 'pendiente_solicitud_sap', oferta_adjudicada_id: 1 }
const RUTA = '/api/necesidades/7/ofertas/2/no-seleccion'
const BORRADOR = {
  para: 'ventas@acme.test',
  asunto: '2026112601 | Línea 3 | Rodamientos',
  cuerpo: 'Buenos días:\n\nSu fecha de entrega era 15 días más tarde que la de la seleccionada.\n',
  motivos: ['Su fecha de entrega era 15 días más tarde que la de la seleccionada.'],
  avisos: ['No se ha podido usar la IA: se han puesto los motivos tal cual.'],
  con_ia: false,
}

function eml() {
  return Promise.resolve(
    new Response('Subject: x\r\n\r\nHola', {
      status: 200,
      headers: { 'Content-Disposition': "attachment; filename*=UTF-8''2026112601%20no%20seleccionada%20Acme.eml" },
    }),
  )
}

function pintar(necesidad = NECESIDAD) {
  render(
    <main>
      <ResumenOfertas necesidad={necesidad} />
    </main>,
  )
}

describe('Correo de no selección', () => {
  beforeEach(() => {
    URL.createObjectURL = vi.fn(() => 'blob:eml')
    URL.revokeObjectURL = vi.fn()
  })
  afterEach(() => vi.clearAllMocks())

  it('solo se ofrece para las ofertas no elegidas, se revisa y se descarga', async () => {
    simularFetch([
      ['GET', '/api/necesidades/7/ofertas', () => respuestaJson(OFERTAS)],
      ['POST', `${RUTA}/borrador`, () => respuestaJson(BORRADOR)],
      ['POST', RUTA, eml],
    ])
    pintar()
    const elegida = (await screen.findByText('FICMEC')).closest('tr')
    expect(within(elegida).queryByRole('button')).not.toBeInTheDocument()
    const acme = screen.getByText('Acme').closest('tr')
    fireEvent.click(within(acme).getByRole('button', { name: 'Correo de no selección' }))

    const cuerpo = await screen.findByLabelText(/Cuerpo del correo/)
    expect(cuerpo).toHaveValue(BORRADOR.cuerpo)
    expect(screen.getByText(BORRADOR.avisos[0])).toBeInTheDocument()
    expect(await problemasDeAccesibilidad()).toEqual([])
    fireEvent.change(cuerpo, { target: { value: 'Texto revisado' } })
    fireEvent.click(screen.getByRole('button', { name: 'Descargar el .eml' }))

    expect(await screen.findByText(/Correo descargado/)).toBeInTheDocument()
    expect(JSON.parse(llamada('POST', RUTA)[1].body)).toEqual({ cuerpo: 'Texto revisado' })
    expect(descargar).toHaveBeenCalledWith('blob:eml', '2026112601 no seleccionada Acme.eml')

    fireEvent.click(screen.getByRole('button', { name: 'Cerrar' }))
    expect(screen.queryByLabelText(/Cuerpo del correo/)).not.toBeInTheDocument()
    expect(within(acme).getByRole('button', { name: 'Correo de no selección' })).toBeInTheDocument()
  })

  it('con la pestaña «Inglés» se descarga el correo en inglés', async () => {
    const ingles = { ...BORRADOR, idioma: 'en', cuerpo: 'Good morning,\n\nYour delivery date was 15 days later.\n', avisos: [] }
    simularFetch([
      ['GET', '/api/necesidades/7/ofertas', () => respuestaJson(OFERTAS)],
      ['POST', `${RUTA}/borrador`, () => respuestaJson({ ...BORRADOR, idioma: 'es' })],
      ['POST', `${RUTA}/borrador?idioma=en`, () => respuestaJson(ingles)],
      ['POST', RUTA, eml],
    ])
    pintar()
    fireEvent.click(within((await screen.findByText('Acme')).closest('tr')).getByRole('button', { name: 'Correo de no selección' }))
    expect(await screen.findByLabelText(/Cuerpo del correo/)).toHaveValue(BORRADOR.cuerpo)
    fireEvent.click(screen.getByRole('tab', { name: 'Inglés' }))
    expect(await screen.findByDisplayValue(/Good morning/)).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Descargar el .eml' }))
    expect(await screen.findByText(/Correo descargado/)).toBeInTheDocument()
    expect(JSON.parse(llamada('POST', RUTA)[1].body)).toEqual({ cuerpo: ingles.cuerpo })
  })

  it('con la necesidad cancelada no se ofrece', async () => {
    simularFetch([['GET', '/api/necesidades/7/ofertas', () => respuestaJson(OFERTAS)]])
    pintar({ ...NECESIDAD, estado: 'cancelada' })
    expect(await screen.findByText('Acme')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Correo de no selección' })).not.toBeInTheDocument()
    expect(llamadas('POST')).toHaveLength(0)
  })
})
