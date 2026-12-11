# Registro de cambios de ReMate

Qué trae cada versión de ReMate, de la más reciente a la más antigua. La versión instalada aparece en el pie de la aplicación y en `/api/salud`.

Cómo se numeran (`MAYOR.MENOR.PARCHE`, ADR 0018): sube el **MENOR** cuando hay algo nuevo, el **PARCHE** cuando solo hay correcciones y el **MAYOR** cuando la actualización no es la de siempre o cambia la forma de trabajar.

Los apartados que empiezan por **«Instalación:»** son para quien instala y mantiene ReMate en el servidor.

## 1.10.0 — 2026-12-10

- **Información para SAP:** cada columna de la tabla tiene su botón **Copiar**, que copia solo esa columna para pegarla en SAP; y **Descargar todas las ofertas (.zip)** baja de una vez los archivos de todas las ofertas recibidas, en una carpeta por proveedor, para adjuntarlos en SAP.
- **Correo de adjudicación más fácil de leer:** lo que se adjudica va en una lista, una línea por cada línea de la oferta, y no todo seguido en un párrafo.
- **Condiciones de la comparativa:** la IA detecta también otras condiciones de las ofertas (garantía, certificados…), con su fila en la comparativa; las puedes corregir, quitar o añadir al revisar la oferta. Solo salen las filas de las condiciones que dice alguna oferta, y al proveedor solo se le piden las que dice otra oferta (ADR 0020).
- **Avisos de la IA más útiles:** solo avisa de lo dudoso o contradictorio, no de lo que la oferta dice claro ni de lo que ReMate ya avisa, y sin nombres internos de los campos.
- **La IA lee las ofertas con más cuidado:** entiende «€» como euros aunque la oferta no dé un total, un descuento por pronto pago va en las condiciones de pago y no como una línea, y los certificados y la garantía salen siempre en su fila de condiciones, la misma en todas las ofertas.
- Instalación: sin migraciones. Pon en el `.env` `IA_RAZONAMIENTO=medium` (antes `low`; vacío también es `medium`): lee las ofertas de forma más constante y cada lectura cuesta algo más. El comando `probar-ia` comprueba ahora también las condiciones nuevas y los avisos que no deben salir, y enseña los tokens de cada lectura.

## 1.9.0 — 2026-12-04

- **Comparar por pieza al repartir:** en «Repartir entre proveedores», la IA agrupa por pieza las líneas de las ofertas, aunque cada proveedor las describa a su manera, y sale una tabla con las piezas en filas y los proveedores en columnas, con el mejor (verde) y el peor (rojo) precio unitario y entrega de cada pieza. Las líneas se marcan en la misma tabla. La agrupación se corrige con «Corregir la agrupación», y si una pieza se marca en dos proveedores, ReMate avisa (ADR 0019).
- Instalación: **hay una migración**: añade la columna `pieza` a las líneas de las ofertas. Haz una copia de la base de datos antes de `alembic upgrade head`.
- Pantallas más limpias: se quitan explicaciones obvias (instrucciones de cada paso, «La aplicación no elige proveedor», la leyenda de colores cuando no hay nada marcado…). Se mantienen los avisos de lo que no se puede deshacer y lo que no se ve a simple vista; los pasos siguen explicados en el manual de usuario. Si una oferta no tiene moneda y otra sí, la comparativa avisa de que no compara precios; y en «Repartir», cambiar lo marcado mientras se confirma cierra la confirmación.
- Seguridad: actualizadas tres dependencias del frontend con vulnerabilidades conocidas (react-router 8.5.3; cross-spawn y minimatch, que solo usa ESLint en desarrollo). Ninguna era aprovechable en ReMate.
- Corregido: un adjunto marcado como PDF que no lo es (por ejemplo, una carpeta comprimida) hacía que la IA no leyera nada de la oferta. Ahora la oferta se lee sin ese archivo y ReMate avisa.
- Instalación: cuando la IA falla, la tabla `logs` dice el motivo (código y parámetro del error de OpenAI e identificador de la petición), no solo el tipo de error.

## 1.8.0 — 2026-12-01

- **Etiquetas de proveedores** (mecanizado, soldadura…): se ponen en «Proveedores y peticionarios» y sirven para filtrar al pedir ofertas, junto con un buscador por nombre.
- Después de pedir ofertas y hasta adjudicar se puede **cambiar la descripción**, **añadir adjuntos** y **pedir oferta a más proveedores**, sin volver atrás; cada cambio queda en el historial.
- Corregido: el motivo de pedir oferta a menos de tres proveedores con ciertos caracteres invisibles daba un error en vez de pedir que se corrija.
- Instalación: **hay migraciones** (dos; desde la 1.6.0, tres con la de la 1.7.0). Haz una copia de la base de datos antes de `alembic upgrade head`.

## 1.7.0 — publicada junto con la 1.8.0

- **Repartir una necesidad entre varios proveedores** (ADR 0017): se marca qué líneas de cada oferta van a cada uno y ReMate crea una parte por proveedor (`…-A`, `…-B`), que sigue sola sus pasos. Cuando se cierran todas, la necesidad original pasa a **Entregado y repartido**, es la única que sale en el panel y cuenta en «Cómo se repartió» cada parte. Los proveedores no ven la letra de la parte ni saben que se ha repartido. En el modo admin, las partes se buscan por su código con la letra.
- La **línea de una oferta sin fecha de entrega** toma la de la oferta.
- Los correos a proveedores tienen pestañas **Español | Inglés**.
- Los **archivos de las ofertas** se abren o se ven sin descargarlos (correos, Word, Excel, textos e imágenes; el PDF, en otra pestaña).
- Instalación: **hay una migración**. Haz una copia de la base de datos antes de `alembic upgrade head`.

## 1.6.0 — 2026-11-26

- Tras adjudicar, cada proveedor no elegido tiene su **correo de no selección**. Dice en qué fue peor su oferta (precio en porcentaje, entrega en días), sin dar datos de la oferta elegida.
- Modo admin: un botón para **borrar un mensaje del registro**.

## 1.5.0 — 2026-11-19

- ReMate se puede abrir por un **nombre de la red interna**, con un proxy inverso como Caddy delante (ADR 0016). También sigue funcionando por la IP.

## 1.4.0 — 2026-11-18

- La IA lee mejor los **plazos de entrega** (semanas, plazos por línea; con varios plazos, toma el más largo), los descuentos y las fechas.
- Instalación: comando `probar-ia`, que comprueba la lectura de la IA con un juego de ofertas de prueba.

## 1.3.0 — 2026-11-18

- Si el proveedor responde con datos nuevos, **su respuesta manda sobre la oferta**.
- **Aviso del paso 5** (confirmar el pedido en SAP) y recordatorio semanal a las personas avisadas, que se gestionan en «Listas».
- El **comentario de la entrega** se ve en la comparativa y lo tiene en cuenta la IA.
- El recordatorio de entrega lleva el **enlace a la necesidad**.
- Los archivos antiguos y el registro **caducan** y las copias ocupan menos (ADR 0014).
- **Modo admin** con contraseña (ADR 0015).
- Correcciones de una revisión de seguridad.

## 1.2.1 — 2026-11-17

- Al subir una oferta, si se elige un archivo que no es `.eml` ni `.msg`, se olvida también el correo que se había elegido antes.

## 1.2.0 — 2026-11-11

- Se pueden subir correos de **Outlook (`.msg`)**, y se sacan sus adjuntos.
- El **proveedor se reconoce por el dominio** del correo.
- Los precios se comparan **sin IVA**, con el **mejor y el peor valor** marcados y una **tabla de condiciones**.
- Plazos de entrega «en un mes» y similares.
- **Pedir al proveedor los datos que faltan** y añadir su respuesta.
- El **número de pedido** se lee del PDF de SAP.
- Hacen falta al menos 3 proveedores para pedir ofertas, y el correo de petición suena menos artificial.

## 1.1.0 — 2026-11-10

- La IA pasa a ser la **API de OpenAI** (ADR 0011). Instalación: variables nuevas del `.env`.
- **Aviso al elegir una oferta** que no es la más barata o la que antes entrega.
- Al guardar una oferta, la pantalla se queda en ella.

## 1.0.0 — 2026-11-03

**Primera versión para producción.** El proceso completo de los 7 pasos, desde la necesidad hasta la entrega, con la lectura de ofertas por la IA. Además: importe con IVA según el tipo que lee la IA, revisión obligatoria de todas las ofertas antes de elegir y la comparativa entera al imprimir.

## 0.1.0 — 2026-10-28

Primera versión completa en desarrollo: los 10 casos de uso, de crear la necesidad a confirmar la entrega, el recordatorio y el panel.
