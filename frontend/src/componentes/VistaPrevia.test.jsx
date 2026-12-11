// Vista previa de los archivos de una oferta (la API se simula).
import { render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { respuestaJson, simularFetch } from '../pruebas/api.js'
import { problemasDeAccesibilidad } from '../pruebas/accesibilidad.js'
import VistaPrevia from './VistaPrevia.jsx'

const RUTA = '/api/necesidades/7/adjuntos/40'

function pintar(nombre, vista) {
  simularFetch([['GET', `${RUTA}/vista`, () => (vista instanceof Promise ? vista : respuestaJson(vista))]])
  render(
    <main>
      <VistaPrevia necesidadId={7} archivo={{ id: 40, nombre_archivo: nombre }} onCerrar={vi.fn()} />
    </main>,
  )
}

describe('VistaPrevia', () => {
  it('un Excel, en una tabla por hoja', async () => {
    pintar('precios.xlsx', {
      tipo: 'tabla',
      hojas: [{ nombre: 'Oferta', filas: [['Descripción', 'Precio'], ['Rodamiento 6204', '12.5']], mas_filas: true }],
      mas_hojas: false,
    })
    expect(await screen.findByRole('table', { name: 'Hoja «Oferta»' })).toBeInTheDocument()
    expect(screen.getByRole('cell', { name: 'Rodamiento 6204' })).toBeInTheDocument()
    expect(screen.getByText(/solo se ven las primeras/)).toBeInTheDocument()
    expect(screen.getByText(/sin el formato original/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Descargar' })).toHaveAttribute('href', RUTA)
    expect(await problemasDeAccesibilidad()).toEqual([])
  })

  it('un Word, en texto, y avisa si es muy largo', async () => {
    pintar('oferta.docx', { tipo: 'texto', texto: 'Oferta OF-77', recortado: true })
    expect(await screen.findByText('Oferta OF-77')).toBeInTheDocument()
    expect(screen.getByText(/solo se ve el principio/)).toBeInTheDocument()
  })

  it('una imagen, tal cual', async () => {
    pintar('foto.jpg', { tipo: 'imagen' })
    expect(await screen.findByRole('img', { name: 'foto.jpg' })).toHaveAttribute('src', `${RUTA}?abrir=true`)
  })

  it('lo que no se puede ver se descarga, con el motivo', async () => {
    pintar('plano.step', { tipo: 'no_disponible', motivo: 'Este tipo de archivo no se puede ver en ReMate: descárgalo.' })
    expect(await screen.findByText(/no se puede ver en ReMate/)).toBeInTheDocument()
    expect(screen.queryByText(/sin el formato original/)).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Descargar' })).toBeInTheDocument()
  })

  it('si falla, lo dice', async () => {
    pintar('oferta.eml', respuestaJson({ mensaje: 'El archivo se eliminó por antigüedad.' }, 410))
    expect(await screen.findByRole('alert')).toHaveTextContent('El archivo se eliminó por antigüedad.')
  })
})
