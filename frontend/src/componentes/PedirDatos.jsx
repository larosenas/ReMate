// CU-004 — Pedir al proveedor los datos que faltan en su oferta. La IA redacta el
// correo, se revisa y se descarga como .eml para enviarlo a mano. No se guarda en
// ReMate.
import { useCallback } from 'react'
import { borradorPeticionDatos, generarPeticionDatos } from '../api/ofertas.js'
import CorreoRevisable from './CorreoRevisable.jsx'

export default function PedirDatos({ necesidadId, oferta, onCerrar }) {
  const preparar = useCallback((idioma) => borradorPeticionDatos(necesidadId, oferta.id, idioma), [necesidadId, oferta.id])
  const generar = useCallback((cuerpo) => generarPeticionDatos(necesidadId, oferta.id, cuerpo), [necesidadId, oferta.id])
  return (
    <CorreoRevisable
      etiqueta={`Pedir los datos que faltan a ${oferta.proveedor.nombre}`}
      titulo="Pedir los datos que faltan"
      preparar={preparar}
      generar={generar}
      onCerrar={onCerrar}
    />
  )
}
