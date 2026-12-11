import { claveEtiqueta } from './formatos.js'

// Colores de las etiquetas de proveedores. La misma paleta que el
// backend (`servicios/etiquetas.py`, COLORES): tonos suaves con texto oscuro, que se leen bien
// todos. Las clases van escritas enteras para que Tailwind las genere.
export const COLORES_ETIQUETA = {
  azul: { nombre: 'Azul', chip: 'bg-sky-100 text-sky-900 ring-sky-300', muestra: 'bg-sky-300' },
  verde: { nombre: 'Verde', chip: 'bg-emerald-100 text-emerald-900 ring-emerald-300', muestra: 'bg-emerald-300' },
  ambar: { nombre: 'Ámbar', chip: 'bg-amber-100 text-amber-900 ring-amber-300', muestra: 'bg-amber-300' },
  violeta: { nombre: 'Violeta', chip: 'bg-violet-100 text-violet-900 ring-violet-300', muestra: 'bg-violet-300' },
  rosa: { nombre: 'Rosa', chip: 'bg-pink-100 text-pink-900 ring-pink-300', muestra: 'bg-pink-300' },
  turquesa: { nombre: 'Turquesa', chip: 'bg-teal-100 text-teal-900 ring-teal-300', muestra: 'bg-teal-300' },
  indigo: { nombre: 'Índigo', chip: 'bg-indigo-100 text-indigo-900 ring-indigo-300', muestra: 'bg-indigo-300' },
  lima: { nombre: 'Lima', chip: 'bg-lime-100 text-lime-900 ring-lime-300', muestra: 'bg-lime-300' },
  naranja: { nombre: 'Naranja', chip: 'bg-orange-100 text-orange-900 ring-orange-300', muestra: 'bg-orange-300' },
  gris: { nombre: 'Gris', chip: 'bg-slate-100 text-slate-800 ring-slate-300', muestra: 'bg-slate-300' },
}

// Clases del color de una etiqueta; una sin color (aún sin guardar), en gris.
export const claseColor = (color) => (COLORES_ETIQUETA[color] ?? COLORES_ETIQUETA.gris).chip

// Solo el fondo y el texto, sin el aro: para ponerle otro aro encima. Con los dos, Tailwind decide
// por el orden de su CSS y el oscuro solo ganaba en 4 de los 10 colores.
export const claseColorSinAro = (color) =>
  claseColor(color)
    .split(' ')
    .filter((clase) => !clase.startsWith('ring-'))
    .join(' ')

const MAXIMO_NOMBRE = 50
const MAXIMO_ETIQUETAS = 20

const limpiar = (texto) => texto.split(/\s+/).filter(Boolean).join(' ')

// Añade `nombres` a `etiquetas` sin repetir, con el nombre de la que ya existe. Devuelve
// [etiquetas, error]. Las etiquetas son {id, nombre} (id null en las nuevas).
export function anadirEtiquetas(etiquetas, nombres, sugerencias = []) {
  const resultado = [...etiquetas]
  let error = null
  for (const nombre of nombres.map(limpiar).filter(Boolean)) {
    if (nombre.length > MAXIMO_NOMBRE) {
      error = `«${nombre.slice(0, 20)}…»: una etiqueta tiene como mucho ${MAXIMO_NOMBRE} caracteres.`
      continue
    }
    const clave = claveEtiqueta(nombre)
    if (resultado.some((e) => claveEtiqueta(e.nombre) === clave)) continue
    if (resultado.length >= MAXIMO_ETIQUETAS) {
      error = `Un proveedor lleva como mucho ${MAXIMO_ETIQUETAS} etiquetas.`
      break
    }
    const existente = sugerencias.find((s) => claveEtiqueta(s.nombre) === clave)
    resultado.push(existente ? { id: existente.id, nombre: existente.nombre } : { id: null, nombre })
  }
  return [resultado, error]
}
