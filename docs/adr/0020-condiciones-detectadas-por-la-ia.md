# 0020 — Condiciones de las ofertas detectadas por la IA y comparativa sin filas vacías

- **Estado:** Aceptada
- **Fecha:** 2026-12-10
- **Relacionado con:** CU-004 (leer y revisar las ofertas) y CU-005 (comparar y adjudicar); [ADR 0011](0011-ia-solo-para-leer-ofertas-con-la-api-de-openai.md) (la IA de la aplicación).

## Contexto y problema

Cada oferta tiene nueve condiciones fijas (embalaje, Incoterm, transporte, qué incluye el precio, validez, revisión de materia prima, utillaje, tratamientos y condiciones de pedido), cada una con un estado («No especificado», «Especificado», «Incluido», «No incluido», «No aplica») y un texto. Se guardan en `ofertas.condiciones` (JSONB). Lo que no encaja en ninguna va al texto libre «Información adicional» (`otros`).

Había dos problemas:

1. La comparativa enseñaba siempre las nueve filas, aunque ninguna oferta dijera nada de esa condición: filas enteras de «No especificado».
2. Condiciones que salen a menudo (garantía, certificados, plazo de pago…) quedaban en el texto libre, sin fila propia para compararlas.

Además, la petición de datos que faltan a un proveedor le pedía las nueve condiciones aunque nadie las hubiera mencionado.

## Decisión

1. **Condiciones nuevas detectadas por la IA.** Al leer una oferta, la IA devuelve, además de las nueve, una lista `otras_condiciones` (nombre, estado y texto) con lo que la oferta dice de otras condiciones. El ingeniero las puede corregir, añadir, renombrar y quitar en «Revisar la oferta».
2. **Mismo JSON, sin migración.** Se guardan en `ofertas.condiciones` con las nueve, como `{clave: {"nombre", "estado", "texto"}}`. La clave sale del nombre (`condiciones.clave_de`: sin tildes, en minúsculas y con «_»; las letras de otros alfabetos se quedan), para que «Garantía» y «garantía» de dos ofertas vayan a la misma fila. Solo se guardan si dicen algo (estado distinto de «No especificado»); como mucho 20 por oferta y nombres de hasta 100 caracteres. Una nueva que se llama como una fija (por su clave o por su nombre, «Validez de la oferta») es esa fija: lo que lee la IA la rellena si no dice nada.
3. **El mismo nombre en todas las ofertas.** Para que las filas coincidan, al leer una oferta la IA recibe los nombres de las condiciones nuevas que ya han salido en las demás ofertas de la necesidad y se le pide que use el mismo si es la misma condición. En «Analizar y comparar» las ofertas se leen a la vez y no se ven entre ellas: solo cuenta para «Reanalizar» y para las ofertas que llegan después. Leerlas en dos tandas haría más lenta la lectura; si la misma condición sale con dos nombres, el ingeniero cambia uno.
4. **Comparativa sin filas vacías.** Sale una fila por condición solo si alguna oferta la menciona (`condiciones.mencionadas` en el backend, `condicionesMencionadas` en la pantalla): primero las fijas, en su orden, y después las nuevas por nombre, en el mismo orden en el editor y en la comparativa.
5. **Petición de datos.** Solo se piden al proveedor las condiciones que menciona alguna otra oferta y esta no.
6. **API.** Cada condición de la salida lleva `fija` (verdadero en las nueve). Al corregir una oferta (`PATCH`), una condición nueva lleva su `nombre`; para cambiarle el nombre o quitarla se manda su clave con «No especificado». Lo que no se podría guardar se rechaza con `400` y su motivo (y el editor lo avisa antes de enviar): un nombre sin letras ni números, repetido o de una de las nueve, «Especificado» sin texto, más de 20 nuevas o caracteres que no se pueden guardar.
7. **Datos que se envían a la IA:** además de lo de antes, los nombres de las condiciones nuevas de las demás ofertas de la misma necesidad, que ya se le envían al leerlas.

## Alternativas consideradas

- **Más condiciones fijas** (garantía, certificados…). Sencillo, pero la lista crecería con cada caso y volverían las filas vacías.
- **Columna o tabla aparte para las nuevas.** Necesita migración y no aporta nada: el JSON ya guarda las nueve.
- **Clave generada por la IA** en vez de sacarla del nombre. La IA podría dar claves distintas para lo mismo; el nombre, normalizado, es más estable y lo puede corregir el ingeniero.
- **Dejar las nueve filas siempre.** Las filas vacías no aportan y alargan la tabla.

## Consecuencias

**Positivas:**

- La comparativa es más corta y compara también condiciones que antes quedaban en el texto libre.
- Al proveedor solo se le piden las condiciones que importan para comparar.
- Sin migración: las ofertas antiguas siguen igual (sus nueve condiciones; sin nuevas).

**Negativas:**

- Las ofertas que se leen a la vez no ven los nombres de las demás, y la IA puede usar nombres distintos para lo mismo (dos filas): el ingeniero lo corrige cambiando el nombre, o con «Reanalizar».
- La IA puede detectar condiciones que no lo son: el ingeniero tiene que revisarlas, como el resto de la oferta.
- Con una sola oferta ya no se piden condiciones al proveedor: nadie más las menciona.
- Solo por la API, no desde el editor: enviar «garantía» cuando ya está «Garantía» la sustituye; y si la IA lee más de 20 condiciones nuevas, se guardan 20 sin aviso.
