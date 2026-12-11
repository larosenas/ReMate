# 0018 — Versiones de ReMate con SemVer adaptado

- **Estado:** Aceptada
- **Fecha:** 2026-11-27
- **Relacionado con:** [`documentacion/guia-de-instalacion.md`](../../documentacion/guia-de-instalacion.md) (actualizar a una versión nueva) y [`documentacion/registro-de-cambios.md`](../../documentacion/registro-de-cambios.md).

## Contexto y problema

ReMate se actualiza en producción cada pocas semanas. El código decía `0.1.0` desde el primer día (en `frontend/package.json` y en la información de Swagger) y nadie lo cambiaba. Lo instalado solo se reconocía por el SHA del commit: a quien usa la aplicación o la mantiene, un SHA no le dice nada, y no había etiquetas en git ni una lista de lo que cambia en cada actualización.

## Decisión

**Número `MAYOR.MENOR.PARCHE`**, al estilo de [SemVer](https://semver.org/lang/es/), adaptado a una aplicación interna sin clientes de su API:

| Sube | Cuándo |
|---|---|
| **MAYOR** | No se puede instalar con la actualización de siempre o hay que volver a formar a los usuarios: otro servidor o base de datos, datos que no se migran solos, cambios en los 7 pasos del proceso |
| **MENOR** | Algo nuevo para los usuarios o para quien administra el servidor: una función, una migración de Alembic, una variable nueva del `.env` con valor por defecto o un cambio de proveedor de IA |
| **PARCHE** | Solo correcciones, sin nada nuevo |

Si un cambio solo toca la documentación o las pruebas, no hace falta sacar versión.

**Reglas:**

1. **El número está solo en el archivo `VERSION`** de la raíz. Lo leen el backend al arrancar (`backend/app/version.py`: Swagger, `GET /api/salud` y una línea en el registro) y Vite al compilar (pie de la interfaz). Si falta o no tiene el formato correcto, el backend arranca igual, con la versión «desconocida» y un aviso en el registro; la build del frontend falla.
2. **Cada versión lleva su etiqueta anotada** `vX.Y.Z` en git y su entrada en el **registro de cambios**, en lenguaje sencillo y con su fecha.
3. **Al instalar**, se apuntan la versión y el SHA (guía de instalación).

## Alternativas consideradas

- **Versión por fecha (CalVer, `2026.11.26`):** fácil de asignar, pero el número no dice si una actualización trae algo nuevo o solo arregla fallos, y con dos versiones el mismo día hace falta un sufijo.
- **Solo el SHA del commit:** exacto, pero no se puede leer, comparar ni decir por teléfono.
- **El número en `package.json` o en el backend:** en producción solo llega `frontend/dist`, no `package.json`; y el frontend no puede leer un archivo del backend al compilar sin una ruta cruzada. Un archivo en la raíz lo leen los dos. Se quita `version` de `frontend/package.json` para que no haya un segundo número.
- **Herramientas que suben la versión solas** (por ejemplo, a partir del tipo de commit): una dependencia más para algo que se hace a mano una vez por versión.

## Consecuencias

**Positivas:**

- Usuarios, administradores y registro dicen la misma versión, y se puede comprobar sin entrar al servidor (`/api/salud`, el pie o Swagger).
- Con las etiquetas, saber qué cambió entre dos versiones es un `git log v1.9.0..v1.10.0`.
- No añade dependencias.

**Negativas:**

- Hay que acordarse de subir `VERSION`, escribir el registro de cambios y poner la etiqueta en cada versión.
- Un paquete hecho sin el archivo `VERSION` arranca como «desconocida». Se ve en el registro, en `/api/salud` y en Swagger, pero no impide la instalación.
