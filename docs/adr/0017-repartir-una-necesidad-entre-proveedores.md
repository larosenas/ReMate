# 0017 — Repartir una necesidad entre varios proveedores

- **Estado:** Aceptada
- **Fecha:** 2026-11-27
- **Relacionado con:** CU-005 (seleccionar proveedor e información para SAP), CU-004 (ofertas y sus líneas), CU-006 a CU-009 (pasos 5 a 7, que no cambian) y CU-010 (panel). Cambia una regla de CU-005: hasta ahora una necesidad se adjudicaba entera a un solo proveedor. Completado por el [ADR 0019](0019-comparar-lineas-por-pieza.md).

## Contexto y problema

Hasta ahora todas las líneas de una necesidad iban al mismo proveedor: se elegía una oferta y la necesidad guardaba una sola oferta adjudicada (`necesidades.oferta_adjudicada_id`). De esa oferta cuelga todo lo que viene después: el texto y la tabla para SAP, la fecha de entrega, el número de pedido, el `.eml` del pedido, los retrasos, la entrega, el recordatorio y el aviso del pedido SAP.

Ingeniería necesita poder repartir una necesidad: por ejemplo, el útil X a un proveedor y el útil Y a otro. Cada proveedor tendrá además su propia fecha de entrega, la de sus líneas. Por eso una línea sin fecha propia tiene que tomar la fecha general de su oferta.

Las líneas son de cada oferta, no de la necesidad (la necesidad solo tiene una descripción libre). El «útil X» de un proveedor y el de otro son líneas distintas.

## Decisión

1. **Una necesidad hija («parte») por proveedor.** En la necesidad original, en «En evaluación» y con todas las ofertas revisadas, «Repartir entre proveedores» permite marcar qué líneas de cada oferta se adjudican, siempre líneas enteras (una línea no se parte). Hacen falta al menos dos proveedores; con uno solo, se adjudica como siempre. Al confirmar:
   - ReMate crea una parte por proveedor, enlazada a la original (`necesidad_origen_id`), en «En evaluación».
   - Cada parte tiene una copia de su oferta, ya revisada, solo con esas líneas. El importe de la copia es la suma de esas líneas y su entrega, la de la más tardía de ellas.
   - La original pasa al estado nuevo **«Repartida»**, que es final (como «Entregado» o «Cancelada»).
2. **Cada parte se adjudica y sigue sola** los pasos 5 a 7 con el código que ya existe. La IA redacta el texto para SAP y el correo de adjudicación solo con sus líneas, pero recibe que es una parte de un reparto, lo que se pide a los demás proveedores y las ofertas completas de la original. Cada parte tiene su propia solicitud de compra en SAP, su pedido, su entrega y sus recordatorios.
3. **Código de la parte:** el de la original con una letra (`2026112701-A`, `2026112701-B`…). La columna `codigo` pasa de 10 a 12 caracteres. Las letras no se repiten nunca, tampoco tras deshacer el reparto: al deshacerlo, sus códigos pasan a `codigos_borrados` ([ADR 0015](0015-modo-admin-con-contrasena.md)).
4. **Los proveedores no saben que se ha repartido.** Los correos a proveedores de una parte (asunto y texto de la adjudicación, del pedido y de la petición de datos) llevan el código de la original, sin la letra. El asunto de los correos internos (aviso del paso 5 y recordatorio de entrega) también, para que sigan en la misma conversación; su texto sí dice qué parte es. Si el resumen que redacta la IA para el proveedor habla del reparto o nombra a otro proveedor de la original, se sustituye por la lista de lo adjudicado, con un aviso.
5. **Lo que hereda la parte:** título, proyecto, descripción, peticionario, los proveedores a los que se pidió oferta y el motivo de pedir a pocos proveedores (para que el texto para SAP siga diciéndolo). No se copian los archivos: los de la necesidad y los de las ofertas se quedan en la original, con un enlace desde la parte. Así no se duplica ningún archivo y la caducidad ([ADR 0014](0014-caducidad-de-archivos-y-copias.md)) sigue igual. A la parte no se le pueden subir más ofertas.
6. **Correo de no selección en la original repartida:** solo para los proveedores que no reciben ninguna línea, y sin motivos de precio ni de entrega, porque no hay una única oferta elegida con la que comparar; ReMate lo avisa.
7. **Fecha de una línea sin fecha propia: la de su oferta, calculada, no copiada.** En la base de datos la línea sigue sin fecha; donde se usa (el editor, la entrega de cada parte y SAP), toma la entrega de su oferta, con su plazo («4 semanas») o su texto («KW 50», «diciembre»), y se marca como tal.
8. **Al cerrarse todas las partes, todo se ve en la original.** Con todas sus partes en «Entregado» o «Cancelada», la original se ve como una sola necesidad cerrada: «Entregado y repartido» (si se entregó alguna parte) o «Cancelada y repartida». Es la única que sale en el panel; las partes se encuentran buscando su código o filtrando por su proveedor. En su detalle, «Cómo se repartió» dice de cada parte el proveedor, las líneas, el importe, el número de pedido, la entrega y el estado, con el total sin las canceladas. Solo cambia cómo se ve: en la base de datos la original sigue «Repartida» y las partes no se mueven ni se borran.
9. **Modo admin:** el reparto se deshace con «deshacer el último paso» si ninguna parte ha avanzado; borra las partes con todo lo que cuelga de ellas.

## Alternativas consideradas

- **Una sola necesidad con varias partes** (una tabla de adjudicaciones con sus líneas, y los pasos 5 a 7 por parte). Queda más ordenado en el panel, pero obliga a rehacer los pasos 5 a 7, los recordatorios, el panel, el histórico y el modo admin. Descartada por riesgo y tamaño.
- **Una solicitud de compra en SAP con las líneas de todos.** Descartada: cada proveedor tiene su solicitud y su pedido.
- **Partir también las cantidades de una línea.** Descartada por complejidad: el reparto es por líneas enteras.
- **Código nuevo del día para cada parte.** Evita la migración, pero no se ve de qué necesidad viene.
- **Copiar la fecha de la oferta en las líneas sin fecha.** Con una marca, necesita una columna y una migración; sin ella, una oferta con fecha general y líneas con fechas propias pasaría a entregar en la fecha de la línea más tardía.
- **Al cerrar el reparto, pasar los datos de las partes a la original y borrarlas.** Se perdían la trazabilidad (cada parte tiene sus códigos en SAP, su entrega y sus retrasos) y la posibilidad de deshacer.

## Consecuencias

**Positivas:**

- Se reutilizan los pasos 5 a 7 sin cambios, porque cada parte es una necesidad normal con una oferta. Cada proveedor tiene su fecha, su pedido y su entrega.
- El histórico de proveedores cuenta cada parte como una adjudicación.

**Negativas:**

- Migración: un estado nuevo, `codigo` a 12 caracteres y `necesidad_origen_id`.
- Mientras el reparto está abierto, en el panel aparecen la original («Repartida») y sus partes.
- El importe de la copia es la suma de sus líneas: si la oferta original tenía un importe que no era la suma (portes, descuentos generales), hay que revisarlo en la parte. Un aviso se queda en la oferta de la parte hasta que se corrige.
- ReMate no puede comprobar por sí solo que dos líneas de ofertas distintas sean lo mismo; desde el [ADR 0019](0019-comparar-lineas-por-pieza.md), la IA las agrupa por pieza y el ingeniero lo revisa.
