// Editar después de pedir ofertas sin volver atrás.
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import AmpliarSolicitud from './AmpliarSolicitud.jsx'
import EditarNecesidad from './EditarNecesidad.jsx'
import { cuerpoDe, llamadas, respuestaJson, simularFetch } from '../pruebas/api.js'

const ANA = { id: 1, nombre_completo: 'Ana Prueba' }
const NECESIDAD = {
  id: 7,
  codigo: '2026113001',
  estado: 'en_cotizacion',
  descripcion: '4 rodamientos.',
  peticionario: ANA,
  adjuntos: [{ id: 21, nombre_archivo: 'plano.pdf' }],
  proveedores_solicitados: [{ id: 2, nombre: 'Acme', email: 'a@acme.test' }],
  solicitudes_eml: [{ id: 30, nombre_archivo: '2026113001 solicitud de oferta.eml' }],
}
const peticionarios = ['GET', '/api/peticionarios', () => respuestaJson([{ ...ANA, email: 'ana@ej.test', activo: true }])]

describe('EditarNecesidad', () => {
  it('cambia la descripción diciendo quién, y avisa de que el título no cambia', async () => {
    simularFetch([
      peticionarios,
      ['PATCH', '/api/necesidades/7/descripcion', () => respuestaJson({ ...NECESIDAD, descripcion: '6 rodamientos.' })],
    ])
    const actualizada = vi.fn()
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={actualizada} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar la descripción' }))
    expect(screen.getByText(/El título y el proyecto ya no cambian/)).toBeInTheDocument()
    const campo = screen.getByLabelText('Nueva descripción')
    expect(campo).toHaveValue('4 rodamientos.')
    fireEvent.change(campo, { target: { value: '6 rodamientos.' } })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar la descripción' }))
    expect(await screen.findByText('Descripción cambiada.')).toBeInTheDocument()
    expect(cuerpoDe('PATCH', '/api/necesidades/7/descripcion')).toEqual({ descripcion: '6 rodamientos.', peticionario_id: 1 })
    expect(actualizada).toHaveBeenCalledWith(expect.objectContaining({ descripcion: '6 rodamientos.' }))
  })

  it('añade adjuntos con quién los añade', async () => {
    simularFetch([peticionarios, ['POST', '/api/necesidades/7/adjuntos', () => respuestaJson([{ id: 22 }], 201)]])
    const actualizada = vi.fn()
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={actualizada} />)
    fireEvent.click(screen.getByRole('button', { name: 'Añadir adjuntos' }))
    await screen.findByRole('option', { name: 'Ana Prueba' })
    const archivo = new File(['x'], 'plano v2.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText('Elige los archivos'), { target: { files: [archivo] } })
    expect(await screen.findByText('Adjunto añadido.')).toBeInTheDocument()
    const formulario = llamadas('POST', '/api/necesidades/7/adjuntos')[0][1].body
    expect(formulario.get('peticionario_id')).toBe('1')
    expect(formulario.get('adjuntos').name).toBe('plano v2.pdf')
    expect(actualizada).toHaveBeenCalled()
  })
  it('al guardar o cancelar, el foco vuelve a «Cambiar la descripción»', async () => {
    simularFetch([
      peticionarios,
      ['PATCH', '/api/necesidades/7/descripcion', () => respuestaJson({ ...NECESIDAD, descripcion: '6 rodamientos.' })],
    ])
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar la descripción' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.getByRole('button', { name: 'Cambiar la descripción' })).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar la descripción' }))
    fireEvent.change(screen.getByLabelText('Nueva descripción'), { target: { value: '6 rodamientos.' } })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar la descripción' }))
    await screen.findByText('Descripción cambiada.')
    expect(screen.getByRole('button', { name: 'Cambiar la descripción' })).toHaveFocus()
  })

  it('al cancelar «Añadir adjuntos», el foco vuelve a su botón', () => {
    simularFetch([peticionarios])
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Añadir adjuntos' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.getByRole('button', { name: 'Añadir adjuntos' })).toHaveFocus()
  })

  it('al abrir cada panel, el foco va a su primer campo', () => {
    simularFetch([peticionarios])
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar la descripción' }))
    expect(screen.getByLabelText('Nueva descripción')).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    fireEvent.click(screen.getByRole('button', { name: 'Añadir adjuntos' }))
    expect(screen.getByRole('button', { name: 'Elige los archivos: elegir archivos' })).toHaveFocus()
  })

  it('el error de la descripción sale en su campo, también el de la API', async () => {
    simularFetch([
      peticionarios,
      [
        'PATCH',
        '/api/necesidades/7/descripcion',
        () => respuestaJson({ error: 'datos_no_validos', mensaje: 'La descripción no ha cambiado.', detalles: { campo: 'descripcion' } }, 400),
      ],
    ])
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Cambiar la descripción' }))
    const campo = screen.getByLabelText('Nueva descripción')
    fireEvent.change(campo, { target: { value: ' ' } })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar la descripción' }))
    expect(campo).toHaveAttribute('aria-invalid', 'true')
    expect(campo).toHaveAccessibleDescription('La descripción es obligatoria.')
    expect(campo).toHaveFocus()
    fireEvent.change(campo, { target: { value: '4 rodamientos.' } })
    await screen.findByRole('option', { name: 'Ana Prueba' })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar la descripción' }))
    await waitFor(() => expect(campo).toHaveAccessibleDescription('La descripción no ha cambiado.'))
    expect(campo).toHaveFocus()
  })

  it('si los adjuntos se guardan pero falla la recarga, lo dice y no deja repetir la subida', async () => {
    simularFetch([peticionarios, ['POST', '/api/necesidades/7/adjuntos', () => respuestaJson([{ id: 22 }], 201)]])
    const actualizada = vi.fn().mockRejectedValue(new Error('Failed to fetch'))
    render(<EditarNecesidad necesidad={NECESIDAD} onActualizada={actualizada} />)
    fireEvent.click(screen.getByRole('button', { name: 'Añadir adjuntos' }))
    await screen.findByRole('option', { name: 'Ana Prueba' })
    const archivo = new File(['x'], 'plano v2.pdf', { type: 'application/pdf' })
    fireEvent.change(screen.getByLabelText('Elige los archivos'), { target: { files: [archivo] } })
    expect(await screen.findByRole('alert')).toHaveTextContent('Adjunto añadido, pero no se ha podido recargar la página: recárgala.')
    expect(screen.queryByLabelText('Elige los archivos')).not.toBeInTheDocument()
    expect(llamadas('POST', '/api/necesidades/7/adjuntos')).toHaveLength(1)
  })
})

describe('AmpliarSolicitud', () => {
  it('pide oferta solo a proveedores nuevos y descarga su .eml', async () => {
    const nueva = {
      ...NECESIDAD,
      solicitudes_eml: [...NECESIDAD.solicitudes_eml, { id: 31, nombre_archivo: '2026113001 solicitud de oferta (2).eml' }],
    }
    simularFetch([
      peticionarios,
      [
        'GET',
        '/api/proveedores',
        () =>
          respuestaJson([
            { id: 2, nombre: 'Acme', email: 'a@acme.test', etiquetas: [] },
            { id: 3, nombre: 'Beta', email: 'b@beta.test', etiquetas: [] },
          ]),
      ],
      ['POST', '/api/necesidades/7/solicitud/ampliacion/borrador', () => respuestaJson({ asunto: 'A', cuerpo: 'Hola', idioma: 'es', avisos: [] })],
      ['POST', '/api/necesidades/7/solicitud/ampliacion', () => respuestaJson(nueva)],
    ])
    const abrir = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => {})
    const actualizada = vi.fn()
    render(<AmpliarSolicitud necesidad={NECESIDAD} onActualizada={actualizada} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' }))
    // A Acme ya se le pidió: no sale.
    const beta = await screen.findByRole('checkbox', { name: /Beta/ })
    expect(screen.queryByRole('checkbox', { name: /Acme/ })).not.toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Preparar correo' }))
    expect(await screen.findByText('Elige al menos un proveedor.')).toBeInTheDocument()
    fireEvent.click(beta)
    fireEvent.click(screen.getByRole('button', { name: 'Preparar correo' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Generar la petición' }))
    expect(await screen.findByText(/Petición generada/)).toBeInTheDocument()
    expect(cuerpoDe('POST', '/api/necesidades/7/solicitud/ampliacion')).toEqual({
      peticionario_id: 1,
      proveedor_ids: [3],
      adjunto_ids: [21],
      cuerpo: 'Hola',
    })
    expect(abrir).toHaveBeenCalled()
    expect(actualizada).toHaveBeenCalledWith(nueva)
  })

  it('no se puede cancelar mientras se prepara el correo, y al cancelar el foco vuelve', async () => {
    let resolver
    simularFetch([
      peticionarios,
      ['GET', '/api/proveedores', () => respuestaJson([{ id: 3, nombre: 'Beta', email: 'b@beta.test', etiquetas: [] }])],
      ['POST', '/api/necesidades/7/solicitud/ampliacion/borrador', () => new Promise((r) => (resolver = r))],
    ])
    render(<AmpliarSolicitud necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' }))
    fireEvent.click(await screen.findByRole('checkbox', { name: /Beta/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Preparar correo' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Cancelar' })).toBeDisabled())
    resolver(respuestaJson({ asunto: 'A', cuerpo: 'Hola', idioma: 'es', avisos: [] }))
    await screen.findByRole('button', { name: 'Generar la petición' })
    fireEvent.click(screen.getByRole('button', { name: 'Volver a elegir' }))
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' })).toHaveFocus()
  })
  it('al abrir, el foco va al título; con «Volver a elegir», a «Preparar correo»', async () => {
    simularFetch([
      peticionarios,
      ['GET', '/api/proveedores', () => respuestaJson([{ id: 3, nombre: 'Beta', email: 'b@beta.test', etiquetas: [] }])],
      ['POST', '/api/necesidades/7/solicitud/ampliacion/borrador', () => respuestaJson({ asunto: 'A', cuerpo: 'Hola', idioma: 'es', avisos: [] })],
    ])
    render(<AmpliarSolicitud necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' }))
    expect(screen.getByRole('heading', { name: 'Pedir oferta a más proveedores' })).toHaveFocus()
    expect(screen.getByText('Cargando proveedores…')).toBeInTheDocument()
    fireEvent.click(await screen.findByRole('checkbox', { name: /Beta/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Preparar correo' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Volver a elegir' }))
    expect(screen.getByRole('button', { name: 'Preparar correo' })).toHaveFocus()
  })

  it('si ya se pidió a todos, lo dice', async () => {
    simularFetch([peticionarios, ['GET', '/api/proveedores', () => respuestaJson([{ id: 2, nombre: 'Acme', email: 'a@acme.test', etiquetas: [] }])]])
    render(<AmpliarSolicitud necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' }))
    expect(await screen.findByText(/Ya se ha pedido oferta a todos los proveedores activos/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Preparar correo' })).toBeDisabled()
  })

  it('con un 400 en los proveedores vuelve a elegir con la lista recargada y el error junto a ella', async () => {
    simularFetch([
      peticionarios,
      ['GET', '/api/proveedores', () => respuestaJson([{ id: 3, nombre: 'Beta', email: 'b@beta.test', etiquetas: [] }])],
      ['POST', '/api/necesidades/7/solicitud/ampliacion/borrador', () => respuestaJson({ asunto: 'A', cuerpo: 'Hola', idioma: 'es', avisos: [] })],
      [
        'POST',
        '/api/necesidades/7/solicitud/ampliacion',
        () => respuestaJson({ error: 'datos_no_validos', mensaje: 'Beta está dado de baja.', detalles: { campo: 'proveedor_ids' } }, 400),
      ],
    ])
    render(<AmpliarSolicitud necesidad={NECESIDAD} onActualizada={vi.fn()} />)
    fireEvent.click(screen.getByRole('button', { name: 'Pedir oferta a más proveedores' }))
    fireEvent.click(await screen.findByRole('checkbox', { name: /Beta/ }))
    fireEvent.click(screen.getByRole('button', { name: 'Preparar correo' }))
    fireEvent.click(await screen.findByRole('button', { name: 'Generar la petición' }))
    expect(await screen.findByText('Beta está dado de baja.')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Proveedores nuevos (irán en copia oculta)' })).toHaveAccessibleDescription('Beta está dado de baja.')
    expect(screen.getByRole('button', { name: 'Preparar correo' })).toBeInTheDocument()
    await waitFor(() => expect(llamadas('GET', '/api/proveedores')).toHaveLength(2))
    expect(screen.getByRole('checkbox', { name: /Beta/ })).toBeEnabled()
  })
})
