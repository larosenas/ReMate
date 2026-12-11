// CU-005 — Correo a un proveedor cuya oferta no se eligió: por qué, solo en precio
// (en %, sin el importe de la elegida) y fecha de entrega (en días). Lo calcula el código y lo
// redacta la IA; se revisa y se descarga como .eml. No se guarda en ReMate.
import { useCallback } from 'react'
import { borradorNoSeleccion, generarNoSeleccion } from '../api/adjudicacion.js'
import CorreoRevisable from './CorreoRevisable.jsx'

export default function CorreoNoSeleccion({ necesidadId, oferta, onCerrar }) {
  const preparar = useCallback((idioma) => borradorNoSeleccion(necesidadId, oferta.id, idioma), [necesidadId, oferta.id])
  const generar = useCallback((cuerpo) => generarNoSeleccion(necesidadId, oferta.id, cuerpo), [necesidadId, oferta.id])
  return (
    <CorreoRevisable
      etiqueta={`Correo de no selección a ${oferta.proveedor.nombre}`}
      titulo="Correo de no selección"
      preparar={preparar}
      generar={generar}
      onCerrar={onCerrar}
    />
  )
}
