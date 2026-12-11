// Enlace (ADR 0014) para descargar un archivo o, si se borró por antigüedad, el aviso en su
// lugar (la descarga respondería 410). `archivo`: el adjunto de la API, con `caducado`.
// `nuevaPestana`: se abre en otra pestaña (un PDF o una imagen se ve sin salir de ReMate).
export default function EnlaceArchivo({ archivo, href, className, nuevaPestana = false, children }) {
  if (archivo?.caducado) {
    return (
      <span className="text-slate-500">
        {children} (eliminado por antigüedad: búscalo en Outlook o en SAP)
      </span>
    )
  }
  return (
    <a className={className} href={href} {...(nuevaPestana && { target: '_blank', rel: 'noopener' })}>
      {children}
      {nuevaPestana && <span className="sr-only"> (se abre en otra pestaña)</span>}
    </a>
  )
}
