// CU-005 — Llamadas a la API de la adjudicación y de la información para SAP.
import { conIdioma, enviarJson, pedirArchivo, pedirJson } from './cliente.js'

export function prepararAdjudicacion(id, ofertaId, idioma) {
  return enviarJson(conIdioma(`/api/necesidades/${id}/adjudicacion/borrador`, idioma), 'POST', { oferta_id: ofertaId })
}

// `datos`: peticionario_id, oferta_id, descripcion_inversion y cuerpo_correo.
export function adjudicar(id, datos) {
  return enviarJson(`/api/necesidades/${id}/adjudicacion`, 'POST', datos)
}

// ADR 0017: reparte la necesidad entre varios proveedores. `partes`: [{ oferta_id, linea_ids }].
export function repartir(id, datos) {
  return enviarJson(`/api/necesidades/${id}/reparto`, 'POST', datos)
}

export function obtenerInformacionSap(id) {
  return pedirJson(`/api/necesidades/${id}/sap`)
}

export const urlAdjudicacionEml = (id) => `/api/necesidades/${id}/adjudicacion.eml`
// Todas las ofertas recibidas en un ZIP, para adjuntarlas en SAP.
export const urlOfertasZip = (id) => `/api/necesidades/${id}/ofertas.zip`

// Correo a un proveedor cuya oferta no se eligió: borrador y .eml (no se guarda).
export function borradorNoSeleccion(id, ofertaId, idioma) {
  return pedirJson(conIdioma(`/api/necesidades/${id}/ofertas/${ofertaId}/no-seleccion/borrador`, idioma), { method: 'POST' })
}

export function generarNoSeleccion(id, ofertaId, cuerpo) {
  return pedirArchivo(`/api/necesidades/${id}/ofertas/${ofertaId}/no-seleccion`, { cuerpo })
}
