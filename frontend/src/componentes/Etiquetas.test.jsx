// Etiquetas de proveedores en «Listas» y al pedir ofertas.
import { fireEvent, render, screen, waitFor, within } from '@testing-library/react'
import { useState } from 'react'
import { describe, expect, it } from 'vitest'
import EditorEtiquetas from './EditorEtiquetas.jsx'
import ElegirProveedores from './ElegirProveedores.jsx'
import GestionEtiquetas from './GestionEtiquetas.jsx'
import { COLORES_ETIQUETA, claseColorSinAro } from '../etiquetas.js'
import TablaLista from './TablaLista.jsx'
import { cuerpoDe, llamadas, respuestaJson, simularFetch } from '../pruebas/api.js'

function Editor({ inicial = [], sugerencias = [] }) {
  const [etiquetas, setEtiquetas] = useState(inicial.map((nombre) => ({ id: null, nombre })))
  return (
    <>
      <EditorEtiquetas etiquetas={etiquetas} sugerencias={sugerencias} onCambio={setEtiquetas} />
      <output>{etiquetas.map((e) => e.nombre).join('|')}</output>
    </>
  )
}

const valor = () => screen.getByRole('status').textContent

describe('EditorEtiquetas', () => {
  it('añade con Intro o coma, sin repetir, y usa el nombre de una que ya existe', () => {
    render(<Editor sugerencias={[{ id: 5, nombre: 'Estampación', color: 'verde' }]} />)
    const campo = screen.getByLabelText('Etiquetas')
    fireEvent.change(campo, { target: { value: '  Mecanizado ' } })
    fireEvent.keyDown(campo, { key: 'Enter' })
    fireEvent.change(campo, { target: { value: 'MECANIZADO' } })
    fireEvent.keyDown(campo, { key: ',' })
    fireEvent.change(campo, { target: { value: 'estampacion' } })
    fireEvent.click(screen.getByRole('button', { name: 'Añadir' }))
    expect(valor()).toBe('Mecanizado|Estampación')
    expect(campo).toHaveValue('')
  })

  it('al pegar «A, B» añade las dos, y «ß» es «ss» como en el backend', () => {
    render(<Editor sugerencias={[{ id: 5, nombre: 'Schweißen', color: 'gris' }]} />)
    const campo = screen.getByLabelText('Etiquetas')
    fireEvent.change(campo, { target: { value: 'Mecanizado, Soldadura, Pint' } })
    expect(valor()).toBe('Mecanizado|Soldadura')
    expect(campo).toHaveValue(' Pint')
    fireEvent.change(campo, { target: { value: 'schweissen' } })
    fireEvent.keyDown(campo, { key: 'Enter' })
    expect(valor()).toBe('Mecanizado|Soldadura|Schweißen')
  })

  it('quita una etiqueta y no deja pasar de 20', () => {
    render(<Editor inicial={Array.from({ length: 20 }, (_, n) => `E${n}`)} />)
    fireEvent.click(screen.getByRole('button', { name: 'Quitar la etiqueta E3' }))
    const campo = screen.getByLabelText('Etiquetas')
    for (const nueva of ['Nueva', 'Otra']) {
      fireEvent.change(campo, { target: { value: nueva } })
      fireEvent.keyDown(campo, { key: 'Enter' })
    }
    expect(valor().split('|')).toHaveLength(20)
    expect(valor()).toContain('Nueva')
    expect(screen.getByRole('alert')).toHaveTextContent('como mucho 20 etiquetas')
  })
})

const MEC = { id: 1, nombre: 'Mecanizado', color: 'azul' }
const SOL = { id: 2, nombre: 'Soldadura', color: 'naranja' }
const UTI = { id: 3, nombre: 'Utillajes', color: 'verde' }
const PROVEEDORES = [
  { id: 1, nombre: 'Acme', email: 'a@acme.example', etiquetas: [MEC] },
  { id: 2, nombre: 'Beta', email: 'b@beta.example', etiquetas: [SOL] },
  { id: 3, nombre: 'Gamma', email: 'g@gamma.example', etiquetas: [MEC, UTI] },
  { id: 4, nombre: 'Delta', email: 'd@delta.example', etiquetas: [] },
]

function Elegir() {
  const [elegidos, setElegidos] = useState([2])
  return (
    <ElegirProveedores
      proveedores={PROVEEDORES}
      elegidos={elegidos}
      onAlternar={(id) => setElegidos(elegidos.includes(id) ? elegidos.filter((x) => x !== id) : [...elegidos, id])}
    />
  )
}

const visibles = () => screen.getAllByRole('checkbox').map((c) => c.closest('label').textContent.split(' (')[0])


describe('ElegirProveedores', () => {
  it('filtra por etiquetas (alguna de las marcadas) y por nombre, sin perder los elegidos', () => {
    render(<Elegir />)
    expect(visibles()).toEqual(['Acme', 'Beta', 'Gamma', 'Delta'])
    const mecanizado = screen.getByRole('button', { name: 'Mecanizado' })
    fireEvent.click(mecanizado)
    expect(mecanizado).toHaveAttribute('aria-pressed', 'true')
    expect(visibles()).toEqual(['Acme', 'Gamma'])
    fireEvent.click(screen.getByRole('button', { name: 'Utillajes' }))
    expect(visibles()).toEqual(['Acme', 'Gamma'])
    fireEvent.click(screen.getByRole('checkbox', { name: /Gamma/ }))
    // Beta, elegido antes, sigue elegido aunque no se vea.
    expect(screen.getByText(/Elegidos \(2\):/).parentElement).toHaveTextContent('Beta, Gamma')
    expect(screen.getByText(/2 de 4 proveedores/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'Quitar filtros' }))
    fireEvent.change(screen.getByLabelText('Buscar proveedor'), { target: { value: 'DELTA' } })
    expect(visibles()).toEqual(['Delta'])
    fireEvent.change(screen.getByLabelText('Buscar proveedor'), { target: { value: 'nadie' } })
    expect(screen.getByText('Ningún proveedor con este filtro.')).toBeInTheDocument()
  })

  it('con el borrador preparado no filtra (el filtro ya no se ve)', () => {
    const { rerender } = render(<ElegirProveedores proveedores={PROVEEDORES} elegidos={[2]} onAlternar={() => {}} />)
    fireEvent.click(screen.getByRole('button', { name: 'Mecanizado' }))
    expect(visibles()).toEqual(['Acme', 'Gamma'])
    rerender(<ElegirProveedores proveedores={PROVEEDORES} elegidos={[2]} onAlternar={() => {}} deshabilitado />)
    expect(visibles()).toEqual(['Acme', 'Beta', 'Gamma', 'Delta'])
  })
})

describe('GestionEtiquetas', () => {
  it('renombra y borra una etiqueta, con su confirmación', async () => {
    let lista = [
      { id: 1, nombre: 'Mecanisado', color: 'azul', proveedores: 2 },
      { id: 2, nombre: 'Soldadura', color: 'naranja', proveedores: 1 },
    ]
    simularFetch([
      ['GET', '/api/etiquetas', () => respuestaJson(lista)],
      [
        'PATCH',
        '/api/etiquetas/1',
        () => {
          const cambios = JSON.parse(llamadas('PATCH', '/api/etiquetas/1').at(-1)[1].body)
          lista = [{ ...lista[0], ...cambios }, lista[1]]
          return respuestaJson(lista[0])
        },
      ],
      [
        'DELETE',
        '/api/etiquetas/2',
        () => {
          lista = lista.slice(0, 1)
          return respuestaJson(null, 204)
        },
      ],
    ])
    render(<GestionEtiquetas />)
    fireEvent.click(await screen.findByRole('button', { name: 'Renombrar Mecanisado' }))
    const campo = screen.getByLabelText('Nuevo nombre de la etiqueta Mecanisado')
    fireEvent.change(campo, { target: { value: 'Mecanizado' } })
    fireEvent.keyDown(campo, { key: 'Enter' })
    expect(await screen.findByText('Etiqueta renombrada a «Mecanizado».')).toBeInTheDocument()
    expect(cuerpoDe('PATCH', '/api/etiquetas/1')).toEqual({ nombre: 'Mecanizado' })
    // El foco no se pierde: vuelve a «Renombrar», ya con el nombre nuevo.
    await waitFor(() => expect(screen.getByRole('button', { name: 'Renombrar Mecanizado' })).toHaveFocus())

    // El color se elige de la paleta.
    fireEvent.click(await screen.findByRole('button', { name: 'Color de Mecanizado' }))
    const colores = screen.getByRole('group', { name: 'Color de Mecanizado' })
    expect(within(colores).getByRole('button', { name: 'Azul' })).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(within(colores).getByRole('button', { name: 'Violeta' }))
    expect(await screen.findByText('«Mecanizado» ahora es violeta.')).toBeInTheDocument()
    expect(llamadas('PATCH', '/api/etiquetas/1').at(-1)[1].body).toBe(JSON.stringify({ color: 'violeta' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Color de Mecanizado' })).toHaveFocus())

    // Intro con el nombre vacío no envía nada.
    fireEvent.click(await screen.findByRole('button', { name: 'Renombrar Mecanizado' }))
    const otro = screen.getByLabelText('Nuevo nombre de la etiqueta Mecanizado')
    fireEvent.change(otro, { target: { value: '   ' } })
    fireEvent.keyDown(otro, { key: 'Enter' })
    expect(llamadas('PATCH', '/api/etiquetas/1')).toHaveLength(2)
    fireEvent.click(screen.getByRole('button', { name: 'Cancelar' }))
    expect(screen.getByRole('button', { name: 'Renombrar Mecanizado' })).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: 'Renombrar Mecanizado' }))
    fireEvent.keyDown(screen.getByLabelText('Nuevo nombre de la etiqueta Mecanizado'), { key: 'Escape' })
    expect(screen.getByRole('button', { name: 'Renombrar Mecanizado' })).toHaveFocus()

    // Al preguntar, el foco va a «No»; y «No» lo deja en su «Borrar».
    fireEvent.click(await screen.findByRole('button', { name: 'Borrar Soldadura' }))
    expect(screen.getByRole('button', { name: 'No' })).toHaveFocus()
    fireEvent.click(screen.getByRole('button', { name: 'No' }))
    await waitFor(() => expect(screen.getByRole('button', { name: 'Borrar Soldadura' })).toHaveFocus())
    fireEvent.click(screen.getByRole('button', { name: 'Borrar Soldadura' }))
    expect(screen.getByText('¿Borrar «Soldadura»? Se quitará de 1 proveedor.')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Sí, borrar' }))
    expect(await screen.findByText('Etiqueta «Soldadura» borrada.')).toBeInTheDocument()
    expect(llamadas('DELETE', '/api/etiquetas/2')).toHaveLength(1)
    // La lista se vuelve a pedir después de borrar; el foco, al título de la sección.
    await waitFor(() => expect(screen.queryByRole('button', { name: 'Borrar Soldadura' })).not.toBeInTheDocument())
    expect(screen.getByRole('heading', { name: 'Etiquetas de proveedores' })).toHaveFocus()
  })
})

describe('Color de las etiquetas marcadas en el filtro', () => {
  it('sin el aro claro de su color, para que se vea el oscuro en los 10 colores', () => {
    for (const color of Object.keys(COLORES_ETIQUETA)) {
      expect(claseColorSinAro(color).split(' ').filter((c) => c.startsWith('ring-'))).toEqual([])
      expect(claseColorSinAro(color)).toContain('bg-')
    }
    render(<ElegirProveedores proveedores={PROVEEDORES} elegidos={[]} onAlternar={() => {}} />)
    const marcada = screen.getByRole('button', { name: 'Mecanizado' })
    fireEvent.click(marcada)
    const aros = marcada.className.split(' ').filter((c) => c.startsWith('ring-') && c !== 'ring-2')
    expect(aros).toEqual(['ring-marca-oscuro'])
  })
})

describe('TablaLista con etiquetas', () => {
  it('muestra las etiquetas de cada proveedor y las guarda al editarlo', async () => {
    const acme = { id: 1, nombre: 'Acme', email: 'a@acme.example', activo: true, etiquetas: [{ id: 3, nombre: 'Mecanizado', color: 'azul' }] }
    simularFetch([
      ['GET', '/api/proveedores', () => respuestaJson([acme])],
      ['GET', '/api/etiquetas', () => respuestaJson([{ id: 9, nombre: 'Soldadura', color: 'naranja', proveedores: 0 }])],
      ['PATCH', '/api/proveedores/1', () => respuestaJson({ ...acme, etiquetas: [{ id: 9, nombre: 'Soldadura', color: 'naranja' }] })],
    ])
    render(<TablaLista titulo="Proveedores" ruta="/api/proveedores" campoNombre="nombre" etiquetaNombre="Nombre" conEtiquetas />)
    const fila = (await screen.findByText('Acme')).closest('tr')
    expect(within(fila).getByText('Mecanizado')).toBeInTheDocument()
    fireEvent.click(within(fila).getByRole('button', { name: 'Editar Acme' }))
    fireEvent.click(screen.getByRole('button', { name: 'Quitar la etiqueta Mecanizado' }))
    const campo = screen.getByLabelText('Etiquetas')
    fireEvent.change(campo, { target: { value: 'soldadura' } })
    // Intro añade la etiqueta; no guarda la fila.
    fireEvent.keyDown(campo, { key: 'Enter' })
    expect(llamadas('PATCH')).toHaveLength(0)
    // Lo escrito sin pulsar Intro también se guarda.
    fireEvent.change(campo, { target: { value: 'Pintura' } })
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByRole('button', { name: 'Editar Acme' })
    expect(cuerpoDe('PATCH', '/api/proveedores/1')).toEqual({ nombre: 'Acme', email: 'a@acme.example', etiquetas: ['Soldadura', 'Pintura'] })
  })

  it('si no se cargan las etiquetas que ya existen, lo dice', async () => {
    simularFetch([
      ['GET', '/api/proveedores', () => respuestaJson([])],
      ['GET', '/api/etiquetas', () => respuestaJson({ error: 'error_interno', mensaje: 'Error interno.' }, 500)],
    ])
    render(<TablaLista titulo="Proveedores" ruta="/api/proveedores" campoNombre="nombre" etiquetaNombre="Nombre" conEtiquetas />)
    expect(await screen.findByText(/No se han podido cargar las etiquetas que ya existen/)).toBeInTheDocument()
  })

  it('si renombran una etiqueta mientras se edita un proveedor, se guarda con el nombre nuevo', async () => {
    const acme = { id: 1, nombre: 'Acme', email: 'a@acme.example', activo: true, etiquetas: [{ id: 3, nombre: 'Soldadura', color: 'azul' }] }
    let nombre = 'Soldadura'
    simularFetch([
      ['GET', '/api/proveedores', () => respuestaJson([acme])],
      ['GET', '/api/etiquetas', () => respuestaJson([{ id: 3, nombre, color: 'azul', proveedores: 1 }])],
      ['PATCH', '/api/proveedores/1', () => respuestaJson(acme)],
    ])
    const tabla = (version) => (
      <TablaLista titulo="Proveedores" ruta="/api/proveedores" campoNombre="nombre" etiquetaNombre="Nombre" conEtiquetas version={version} />
    )
    const { rerender } = render(tabla(0))
    fireEvent.click(await screen.findByRole('button', { name: 'Editar Acme' }))
    nombre = 'Soldadura TIG'
    rerender(tabla(1))
    expect(await screen.findByText('Soldadura TIG')).toBeInTheDocument()
    fireEvent.click(screen.getByRole('button', { name: 'Guardar' }))
    await screen.findByRole('button', { name: 'Editar Acme' })
    expect(cuerpoDe('PATCH', '/api/proveedores/1').etiquetas).toEqual(['Soldadura TIG'])
  })
})
