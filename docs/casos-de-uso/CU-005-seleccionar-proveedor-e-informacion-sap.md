# CU-005 — Seleccionar proveedor y preparar la información para el ERP

- **Objetivo:** adjudicar la compra a una oferta y tener listo, con el formato exacto, lo que hay que meter en el ERP (SAP) y el correo al proveedor elegido.
- **Actor principal:** Ingeniero (peticionario)
- **Actores secundarios:** IA (redacta la justificación, la frase que presenta lo adjudicado y la introducción del correo a los no elegidos; agrupa por pieza las líneas al repartir), Proveedor (recibe la adjudicación o el motivo de no ser elegido)
- **Disparador:** las ofertas están revisadas y el ingeniero decide.
- **Paso del proceso:** 4. Adjudicación → «Pendiente solicitud SAP»
- **Prioridad:** Alta
- **Estado:** Implementado

## Precondiciones

- La necesidad está en «En evaluación» y todas sus ofertas vigentes están revisadas (CU-004).

## Garantías

- **Si termina bien:** la necesidad tiene una oferta adjudicada, el texto para el ERP, la fecha de entrega inicial y el correo de adjudicación, y está en «Pendiente solicitud SAP».
- **Siempre:** las líneas fijas del texto y los formatos de la tabla los pone la aplicación, nunca la IA.

## Escenario principal

1. En la comparativa, el ingeniero elige una oferta.
2. El sistema compara la oferta elegida con las demás revisadas (precio y entrega).
3. La IA redacta la descripción de la inversión, con la necesidad, la oferta elegida, las otras ofertas, esa comparación y los comentarios de entregas anteriores de los proveedores (CU-008). También redacta una frase que presenta lo que se adjudica, para el correo al proveedor.
4. El sistema muestra:
   - **El texto para el ERP:** las líneas fijas de cabecera y, debajo, la descripción de la inversión.
   - **La tabla para el ERP:** una fila por partida de la oferta, con las columnas `Short Text`, `Quantity requested`, `Valuation Price`, `Delivery Date` y `Requisitioner`.
5. El ingeniero revisa la descripción y la edita si hace falta.
6. El ingeniero confirma la adjudicación.
7. El sistema guarda la oferta adjudicada, el texto y la fecha de entrega inicial, y pasa la necesidad a «Pendiente solicitud SAP».
8. El sistema prepara el correo al proveedor con la plantilla, la frase de la IA y la lista de lo adjudicado; el ingeniero lo revisa y descarga el `.eml`.
9. El ingeniero copia el texto y las filas de la tabla en el ERP (fuera de la aplicación), descarga si quiere todas las ofertas en un `.zip` para adjuntarlas en el ERP y envía el correo desde su programa.

## Extensiones

- **2a. La oferta elegida no es la más barata o no es la que antes entrega:** el sistema avisa con el proveedor que la mejora y la diferencia (por ejemplo, «No es la oferta más barata: X ofrece 1.000,00 EUR sin IVA, 200,00 EUR menos. Explica en la descripción por qué se elige.»). El aviso no impide adjudicar: decide el ingeniero.
- **3a. La IA no está disponible o falla:** el sistema propone una descripción con el título, el proyecto, la descripción de la necesidad, el proveedor elegido y, si se deduce de los datos, el criterio («menor importe sin IVA», «entrega más próxima» o «proveedor único consultado»). Si no se deduce, pide al ingeniero que escriba el motivo. El correo lleva una frase fija delante de la lista de lo adjudicado.
- **3b. La elegida no es la más barata y la IA no encuentra otro motivo en los datos:** la IA escribe «[INDICAR motivo de la elección]» y avisa, en lugar de inventar uno.
- **5a. El ingeniero quiere otra propuesta:** pide prepararla de nuevo y se vuelve a llamar a la IA.
- **5b. El ingeniero cambia de oferta antes de confirmar:** vuelve al paso 1.
- **8a. La oferta la envió otra persona de la empresa del proveedor:** el correo va al proveedor y a esa persona.
- **8b. El proveedor escribe en inglés:** con la pestaña «Inglés» (como en CU-002), la IA redacta en inglés la frase de lo adjudicado y la plantilla va en inglés; la descripción para el ERP sigue en español. Sin la IA, el correo va en español.
- **9a. Hace falta pegar una columna sola en el ERP:** cada columna de la tabla tiene su botón «Copiar», que copia sus valores uno por línea.

## Escenario alternativo: repartir entre varios proveedores

Detalle y alternativas en el [ADR 0017](../adr/0017-repartir-una-necesidad-entre-proveedores.md) y el [ADR 0019](../adr/0019-comparar-lineas-por-pieza.md).

1. En «En evaluación», con todas las ofertas revisadas, el ingeniero elige «Repartir entre proveedores» en vez de una sola oferta.
2. Si hay líneas sin agrupar, la IA agrupa por pieza las líneas de las distintas ofertas que son el mismo componente. Recibe el título y la descripción de la necesidad y la descripción y la cantidad de cada línea, con las ofertas numeradas, sin el nombre del proveedor ni los precios.
3. El sistema muestra una tabla con las piezas en filas y los proveedores en columnas: en cada celda, las líneas de esa oferta para esa pieza, con su cantidad, su precio unitario y su entrega, y en verde el mejor y en rojo el peor de cada pieza, con las reglas de la comparativa (CU-004).
4. El ingeniero corrige la agrupación si hace falta (mover una línea a otra pieza o a una pieza aparte) y marca qué líneas se adjudican, siempre líneas enteras y al menos a dos proveedores.
5. El sistema crea una parte por proveedor (`AAAAMMDDNN-A`, `-B`…), en «En evaluación», con una copia revisada de su oferta solo con esas líneas, y la original pasa a «Repartida».
6. Cada parte se adjudica con este mismo caso de uso, solo con sus líneas, y sigue sola los pasos 5 a 7.

Extensiones del reparto:

- **2a. La IA falla:** las líneas salen «Sin agrupar», con un aviso y la opción de volver a intentarlo.
- **4a. Una pieza se marca en más de un proveedor:** su fila se resalta y la confirmación lo avisa, sin impedirlo.
- **6a. Adjudicar una parte:** la IA sabe que es una parte, recibe lo que se pide a los demás proveedores y las ofertas completas de la original, y no menciona el reparto ni a otros proveedores en lo que va al proveedor. Sin la IA, la propuesta dice que la necesidad está repartida, el proveedor y las líneas de la parte y a quién se pide el resto, y pide el motivo al ingeniero.

## Escenario alternativo: correo a los proveedores no elegidos

1. Desde la adjudicación hasta la entrega, y si la necesidad no está cancelada, el ingeniero pide el correo de no selección para un proveedor cuya oferta vigente no se eligió.
2. El sistema calcula en qué fue peor que la elegida: el precio total sin IVA (cuánto más cara, en % sobre la elegida) y la fecha de entrega (cuántos días más tarde, como si las dos se pidieran el día de la adjudicación).
3. La IA redacta una frase de introducción, sabiendo solo el título de la necesidad, el idioma y de qué tratan los motivos, sin ninguna cifra ni el proveedor elegido.
4. El sistema pone delante la frase y, después, los motivos calculados, tal cual. El ingeniero revisa el correo y descarga el `.eml`, dirigido al proveedor y, si es otra persona de su empresa, al remitente de la oferta. No se guarda y la necesidad no cambia de estado.

Extensiones:

- **2a. No fue peor en nada de eso:** el correo va sin motivos, no se llama a la IA y se avisa al ingeniero para que añada el motivo si quiere darlo.
- **3a. La frase de la IA trae cifras (en número o en letra) o el nombre de un proveedor de la necesidad:** se descarta, con un aviso. Si la IA falla, van solo los motivos calculados.
- **1a. La necesidad está repartida:** solo para los proveedores que no reciben ninguna parte, y sin motivos, porque no hay una única oferta elegida con la que comparar.

## Reglas de negocio

### Texto para el ERP

```text
SOLICITADO POR: <nombre del peticionario>
IR: NO
[Si se pidió oferta a menos de 3 proveedores:] Proveedor único por <motivo>. | Solo 2 proveedores consultados por <motivo>.
<descripción de la inversión>
```

- Las líneas fijas son literales y no se pueden editar.
- La descripción no incluye el código de la necesidad, porque no le sirve a quien la lee en el ERP; si la IA lo escribe, el sistema lo quita. Tampoco remite a los adjuntos, que no se suben al ERP.
- La IA usa tal cual la comparación calculada por el sistema: no puede decir que la elegida es la más barata si no lo es.
- Los comentarios de entregas anteriores (los 5 más recientes de cada proveedor) se pueden usar para justificar la elección, sin exagerarlos.

### Tabla para el ERP

| Columna | Contenido y formato |
| --- | --- |
| `Short Text` | La descripción de la partida. Si solo trae una referencia («R12345»), el título de la necesidad si ya la incluye, o «referencia – título». |
| `Quantity requested` | Con coma decimal y sin ceros sobrantes: `2,5`, `2`. |
| `Valuation Price` | Precio unitario sin IVA, con coma decimal, sin separador de miles y de 2 a 4 decimales: `1250,50`. |
| `Delivery Date` | `DD.MM.AAAA`. Si la partida no trae fecha, la de la oferta. |
| `Requisitioner` | El nombre del proveedor tal como está en la lista de la aplicación, nunca el de la oferta. |

- La tabla se copia con un botón, con las columnas separadas por tabuladores, para pegarla directamente en el ERP; cada columna se puede copiar también sola. No se genera ningún archivo.
- Los importes van en la moneda de la oferta, sin convertir.

### Fecha de entrega inicial

- La fecha de la oferta elegida. Si la oferta dio un plazo y no una fecha, se cuenta desde el día de la adjudicación, partida a partida si cada una tiene el suyo, y vale la más tardía. Si solo dio un mes, el último viernes de ese mes.

### Correo de adjudicación

```text
Asunto: <AAAAMMDDNN> | <Proyecto> | <Título>

Buenos días:

Les comunicamos que su oferta <número de oferta> para la necesidad «<AAAAMMDDNN> <Título>» ha sido seleccionada.

<Frase redactada por la IA que presenta lo adjudicado (por ejemplo: Suministro de los utillajes según las siguientes líneas:)>
- <cantidad> × <descripción de la línea 1 de la oferta>
- <cantidad> × <descripción de la línea 2 de la oferta>
…

Pueden comenzar con los trabajos. En los próximos días les enviaremos el pedido oficial de SAP.

Fecha de entrega según su oferta: <DD/MM/AAAA>.   [o: Plazo de entrega según su oferta: <plazo>.]

Un saludo,
<Nombre y apellido del peticionario>
<EMPRESA_NOMBRE>
```

- Si el proveedor dio un plazo o un mes, el correo repite lo que dijo, no una fecha calculada.
- Si no hay número de oferta, se omite.
- La lista de lo adjudicado la pone siempre la aplicación, una línea por cada línea de la oferta, sin precios (o el título de la necesidad si la oferta no tiene líneas). La IA solo redacta la frase que la presenta; si falla, o si su frase está vacía, es demasiado larga o mete ella las líneas, va una frase fija («Se les adjudican las siguientes líneas de su oferta:»).
- En una parte de un reparto, el asunto y el texto llevan el código de la necesidad original, sin la letra.

### Correo a los proveedores no elegidos

- Solo se habla de lo que fue **peor** que la oferta elegida. Si era más barata pero entregaba más tarde, solo se habla de la entrega.
- **Precio:** el porcentaje que era más cara, sobre la elegida y redondeado a la unidad («un 12 % más cara»); por debajo del 0,5 %, «algo más cara (menos de un 1 %)». **Nunca se da el importe de la elegida.** Con monedas distintas ([ADR 0010](../adr/0010-moneda-de-la-oferta-sin-conversiones.md)) o sin importe, no se habla de precio.
- **Entrega:** los días naturales de diferencia entre las dos fechas. Sin una de ellas, no se habla de entrega.
- En inglés si el proveedor escribe en otro idioma, con las mismas pestañas que el resto de correos.

### Descarga de las ofertas

- «Descargar todas las ofertas (.zip)» baja los archivos de las ofertas vigentes, una carpeta por proveedor (en una parte, los de la original). Lo que no se puede leer se lista en «ARCHIVOS QUE FALTAN.txt»; dos proveedores con el mismo nombre van en carpetas distintas.

## Criterios de aceptación

- Las dos primeras líneas del texto son siempre `SOLICITADO POR: <peticionario>` e `IR: NO`; con menos de 3 proveedores, la tercera explica el motivo y la IA no lo repite.
- Un precio de 1250,5 aparece como `1250,50`; uno de 1000, como `1000,00`.
- Una fecha del 15/11/2026 aparece como `15.11.2026`.
- Una cantidad de 2,5 aparece como `2,5`; una de 2, como `2`.
- Si la oferta dice «Ficmec S.L.» y en la lista el proveedor es «FICMEC», Requisitioner es `FICMEC`.
- La tabla tiene una fila por partida de la oferta elegida.
- Una partida «R12345» en la necesidad «Útil R12345» da Short Text «Útil R12345».
- Al elegir una oferta más cara, se avisa siempre, redacte la IA o no.
- Con un plazo de «3 semanas», el correo dice «Plazo de entrega según su oferta: 3 semanas.».
- El `.eml` va solo al proveedor adjudicatario (y al remitente de su empresa, si es otro).
- Tras confirmar, la necesidad está en «Pendiente solicitud SAP» con la fecha de entrega inicial guardada.
- El correo de adjudicación lleva una línea por cada línea de la oferta, aunque la IA no responda.
- Al repartir, cada parte tiene solo sus líneas, su importe es la suma de ellas y la original queda «Repartida».
- Una oferta un 12 % más cara y que entrega 9 días más tarde da las dos frases en el correo de no selección; una más barata que entrega más tarde, solo la de la entrega. En ese correo no aparecen ni el proveedor, ni el importe, ni la fecha de la elegida.
- El `.zip` de las ofertas tiene una carpeta por proveedor y no incluye las ofertas sustituidas ni borradas.

## Trazabilidad

- **Diseño:** [modelo de datos](../diseno/modelo-de-datos.md) (Necesidad, Oferta y LineaOferta), [ADR 0011](../adr/0011-ia-solo-para-leer-ofertas-con-la-api-de-openai.md), [ADR 0017](../adr/0017-repartir-una-necesidad-entre-proveedores.md) y [ADR 0019](../adr/0019-comparar-lineas-por-pieza.md).
- **Código:** `backend/app/servicios/adjudicacion.py`, `backend/app/api/adjudicacion.py`, `backend/app/integraciones/ia.py`, `frontend/src/componentes/Adjudicar.jsx`, `frontend/src/componentes/InformacionSap.jsx`, `frontend/src/componentes/TablaSap.jsx` y `frontend/src/sap.js`. Reparto: `backend/app/servicios/reparto.py`, `backend/app/servicios/piezas.py`, `backend/app/integraciones/ia_piezas.py`, `frontend/src/componentes/Repartir.jsx`, `frontend/src/componentes/TablaPiezas.jsx`, `frontend/src/componentes/ComoSeRepartio.jsx` y `frontend/src/piezas.js`. No selección: `backend/app/servicios/no_seleccion.py`, `frontend/src/componentes/CorreoNoSeleccion.jsx` y `frontend/src/componentes/CorreoRevisable.jsx`. Descarga de las ofertas: `backend/app/servicios/zip_ofertas.py`.
- **Pruebas:** `backend/tests/test_adjudicacion.py`, `backend/tests/test_reparto.py`, `backend/tests/test_piezas.py`, `backend/tests/test_no_seleccion.py`, `backend/tests/test_zip_ofertas.py`, `frontend/src/componentes/Adjudicar.test.jsx`, `frontend/src/componentes/Repartir.test.jsx`, `frontend/src/componentes/ComoSeRepartio.test.jsx`, `frontend/src/componentes/CorreoNoSeleccion.test.jsx` y `frontend/src/piezas.test.js`.
