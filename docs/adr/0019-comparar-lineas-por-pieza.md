# 0019 — Comparar por pieza las líneas de las ofertas al repartir

- **Estado:** Aceptada
- **Fecha:** 2026-12-04
- **Relacionado con:** completa el [ADR 0017](0017-repartir-una-necesidad-entre-proveedores.md) (repartir una necesidad entre proveedores); CU-004 (ofertas y sus líneas) y CU-005 (repartir y adjudicar); [ADR 0011](0011-ia-solo-para-leer-ofertas-con-la-api-de-openai.md) (la IA de la aplicación).

## Contexto y problema

Con el ADR 0017, en «Repartir entre proveedores» se marcan las líneas de cada oferta que se adjudican. La pantalla mostraba una lista por oferta, y ReMate no podía saber si dos líneas de ofertas distintas eran lo mismo: cada proveedor describe a su manera el mismo componente («Rodamiento 6204-2RS inox», «Bearing 6204 2RS SS»).

Ingeniería quiere comparar, como se comparan las ofertas, las líneas de las distintas ofertas que hablan del mismo componente, para ver de un vistazo la mejor oferta para cada pieza.

## Decisión

1. **La IA propone qué líneas son la misma pieza y el ingeniero lo corrige.** La pieza se guarda en cada línea (`lineas_oferta.pieza`, texto de hasta 200 caracteres, nulo si la línea está sin agrupar). Las líneas de ofertas distintas con la misma pieza (sin distinguir mayúsculas) son el mismo componente.
2. **Cuándo se llama a la IA:** al abrir «Repartir entre proveedores», si hay líneas sin pieza y al menos dos ofertas con líneas (`POST /api/necesidades/<id>/piezas`). Una sola llamada para todas las ofertas. Solo se agrupan las líneas sin pieza, con las piezas que ya hay: así no se deshace lo que ha corregido el ingeniero ni se paga otra vez lo ya agrupado. Si la IA falla, las líneas salen «Sin agrupar», con un aviso y «Volver a intentarlo». Durante la llamada no se tiene la necesidad bloqueada; al volver, se bloquea y se comprueba que sigue «En evaluación» (si no, `409` sin guardar).
3. **Datos que se envían:** el título y la descripción de la necesidad, la descripción y la cantidad de las líneas sin agrupar y los nombres de las piezas ya agrupadas, cada uno con la descripción de una de sus líneas. Las ofertas van numeradas («Oferta 1»…), sin el nombre del proveedor ni los precios, que no hacen falta para saber qué es cada línea.
4. **Corregir:** con «Corregir la agrupación», cada línea lleva una lista para elegir otra pieza o «Pieza aparte» y un botón «Mover» que lo guarda (`PATCH …/ofertas/<oferta_id>/lineas/<linea_id>`). No cambia los datos de la oferta, que sigue revisada. Una línea no se puede dejar sin pieza: una línea sin pieza está «aún sin agrupar» y la IA la volvería a agrupar (y se pagaría). El nombre de una pieza aparte lo pone el backend: el de la línea y, si ya hay una pieza con ese nombre, con el proveedor detrás (o un número).
5. **Al guardar una oferta** sus líneas se rehacen: cada una conserva la pieza de la anterior con la misma descripción. Si cambia la descripción (o la IA vuelve a leer la oferta), queda sin agrupar y se agrupa la próxima vez que se abra «Repartir».
6. **La tabla:** en «Repartir», las piezas en filas y los proveedores en columnas, como la comparativa. En cada celda, las líneas de esa oferta para esa pieza, con su casilla para adjudicarla, su cantidad, su precio unitario y su entrega (la suya o la de su oferta, ADR 0017). En verde el mejor y en rojo el peor precio unitario y entrega de cada pieza, con las mismas reglas que la comparativa: solo si la pieza la ofrecen al menos dos ofertas, el precio solo en la misma moneda ([ADR 0010](0010-moneda-de-la-oferta-sin-conversiones.md)), empates marcados y sin marca si falta el dato; el color siempre con su texto. Se calcula en la pantalla, para que cada corrección se vea al momento. La aplicación no elige proveedor.
7. **Aviso de pieza repetida:** si una pieza se marca en más de un proveedor, su fila se resalta y la confirmación del reparto lo dice. No se bloquea: puede ser a propósito.

## Alternativas consideradas

- **El ingeniero agrupa a mano, sin IA.** Fiable y sin coste, pero mucho trabajo con ofertas de muchas líneas. Se mantiene como corrección de lo que propone la IA.
- **Coincidencia por texto, sin IA** (descripciones o referencias parecidas). Sin coste ni migración, pero falla en cuanto los proveedores escriben distinto, que es lo normal (otro idioma, abreviaturas).
- **Que la IA asigne la pieza al leer cada oferta.** Cada oferta se lee por separado: los nombres no saldrían iguales entre ofertas.
- **Agrupar sin guardar** (pedirlo a la IA cada vez). Cada apertura pagaría otra llamada y se perderían las correcciones.
- **Una opción «Sin agrupar» elegida a mano.** Se guardaría igual que una línea aún no agrupada y la IA la volvería a agrupar; distinguirlas necesitaría otra columna. En su lugar, «Pieza aparte».
- **Calcular el mejor y el peor en el backend**, como la comparativa. Obligaría a pedir la tabla otra vez tras cada corrección; las reglas son las mismas y están probadas en los dos lados.
- **Tabla solo de consulta bajo la comparativa**, con «Repartir» como estaba. La tabla sirve para marcar lo que se adjudica.

## Consecuencias

**Positivas:**

- Se ve de un vistazo la mejor oferta para cada pieza, y se marca ahí mismo lo que se adjudica.
- El aviso de pieza marcada en dos proveedores cubre en parte el riesgo de adjudicar dos veces lo mismo.
- Los pasos siguientes (partes, adjudicación, SAP) no cambian.

**Negativas:**

- Una llamada más de pago a la IA por necesidad repartida (y otra si llegan líneas nuevas).
- Migración: una columna nueva, vacía en las líneas que ya existen.
- La agrupación de la IA puede equivocarse: el ingeniero tiene que comprobarla, como dice la pantalla.
- Cómo repartir los portes o los descuentos generales entre las partes sigue sin resolverse: se revisa el importe en cada parte.
