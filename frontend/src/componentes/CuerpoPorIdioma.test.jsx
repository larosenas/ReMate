// Pestañas «Español | Inglés» del cuerpo de los correos a proveedores.
import { act, fireEvent, render, screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { problemasDeAccesibilidad } from '../pruebas/accesibilidad.js'
import CuerpoPorIdioma from './CuerpoPorIdioma.jsx'

const ES = { cuerpo: 'Buenos días:\n\nLes solicitamos oferta.', idioma: 'es' }
const EN = { cuerpo: 'Good morning,\n\nWe would like to request a quotation.', idioma: 'en', avisos: [] }

function pintar({ inicial = ES, preparar = vi.fn(() => Promise.resolve(EN)) } = {}) {
  const onCambio = vi.fn()
  render(
    <main>
      <CuerpoPorIdioma inicial={inicial} preparar={preparar} onCambio={onCambio} etiqueta="Cuerpo del correo" />
    </main>,
  )
  return { preparar, onCambio, cuerpo: () => screen.getByLabelText('Cuerpo del correo') }
}

const pestana = (nombre) => screen.getByRole('tab', { name: nombre })

describe('CuerpoPorIdioma', () => {
  it('empieza en el idioma del borrador y prepara el inglés solo al abrir su pestaña', async () => {
    const { preparar, onCambio, cuerpo } = pintar()
    expect(pestana('Español')).toHaveAttribute('aria-selected', 'true')
    expect(cuerpo()).toHaveValue(ES.cuerpo)
    expect(preparar).not.toHaveBeenCalled()
    expect(await problemasDeAccesibilidad()).toEqual([])

    fireEvent.click(pestana('Inglés'))
    expect(screen.getByRole('status')).toHaveTextContent('Preparando el correo en inglés…')
    expect(await screen.findByDisplayValue(/Good morning/)).toBeInTheDocument()
    expect(preparar).toHaveBeenCalledWith('en')
    expect(pestana('Inglés')).toHaveAttribute('aria-selected', 'true')
    expect(onCambio).toHaveBeenLastCalledWith({ cuerpo: EN.cuerpo, idioma: 'en', editado: false })
    expect(await problemasDeAccesibilidad()).toEqual([])
  })

  it('cada pestaña guarda lo que se edita en ella y no se vuelve a pedir', async () => {
    const { preparar, onCambio, cuerpo } = pintar()
    fireEvent.change(cuerpo(), { target: { value: 'Español revisado' } })
    expect(onCambio).toHaveBeenLastCalledWith({ cuerpo: 'Español revisado', idioma: 'es', editado: true })
    fireEvent.click(pestana('Inglés'))
    await screen.findByDisplayValue(/Good morning/)
    fireEvent.change(cuerpo(), { target: { value: 'English, reviewed' } })
    fireEvent.click(pestana('Español'))
    expect(cuerpo()).toHaveValue('Español revisado')
    expect(onCambio).toHaveBeenLastCalledWith({ cuerpo: 'Español revisado', idioma: 'es', editado: true })
    fireEvent.click(pestana('Inglés'))
    expect(cuerpo()).toHaveValue('English, reviewed')
    expect(preparar).toHaveBeenCalledTimes(1)
  })

  it('si el proveedor escribe en otro idioma, empieza en inglés y el español se pide aparte', async () => {
    const preparar = vi.fn(() => Promise.resolve({ ...ES, avisos: ['Revisa la lista.'] }))
    const { cuerpo } = pintar({ inicial: EN, preparar })
    expect(pestana('Inglés')).toHaveAttribute('aria-selected', 'true')
    expect(cuerpo()).toHaveValue(EN.cuerpo)
    fireEvent.click(pestana('Español'))
    expect(await screen.findByDisplayValue(/Buenos días/)).toBeInTheDocument()
    expect(preparar).toHaveBeenCalledWith('es')
    // Los avisos de la versión pedida se ven en su pestaña.
    expect(screen.getByText('Revisa la lista.')).toBeInTheDocument()
  })

  it('avisa si sin la IA llega en español aunque se pidiera en inglés, y deja volver a intentarlo', async () => {
    const preparar = vi.fn().mockResolvedValueOnce({ ...ES, cuerpo: 'Buenos días (sin IA)' }).mockResolvedValueOnce(EN)
    pintar({ preparar })
    fireEvent.click(pestana('Inglés'))
    expect(await screen.findByText(/Sin la IA no se ha podido preparar en inglés: va en español/)).toBeInTheDocument()
    expect(screen.getByLabelText('Cuerpo del correo')).toHaveValue('Buenos días (sin IA)')
    fireEvent.click(screen.getByRole('button', { name: 'vuelve a intentarlo' }))
    expect(await screen.findByDisplayValue(/Good morning/)).toBeInTheDocument()
    expect(preparar).toHaveBeenCalledTimes(2)
    expect(screen.queryByText(/Sin la IA no se ha podido preparar/)).not.toBeInTheDocument()
  })

  it('si falla, se queda en la pestaña que estaba y lo dice', async () => {
    const { onCambio, cuerpo } = pintar({ preparar: () => Promise.reject(new Error('La IA no responde.')) })
    fireEvent.click(pestana('Inglés'))
    expect(await screen.findByRole('alert')).toHaveTextContent('No se ha podido preparar el correo en inglés: La IA no responde.')
    expect(pestana('Español')).toHaveAttribute('aria-selected', 'true')
    expect(cuerpo()).toHaveValue(ES.cuerpo)
    expect(onCambio).not.toHaveBeenCalled()
  })

  it('si se cierra mientras llega la otra versión, no avisa al padre', async () => {
    let terminar
    const onCargando = vi.fn()
    const onCambio = vi.fn()
    const { unmount } = render(
      <CuerpoPorIdioma inicial={ES} preparar={() => new Promise((resolver) => (terminar = resolver))} onCambio={onCambio} onCargando={onCargando} etiqueta="Cuerpo del correo" />,
    )
    fireEvent.click(pestana('Inglés'))
    expect(onCargando).toHaveBeenLastCalledWith(true)
    unmount()
    await act(async () => terminar(EN))
    expect(onCambio).not.toHaveBeenCalled()
  })

  it('los avisos de cada versión se ven solo en su pestaña', async () => {
    pintar({ inicial: { ...ES, avisos: ['El proveedor escribe en otro idioma.'] } })
    expect(screen.getByText('El proveedor escribe en otro idioma.')).toBeInTheDocument()
    fireEvent.click(pestana('Inglés'))
    await screen.findByDisplayValue(/Good morning/)
    expect(screen.queryByText('El proveedor escribe en otro idioma.')).not.toBeInTheDocument()
  })

  it('mientras se prepara no se edita, para no perder lo escrito', async () => {
    let terminar
    const { cuerpo } = pintar({ preparar: () => new Promise((resolver) => (terminar = resolver)) })
    fireEvent.click(pestana('Inglés'))
    expect(cuerpo()).toHaveAttribute('readonly')
    await act(async () => terminar(EN))
    expect(cuerpo()).not.toHaveAttribute('readonly')
  })

  it('con las flechas se pasa a la otra pestaña', async () => {
    const { preparar } = pintar()
    fireEvent.keyDown(pestana('Español'), { key: 'ArrowRight' })
    expect(await screen.findByDisplayValue(/Good morning/)).toBeInTheDocument()
    // El foco pasa a la pestaña cuando ya está abierta.
    await vi.waitFor(() => expect(pestana('Inglés')).toHaveFocus())
    expect(preparar).toHaveBeenCalledWith('en')
    expect(pestana('Inglés')).toHaveAttribute('tabindex', '0')
    expect(pestana('Español')).toHaveAttribute('tabindex', '-1')
  })
})
