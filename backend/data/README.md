# Datos locales de BoletoYa

Después de [configurar el backend y aplicar las migraciones](../../README.md#3-configurar-el-backend), ejecute los comandos desde `backend` con el entorno virtual activo y PostgreSQL local.

## Obligatorio en una base nueva

| Orden | Archivo y comando | Qué hace |
| --- | --- | --- |
| 1 | [seed_localities.py](seed_localities.py) · `python -m data.seed_localities` | Inserta las localidades que falten de las 123 iniciales. |
| 2 | [seed_users.py](seed_users.py) · `python -m data.seed_users` | Crea siete usuarios base y hasta tres administradores de cooperativa. Conserva las cuentas existentes. |

**Primer acceso.** Use el correo de la cuenta con rol `ADMIN_GENERAL` en [catalogs/users.py](catalogs/users.py). Las cuentas creadas en una misma ejecución comparten la contraseña local de `SEED_USER_PASSWORD` en `backend/.env`. Si está vacía, el comando la solicita sin mostrarla. Use al menos ocho caracteres, una mayúscula, una minúscula y un número.

### Completar los 10 usuarios

Si la base está vacía, es normal que queden tres cuentas pendientes. Si planea generar turnos de prueba, revise primero los [siete identificadores de la muestra de Loja](LOJA.md#requisitos-de-la-muestra-opcional).

[Inicie la aplicación](../../README.md#6-ejecutar-la-aplicación) e ingrese como administrador general. Para completar las cuentas, registre estas tres cooperativas con el nombre indicado y manténgalas activas.

| Nombre registrado en el catálogo | Administrador que se creará |
| --- | --- |
| Cooperativa de Transporte Internacional Nambija | admin.nambija@example.com |
| SANTA | admin.santa@example.com |
| Union Yanzatza | admin.yantzaza@example.com |

Vuelva a ejecutar `python -m data.seed_users`. Cada cuenta nueva recibe los roles `ADMIN_COOPERATIVA` y `PASAJERO` y queda vinculada por nombre a su cooperativa. Si hay un conflicto de identidad o asignación, la carga se detiene.

## Opcional para probar rutas y turnos

[seed_loja.py](seed_loja.py) prepara rutas de ida y retorno, adopciones, precios, buses, frecuencias, turnos y asientos para 30 días desde mañana. Requiere las siete cooperativas con los nombres e identificadores de [OPERATORS](catalogs/loja_catalog.py). El script no crea cooperativas.

| Comando | Efecto |
| --- | --- |
| `python -m data.seed_loja` | Simula la carga y revierte las filas. Las secuencias de PostgreSQL pueden avanzar. |
| `python -m data.seed_loja --apply` | Guarda los cambios tras validar la flota, los asientos y las búsquedas. |

**Antes de usar `--apply`**, revise [LOJA.md](LOJA.md). La carga puede cambiar precios y estados de cooperativas.

## Opcional para verificar datos existentes

Estos comandos son de solo lectura. Ejecútelos después de cargar los datos que desea comprobar.

| Archivo y comando | Qué comprueba |
| --- | --- |
| [checks/users.py](checks/users.py) · `python -m data.checks.users` | Estado y roles de las diez cuentas y asignación de los tres administradores. Añada `--strict` para exigir todos los roles iniciales. |
| [checks/loja.py](checks/loja.py) · `python -m data.checks.loja` | Flota, asientos y oferta pública de los 48 trayectos para mañana. Use `--date AAAA-MM-DD` para otra fecha con turnos generados. |

## Archivos de apoyo

Los comandos anteriores importan estos archivos automáticamente.

| Archivo | Función |
| --- | --- |
| [catalogs/localities_loja.json](catalogs/localities_loja.json) | Define las localidades iniciales. El Cisne se agrega con la muestra de Loja. |
| [catalogs/users.py](catalogs/users.py) | Define los usuarios, sus roles y las tres asignaciones. |
| [catalogs/loja_catalog.py](catalogs/loja_catalog.py) | Define cooperativas, recorridos, paradas, precios y horarios de ejemplo. |
| [support/fleet.py](support/fleet.py) | Genera placas y asigna marcas a los buses de prueba. |
| [support/loja_schedule.py](support/loja_schedule.py) | Calcula salidas, retornos y rotaciones de buses. |
| [support/loja_repository.py](support/loja_repository.py) | Consulta y guarda la muestra en PostgreSQL y verifica la continuidad de la flota. |
| [support/read_only.py](support/read_only.py) | Abre la sesión de solo lectura para las verificaciones. |
| [support/trip_checks.py](support/trip_checks.py) | Comprueba precios, operadoras y mapas de asientos en la búsqueda pública. |
