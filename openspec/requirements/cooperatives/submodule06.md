# Especificación de Requisitos - Módulo de Cooperativas

**Módulo:** Cooperativas  
**Submódulo:** 06 - Gestión de Precios y Tarifas  

> **Nota sobre numeración:** Los criterios de aceptación con nomenclatura decimal (por ejemplo, `CA-114.1`) corresponden a criterios nuevos incorporados tras aplicar correcciones y ajustes posteriores, manteniendo intacta la numeración original del resto del documento.

---

## RF-15: Gestión de Precios de Rutas Generales y Parámetros Tarifarios del Terminal

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador General gestionar el precio vigente y el historial de precios de las rutas generales mediante asignación de precio fijo individual o ajuste porcentual masivo con vista previa y redondeo comercial hacia arriba a múltiplos de `$0.05`. Además, debe mostrar en modo informativo los parámetros tarifarios nacionales y la tasa vigente de uso del Terminal Terrestre de Loja, sin permitir su edición desde la aplicación.

### Reglas de Negocio Específicas
* **RN-15.1 (Restricción de Acceso Administrativo y Navegación):** Solo los usuarios con rol `ADMIN_GENERAL` pueden gestionar precios de rutas generales desde el ítem de menú **"Precios generales"** (`/dashboard/precios-generales`). Los parámetros tarifarios nacionales y la tasa del terminal son informativos y no tienen operaciones de escritura para ningún rol. Las operaciones de escritura de precios de rutas realizadas por otros roles reciben HTTP 403.
* **RN-15.2 (Rango y Formato de Precio Fijo de Ruta):**
  * El precio fijo de una ruta debe ser estrictamente mayor a `$0.30` (valor mínimo permitido: `$0.35`) y como máximo `$99.95`.
  * Todo precio de ruta debe ser un **múltiplo exacto de `$0.05`** (ej.: `$0.35`, `$0.75`, `$1.90` son válidos; `$0.67`, `$2.99`, `$0.30`, `$100.00` son inválidos).
  * La interfaz admite únicamente dígitos y separador decimal (hasta 2 decimales), y tanto el frontend como el backend validan el rango y la regla de múltiplo de `$0.05`.
  * Una ruta recién creada sin precio asignado se muestra con el indicador **"Sin precio"** hasta que se registre su primer precio fijo.
* **RN-15.3 (Modalidades de Modificación de Precios de Rutas):** Existen exactamente dos modalidades para actualizar precios de rutas:
  1. **Precio fijo individual:** Se aplica a una ruta general específica. Es la única modalidad permitida para asignar el precio inicial de una ruta sin precio previo y también permite editar el precio vigente de una ruta general (activa o inactiva). Editar el precio de una ruta inactiva no la reactiva. El `ADMIN_GENERAL` no puede editar individualmente el precio fijo de rutas específicas de cooperativas (las supervisa en modo solo lectura). Admite un motivo u observación opcional (máximo 150 caracteres).
  2. **Ajuste porcentual masivo del terminal:** Al ser ejecutado por el `ADMIN_GENERAL`, aplica un porcentaje de incremento de forma simultánea a **todas las rutas activas con precio vigente del terminal, tanto generales como específicas pertenecientes a cooperativas activas**. Las rutas sin precio previo, las rutas inactivas y las rutas específicas pertenecientes a cooperativas desactivadas quedan excluidas automáticamente.
  * Las rutas inactivas conservan su precio e historial para consulta, admiten edición individual de precio fijo sin reactivarse y no participan en ajustes masivos.
* **RN-15.4 (Rango del Ajuste Porcentual Masivo):** El porcentaje de ajuste masivo debe ser estrictamente positivo dentro del rango permitido desde **`1%`** hasta **`200%`** (admite hasta 2 decimales).
* **RN-15.5 (Redondeo Comercial Hacia Arriba y Vista Previa Obligatoria):**
  * Antes de persistir un ajuste porcentual masivo, el sistema muestra un modal/tabla de **vista previa de solo lectura** con las columnas: `Ruta` (mostrando el alcance en el ajuste del terminal: badge `General` o nombre de la cooperativa), `Precio Actual`, `Calculado (+X%)` y `Precio Nuevo`.
  * Sobre cada precio calculado se aplica **siempre** el redondeo comercial hacia arriba al múltiplo de `$0.05` inmediato superior (`ceil(precio_calculado / 0.05) * 0.05`; por ejemplo: `$1.848` → `$1.85`, `$1.904` → `$1.95`, `$1.40` → `$1.40`). No se permite edición manual por fila dentro del ajuste masivo.
  * Las rutas sin precio vigente, inactivas o pertenecientes a cooperativas desactivadas se muestran en un aviso informativo como **omitidas**.
  * Si el precio resultante redondeado de una o más rutas supera el máximo permitido (`> $99.95`), esas filas se resaltan visualmente en estado de error en la vista previa y el sistema **bloquea la confirmación** (tanto en interfaz como en backend) hasta que se ingrese un porcentaje válido.
  * Si no existe ninguna ruta con precio vigente, el sistema impide ejecutar el ajuste porcentual masivo y muestra un mensaje informativo.
  * La vista previa incluye una versión o marca de los precios y del conjunto de rutas evaluado. La confirmación se rechaza si alguno de esos datos cambió después de generar la vista previa, y se solicita generar una nueva.
  * Cada ajuste masivo recibe un identificador único de operación. El backend rechaza reintentos con un identificador ya procesado para evitar aplicar dos veces el mismo ajuste.
  * Si el precio nuevo coincide con el precio actual después del redondeo, la fila se marca como **"Sin cambio"** y no crea un registro de historial. Si ninguna fila produce un cambio efectivo, la operación no se persiste ni genera un evento global.
* **RN-15.6 (Atomicidad, Historial de Precios y Reversión del Último Ajuste Masivo):**
  * Cada asignación fija, ajuste porcentual masivo o reversión se ejecuta dentro de una única transacción en base de datos, actualizando el precio vigente y registrando el historial de cada ruta afectada (precio anterior o `null` si es inicial, precio nuevo, tipo de cambio `FIJO`, `PORCENTAJE` o `REVERSION`, porcentaje aplicado si corresponde, motivo opcional, usuario responsable y fecha/hora).
  * En los ajustes masivos que producen al menos un cambio efectivo se registra un evento global para trazabilidad.
  * **Reversión (cancelación) del último ajuste masivo:** El `ADMIN_GENERAL` puede revertir únicamente el **último ajuste porcentual masivo no revertido** de su alcance (`GENERAL`). Antes de confirmar, el sistema muestra una **vista previa de reversión** indicando las rutas que volverán a su precio previo al ajuste y marcando como **omitidas con aviso** las rutas cuyo precio vigente haya sido modificado posteriormente (por precio fijo u otro cambio) para evitar sobrescribir ediciones posteriores. Al confirmar, restaura en una sola transacción únicamente las rutas elegibles, inserta un nuevo registro de historial con tipo `REVERSION` por cada ruta restaurada (sin borrar el historial previo) y marca el ajuste masivo original como revertido para impedir una segunda reversión. Si ninguna ruta resulta elegible para revertir, informa al usuario y no persiste cambios.
  * Cada ruta dispone de la acción **"Ver historial"** que abre un modal de solo lectura con la tabla cronológica (del más reciente al más antiguo) de todos sus cambios de precio.
* **RN-15.7 (Parámetros Tarifarios Nacionales y Tasa Informativa del Terminal):** El sistema mantiene precargados y visibles en modo solo lectura los siguientes valores normativos:
  1. **Tarifas preferenciales nacionales:** descuento del **50%** para *Tercera Edad*, *Persona con Discapacidad*, *Estudiantes* y *Menores de Edad*. Estudiantes y menores de edad son grupos independientes. La base normativa es el artículo 46 del Reglamento General a la Ley Orgánica de Transporte Terrestre, Tránsito y Seguridad Vial, junto con el artículo 48 de la Ley Orgánica de Transporte Terrestre, Tránsito y Seguridad Vial. [Reglamento, art. 46](https://www.gob.ec/sites/default/files/regulations/2019-12/REGLAMENTO_A_LA_LEY_DE_TRANSPORTE_TERRESTRE_TRANSITO_Y_SEGURIDAD_VIAL.pdf) · [Ley, art. 48](https://www.registrocivil.gob.ec/wp-content/uploads/2015/04/PUBLICO%20LEY%20ORGANICA%20DE%20TRANSPORTE%20TERRESTRE%20TRANSITO%20Y%20SEGURIDAD%20VIAL.pdf)
  2. **Tasa de ingreso al andén de salida del Terminal Terrestre Reina de El Cisne de Loja:** `$0.10` para pasajeros generales y `$0.05` para pasajeros con exoneración del 50%, conforme al artículo 42 de la Ordenanza Municipal 0017-2020. [Ordenanza 0017-2020, art. 42](https://www.loja.gob.ec/files/documentos/2020-07/ordenanza_no_0017.pdf)
  * Ningún rol puede editar, eliminar o desactivar estos parámetros desde BoletoYa. Los valores se actualizan únicamente mediante una modificación técnica controlada cuando cambie la normativa o la ordenanza aplicable.
  * La tasa del terminal es informativa y se cobra directamente al pasajero al ingresar al área de embarque. No se suma al precio de las reservas ni aplica a rutas que no utilizan el terminal.
  * **Nota para submódulo posterior (Reservas):** Durante el futuro proceso de reserva se mostrará el mensaje general: **"El precio del boleto no incluye impuestos o tasas aplicados por las políticas del Terminal"**. No se implementa en la interfaz de este submódulo.
* **RN-15.8 (Notificaciones a Pasajeros con Reservas Futuras — Enlace Documentado):**
  * **Cambio de precio fijo:** al actualizar el precio fijo de una ruta, se debe notificar (in-app y correo) únicamente a los usuarios pasajeros que cuenten con reservas futuras por efectuarse (estados `RESERVADO` o `CONFIRMADO` cuyo turno aún no ha partido) en algún turno de esa ruta.
  * **Ajuste porcentual masivo y reversión:** al confirmar un ajuste porcentual masivo o una reversión con cambios efectivos, se debe notificar (in-app y correo) a todos los usuarios pasajeros que cuenten con al menos una reserva futura por efectuarse (estados `RESERVADO` o `CONFIRMADO`) en cualquiera de las rutas que efectivamente cambiaron de precio.
  * **Exclusiones:** nunca se notifica a usuarios sin reservas, con reservas en estado `CANCELADO` o `EXPIRADO`, ni con viajes ya realizados. Tampoco se notifica a administradores de cooperativa en este submódulo.
  * **Implementación en este submódulo:** mientras no existan los módulos de turnos y reservas, la obtención de pasajeros afectados se delega al guard documentado (`TripReservationGuard`), cuya implementación por defecto devuelve una lista vacía sin bloquear la operación. Cuando se implemente el módulo de Reservas se sustituirá el guard para activar el envío real mediante `NotificationService` (resiliente a fallos de correo).
* **RN-15.9 (Auditoría):** Toda asignación o edición de precio fijo, ajuste porcentual masivo y reversión de ajuste masivo se registra en auditoría. También se registran los intentos rechazados o fallidos. Cada registro incluye usuario, rol, cooperativa cuando corresponda, fecha/hora, acción, módulo `PRECIOS_TARIFAS`, entidad afectada, resultado (`EXITOSA`, `RECHAZADA` o `ERROR`), motivo y, para modificaciones, valor anterior y valor nuevo. Los ajustes masivos y sus reversiones comparten un identificador de operación y no generan historiales parciales si la transacción se revierte.

### Criterios de Aceptación (Escenarios BDD)

**CA-104: Impedir ajuste porcentual masivo cuando ninguna ruta tiene precio previo**
* **Dado** que ninguna ruta general registrada tiene un precio vigente asignado.
* **Cuando** el Administrador General intenta aplicar un ajuste porcentual masivo.
* **Entonces** el sistema impide la operación y muestra el mensaje informativo: "No existen rutas con precio vigente para aplicar un ajuste porcentual".

**CA-105: Asignar precio fijo inicial válido a una ruta general**
* **Dado** que el Administrador General se encuentra en el submódulo "Precios generales" y visualiza una ruta general en estado "Sin precio".
* **Cuando** selecciona la acción "Asignar precio", ingresa un precio válido (mayor a `$0.30` y menor a `$100.00`) múltiplo de `$0.05` con un motivo opcional y confirma el registro.
* **Entonces** el sistema guarda el precio como precio vigente de la ruta, crea el primer registro en su historial con tipo "Fijo", muestra el mensaje "Precio actualizado exitosamente" y registra la acción en la auditoría.

**CA-106: Validar precio fijo fuera de rango permitido**
* **Dado** que el Administrador General se encuentra en el formulario de asignación o edición de precio fijo de una ruta general.
* **Cuando** ingresa un monto fuera del rango permitido (menor o igual a `$0.30` o mayor a `$99.95`) y hace clic en "Guardar".
* **Entonces** el sistema impide guardar y muestra el mensaje de error: "El precio debe estar entre $0.35 y $99.95".

**CA-107: Validar que el precio fijo sea múltiplo de `$0.05`**
* **Dado** que el Administrador General se encuentra en el formulario de asignación o edición de precio fijo de una ruta general.
* **Cuando** ingresa un valor que no es múltiplo exacto de `$0.05` y hace clic en "Guardar".
* **Entonces** el sistema impide guardar y muestra el mensaje de error: "El precio debe ser un múltiplo de $0.05 (ej. 0.75, 1.90)".

**CA-108: Previsualizar y aplicar ajuste porcentual masivo con redondeo comercial hacia arriba**
* **Dado** que existen rutas generales con precio vigente y al menos una ruta general sin precio asignado.
* **Cuando** el Administrador General selecciona "Ajuste porcentual", ingresa un valor permitido (entre `1%` y `+200%`) y genera la vista previa.
* **Entonces** el sistema muestra la tabla de vista previa con columnas `Ruta`, `Precio Actual`, `Calculado` y `Precio Nuevo` aplicando redondeo comercial hacia arriba a múltiplos de `$0.05` (`$1.25` → `$1.40` → `$1.40`; `$1.70` → `$1.904` → `$1.95`), muestra un aviso indicando que la ruta sin precio será omitida y, al confirmar, actualiza todas las rutas válidas en una sola transacción, registra el historial por ruta y guarda el evento global si existe al menos un cambio efectivo.

**CA-109: Bloquear ajuste porcentual masivo cuando alguna ruta queda fuera de rango**
* **Dado** que existen rutas generales con precio vigente.
* **Cuando** el Administrador General intenta aplicar un ajuste que genera un nuevo precio fuera del rango permitido (`$0.35` – `$99.95`) para alguna ruta, por ejemplo, un ajuste de `+100%` (resultando `$120.00 > $99.95`).  
* **Entonces** el sistema resalta las filas con error en la tabla de vista previa indicando que salen del rango permitido (`$0.35` – `$99.95`) y deshabilita el botón de confirmación, impidiendo aplicar el ajuste.

**CA-110: Validar rango del porcentaje en el ajuste masivo**
* **Dado** que el Administrador General abre el modal de ajuste porcentual masivo.
* **Cuando** ingresa un valor de porcentaje inválido (un valor menor a `1%` o mayor a `+200%`).
* **Entonces** el sistema impide generar la vista previa y muestra el mensaje de error: "El porcentaje debe estar entre 1% y +200%".

**CA-111: Consultar el historial de precios de una ruta general**
* **Dado** que una ruta general cuenta con múltiples cambios de precio registrados (fijos y porcentuales).
* **Cuando** el Administrador General pulsa "Ver historial" en la fila de dicha ruta.
* **Entonces** el sistema abre un modal con la tabla cronológica (del cambio más reciente al más antiguo) mostrando fecha/hora, precio anterior, precio nuevo, tipo de ajuste, porcentaje aplicado (si aplica), motivo y usuario responsable.

**CA-112: Aplicar ajuste porcentual masivo del terminal a rutas generales y específicas de cooperativas activas, omitiendo cooperativas desactivadas**
* **Dado** que existen rutas generales activas con precio, rutas específicas activas con precio de una cooperativa activa y una ruta específica activa con precio de una cooperativa desactivada.
* **Cuando** el Administrador General genera la vista previa de un ajuste porcentual masivo (por ejemplo `+10%`) y lo confirma.
* **Entonces** la vista previa muestra cada ruta elegible con su badge de alcance (`General` o nombre de la cooperativa), informa como omitida la ruta de la cooperativa desactivada y, al confirmar, actualiza únicamente las rutas generales y las rutas específicas de cooperativas activas en una sola transacción sin modificar la ruta de la cooperativa desactivada.

**CA-113: Notificar a pasajeros con reservas futuras ante un cambio de precio fijo (PENDIENTE)**
* **Dado** que una ruta tiene pasajeros con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`), un pasajero con reserva ya efectuada o cancelada y otros pasajeros sin reservas.
* **Cuando** el administrador autorizado guarda un nuevo precio fijo en esa ruta.
* **Entonces** el sistema notifica (in-app y por correo) únicamente a los pasajeros que tienen reservas futuras por efectuarse en algún turno de esa ruta, sin notificar a usuarios sin reservas, con reservas canceladas/expiradas ni con viajes ya realizados.

**CA-114: Notificar a pasajeros con reservas futuras ante un ajuste porcentual masivo (PENDIENTE)**
* **Dado** que existen pasajeros con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`) en rutas alcanzadas por un ajuste porcentual masivo, así como pasajeros sin reservas o con viajes ya realizados.
* **Cuando** el administrador confirma un ajuste porcentual masivo que produce cambios efectivos de precio.
* **Entonces** el sistema notifica (in-app y por correo) a todos los pasajeros que cuenten con al menos una reserva futura por efectuarse en cualquiera de las rutas que cambiaron de precio, sin notificar a pasajeros sin reservas, con viajes ya efectuados ni a administradores de cooperativa.

**CA-114.1: Revertir el último ajuste porcentual masivo con vista previa, omitiendo rutas modificadas posteriormente**
* **Dado** que existe un último ajuste porcentual masivo no revertido en el alcance correspondiente (`ADMIN_GENERAL` en el terminal o `ADMIN_COOPERATIVA` en sus rutas específicas) y que al menos una ruta afectada fue actualizada manualmente después de dicho ajuste mientras otras conservan el precio resultante del ajuste.
* **Cuando** el administrador pulsa la acción para revertir/cancelar el último ajuste masivo, revisa la vista previa de reversión y confirma la operación.
* **Entonces** la vista previa muestra las rutas que volverán a su precio anterior y marca con aviso como omitidas las rutas modificadas posteriormente; al confirmar, el sistema restaura en una sola transacción únicamente las rutas elegibles, registra un nuevo historial con tipo `Reversión` sin borrar el historial previo, marca el ajuste original como revertido para impedir una segunda reversión, muestra un mensaje de confirmación y registra la acción en la auditoría.

---

## RF-16: Gestión de Precios de Rutas Específicas y Tarifas por Cooperativa

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador de Cooperativa gestionar, desde el ítem de menú **"Precios y tarifas específicas"** (`/dashboard/tarifas`), los precios base e historial de sus rutas específicas ("Mis rutas"), consultar en modo solo lectura los precios vigentes e historiales de las rutas generales adoptadas y los parámetros globales del terminal, y administrar el catálogo de tarifas específicas de su cooperativa (descuentos por convenio/perfil y recargos por servicio especial como VIP). El Administrador General puede consultar administrativamente los precios de rutas específicas.

### Reglas de Negocio Específicas
* **RN-16.1 (Restricción de Acceso, Pertenencia y Cooperativa Activa):**
  * Solo los usuarios con rol `ADMIN_COOPERATIVA` pertenecientes a una cooperativa activa pueden gestionar precios de sus rutas específicas y tarifas propias desde **"Precios y tarifas específicas"**.
  * La pertenencia a la cooperativa se valida siempre en el backend con `current_user.cooperativa_id`, nunca confiando en IDs enviados por el frontend. Intentar consultar o modificar precios o tarifas de otra cooperativa devuelve HTTP 403.
  * Si la cooperativa está desactivada, la interfaz oculta las secciones de gestión y muestra únicamente el mensaje de cooperativa desactivada (misma experiencia que RN-13.9). En el backend se conserva toda su información histórica y se permite únicamente consulta en modo solo lectura; cualquier operación de escritura devuelve HTTP 403.
* **RN-16.2 (Estructura de la Pantalla):** La vista se organiza en dos pestañas principales:
  1. **Precios de rutas:**
     * **Rutas generales adoptadas (solo lectura):** Muestra las rutas generales adoptadas por la cooperativa junto a su precio vigente definido por el Administrador General (o "Sin precio") y su historial en modo solo lectura, sin acciones de edición.
     * **Mis rutas (rutas específicas):** Permite asignar/editar precio fijo individual, aplicar ajuste porcentual masivo y consultar historial por ruta. El `ADMIN_GENERAL` visualiza estos precios agrupados por cooperativa en una sección de solo lectura debajo de las rutas generales en `/dashboard/precios-generales` (con acceso a "Ver historial", sin acciones de edición).
  2. **Tarifas:**
     * **Tarifas de Ley y Tasa del Terminal (solo lectura):** Muestra las tarifas nacionales vigentes por grupo y la tasa informativa del Terminal de Loja (`$0.10` para pasajeros generales y `$0.05` para exonerados) sin botones de edición, desactivación ni eliminación.
     * **Tarifas propias de la cooperativa:** Listado con creación, edición y activación/desactivación (baja lógica) de tarifas específicas.
* **RN-16.3 (Reglas Compartidas de Precios de Rutas Específicas):**
  * Los precios de las rutas específicas de la cooperativa se rigen exactamente por las mismas reglas definidas en **RN-15.2 a RN-15.6**: rango de `$0.35` a `$99.95`, múltiplos exactos de `$0.05`, ajuste porcentual masivo positivo entre `1%` y `200%` con vista previa de solo lectura, redondeo comercial hacia arriba a múltiplos de `$0.05`, omisión de rutas sin precio o inactivas, bloqueo si alguna fila supera el máximo (`> $99.95`), control de concurrencia, idempotencia, reversión con vista previa del último ajuste masivo propio no revertido (omitiendo rutas modificadas posteriormente), historial por ruta (incluyendo tipo `REVERSION`) y exclusión de filas sin cambio efectivo.
  * El ajuste porcentual masivo y la reversión de una cooperativa afectan **exclusivamente** a las rutas específicas pertenecientes a dicha cooperativa, nunca a rutas generales ni a rutas de otras cooperativas.
* **RN-16.4 (Campos y Validaciones de Tarifas Específicas de Cooperativa):**
  * **Nombre (obligatorio):** Máximo 80 caracteres, no puede quedar vacío ni contener solo espacios (se recortan espacios sobrantes). Debe ser **único dentro de la misma cooperativa** (insensible a mayúsculas/minúsculas). Otras cooperativas pueden registrar tarifas con el mismo nombre sin conflicto.
  * **Tipo de ajuste (obligatorio):** `DESCUENTO` o `RECARGO`.
  * **Porcentaje (obligatorio):** Modalidad única en porcentaje numérico positivo (sin necesidad de ingresar signo; el sistema aplica automáticamente el signo `-` para `DESCUENTO` y `+` para `RECARGO` tanto en la visualización como en el cálculo futuro):
    * Para `DESCUENTO`: entero o decimal entre **`1%` y `100%`** (hasta 2 decimales).
    * Para `RECARGO`: entero o decimal entre **`1%` y `200%`** (hasta 2 decimales).
  * **Requiere verificación (obligatorio):** Booleano (`Sí` / `No`, por defecto `No`). Indica si el pasajero deberá presentar respaldo o validación (ej. carné universitario, credencial deportiva) en futuros módulos o en ventanilla.
  * **Condiciones (opcional):** Texto descriptivo de las condiciones de aplicación (máximo 200 caracteres).
  * **Estado:** `Activa` por defecto al crearse; se cambia mediante baja lógica / reactivación (`is_active`).
  * Las tarifas inactivas no se aplican a nuevas reservas, conservan su nombre reservado y no pueden eliminarse físicamente. Pueden editarse o reactivarse por un administrador de su cooperativa, aplicando nuevamente todas las validaciones.
  * **Notificación al desactivar una tarifa (Enlace Documentado):** al desactivar una tarifa propia de cooperativa (`is_active = false`), tras confirmar el modal de desactivación el sistema notifica (in-app y correo, mediante `TripReservationGuard` + `NotificationService`) a los pasajeros que cuenten con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`) asociadas a esa tarifa, sin cancelar sus reservas existentes.
* **RN-16.5 (Alcance del Registro de Tarifas y Recordatorio para Reservas):**
  * Este submódulo cubre exclusivamente la gestión y persistencia de precios y tarifas. La verificación documental de pasajeros y el cálculo final sobre reservas corresponden a submódulos posteriores.
  * **Recordatorio para submódulo posterior (Reservas):** cuando se implemente el módulo de Reservas, al seleccionar una tarifa que requiera verificación (`requires_verification = true`) o una tarifa preferencial nacional del 50%, la interfaz deberá indicar al pasajero que debe presentar la documentación de respaldo en ventanilla para aplicar la tarifa seleccionada. No se incluye interfaz adicional en este submódulo.
* **RN-16.6 (Auditoría):** Todas las operaciones sobre precios de rutas específicas (fijo y ajuste porcentual masivo) y sobre tarifas propias de cooperativa (creación, edición, activación y desactivación) se registran en auditoría, incluidos los intentos rechazados y fallidos. Cada registro conserva usuario, rol, cooperativa, fecha/hora, acción, módulo `PRECIOS_TARIFAS`, entidad afectada, resultado (`EXITOSA`, `RECHAZADA` o `ERROR`), motivo y valores anterior y nuevo cuando corresponda. Los cambios masivos usan un identificador común y no dejan registros parciales si la transacción se revierte.

### Criterios de Aceptación (Escenarios BDD)

**CA-115: Visualizar precios de rutas adoptadas en solo lectura y rutas específicas editables**
* **Dado** que el Administrador de Cooperativa accede al ítem de menú "Precios y tarifas específicas" con su cooperativa activa.
* **Cuando** carga la pestaña "Precios de rutas".
* **Entonces** el sistema muestra las rutas generales adoptadas con su precio vigente e historial en modo solo lectura (sin controles de edición) y, por separado, las rutas específicas de su cooperativa con acciones de asignación/edición de precio fijo, ajuste porcentual masivo e historial.

**CA-116: Asignar precio fijo a ruta específica de la cooperativa**
* **Dado** que la cooperativa cuenta con rutas específicas registradas.
* **Cuando** el Administrador de Cooperativa asigna un precio fijo válido (entre `$0.35` y `$99.95` y múltiplo de `$0.05`) a una ruta.
* **Entonces** el sistema guarda el precio como precio vigente de la ruta, crea el primer registro en su historial con tipo "Fijo", muestra el mensaje "Precio actualizado exitosamente" y registra la acción en la auditoría.

**CA-117: Aplicar ajuste porcentual masivo a rutas específicas de la cooperativa**
* **Dado** que la cooperativa cuenta con rutas específicas registradas (con precio vigente y al menos una sin precio y otra inactiva).
* **Cuando** el Administrador de Cooperativa ejecuta un ajuste porcentual masivo válido (entre `1%` y `200%`) desde la vista previa.
* **Entonces** el sistema aplica el ajuste únicamente a las rutas específicas activas con precio vigente, usando redondeo comercial hacia arriba a múltiplos de `$0.05`, omite las rutas sin precio o inactivas, registra un único evento de auditoría para el ajuste masivo y no modifica rutas generales ni de otras cooperativas.

**CA-118: Visualizar tarifas nacionales y tasa del terminal en modo solo lectura**
* **Dado** que el Administrador de Cooperativa accede a la pestaña "Tarifas" de "Precios y tarifas específicas".
* **Cuando** visualiza la sección de parámetros globales.
* **Entonces** el sistema muestra las tarifas preferenciales nacionales (con sus porcentajes vigentes) y la Tasa del Terminal de Loja en modo estrictamente solo lectura, sin botones de edición, desactivación ni eliminación.

**CA-119: Registrar una tarifa específica de cooperativa tipo Descuento**
* **Dado** que el Administrador de Cooperativa se encuentra en la pestaña "Tarifas" y pulsa "Nueva tarifa".
* **Cuando** ingresa un nombre válido (entre 1 y 80 caracteres), selecciona tipo "Descuento", escribe porcentaje válido (entre 1% y 100% y hasta 2 decimales), opcionalmente marca "Requiere Verificación", ingresa condiciones y confirma el registro.
* **Entonces** el sistema registra la tarifa en estado "Activa", la muestra con indicador `-`, muestra "Tarifa registrada exitosamente" y registra la operación en auditoría.

**CA-120: Registrar una tarifa específica de cooperativa tipo Recargo**
* **Dado** que el Administrador de Cooperativa se encuentra en el formulario de nueva tarifa.
* **Cuando** ingresa un nombre válido (entre 1 y 80 caracteres), selecciona tipo "Recargo", escribe porcentaje válido (entre 1% y 200% y hasta 2 decimales) y confirma el registro.
* **Entonces** el sistema registra la tarifa en estado "Activa", la muestra con indicador `+`, muestra "Tarifa registrada exitosamente" y registra la operación en auditoría.

**CA-121: Validar rangos de porcentaje según el tipo de ajuste de tarifa**
* **Dado** que el Administrador de Cooperativa registra o edita una tarifa propia.
* **Cuando** selecciona tipo "Descuento" e ingresa un porcentaje menor a `1` o mayor a `100`, o selecciona tipo "Recargo" e ingresa un porcentaje menor a `1` o mayor a `200`.
* **Entonces** el sistema impide guardar y muestra el mensaje de error correspondiente ("El porcentaje de descuento debe estar entre 1% y 100%" o "El porcentaje de recargo debe estar entre 1% y 200%").

**CA-122: Validar unicidad del nombre de tarifa por cooperativa**
* **Dado** que la cooperativa ya tiene registrada una tarifa con determinado nombre.
* **Cuando** el Administrador de Cooperativa intenta registrar otra tarifa con el mismo nombre.
* **Entonces** el sistema impide el registro y muestra el mensaje de error: "Ya existe una tarifa con este nombre en su cooperativa".

**CA-123: Permitir el mismo nombre de tarifa en cooperativas distintas**
* **Dado** que otra cooperativa ya registró una tarifa con determinado nombre.
* **Cuando** el Administrador de Cooperativa registra una tarifa con el mismo nombre.
* **Entonces** el sistema registra la tarifa exitosamente sin conflicto.

**CA-124: Editar, desactivar y reactivar una tarifa específica de cooperativa**
* **Dado** que el Administrador de Cooperativa visualiza una tarifa propia en estado "Activa".
* **Cuando** edita sus campos permitidos con datos válidos y posteriormente la desactiva y la vuelve a activar confirmando cada operación.
* **Entonces** el sistema persiste cada cambio mediante actualización y borrado lógico (`is_active`), muestra un mensaje de confirmación en cada operación y registra cada acción en la auditoría.

**CA-125: Bloquear la gestión de precios y tarifas en la interfaz cuando la cooperativa está desactivada**
* **Dado** que la cooperativa del Administrador de Cooperativa se encuentra en estado "Desactivada".
* **Cuando** intenta acceder al submódulo "Precios y tarifas específicas".
* **Entonces** el sistema oculta las secciones de gestión y muestra únicamente el mensaje "Cooperativa desactivada" indicando que el Administrador General ha deshabilitado su cooperativa, mientras en el backend la información histórica propia y de las rutas generales adoptadas permanece disponible únicamente en modo solo lectura.

**CA-126: Notificar a pasajeros con reservas futuras al desactivar una tarifa de cooperativa (PENDIENTE)**
* **Dado** que una tarifa propia de la cooperativa tiene pasajeros con reservas futuras vigentes (`RESERVADO` o `CONFIRMADO`) que la seleccionaron.
* **Cuando** el Administrador de Cooperativa desactiva la tarifa y confirma el modal de desactivación.
* **Entonces** el sistema desactiva la tarifa mediante baja lógica, conserva vigentes las reservas existentes sin cancelarlas y notifica (in-app y correo) únicamente a los pasajeros con reservas futuras vigentes asociadas a dicha tarifa.

---

## Verificaciones cubiertas únicamente con pruebas unitarias (sin caso de prueba manual)

* Rechazo desde el backend con HTTP 403 cuando un usuario sin rol `ADMIN_GENERAL` intenta modificar precios de rutas generales (RN-15.1).
* Verificación de que ningún endpoint permite editar, eliminar o desactivar los parámetros tarifarios nacionales o la tasa informativa del terminal (RN-15.7).
* Rechazo desde el backend con HTTP 403 cuando un `ADMIN_COOPERATIVA` intenta asignar precios o modificar tarifas pertenecientes a otra cooperativa o modificar una ruta general adoptada (RN-16.1, RN-16.2).
* Verificación de que un `ADMIN_COOPERATIVA` puede consultar en solo lectura el precio e historial de las rutas generales adoptadas y de que un `ADMIN_GENERAL` puede consultar administrativamente los precios de rutas específicas sin modificarlos desde ese flujo.
* Validación en backend de la regla de múltiplo exacto de `$0.05` y rango `$0.35` – `$99.95` usando aritmética decimal (`Decimal`) sin errores de punto flotante (RN-15.2).
* Atomicidad transaccional del ajuste porcentual masivo: si alguna ruta supera el rango permitido (`> $99.95`), ninguna ruta se actualiza ni se crea historial parcial (RN-15.5, RN-15.6).
* Rechazo de una confirmación masiva cuando cambian los precios o el conjunto de rutas después de la vista previa, y rechazo de identificadores de operación ya procesados (RN-15.5).
* Reversión del último ajuste masivo por alcance (`GENERAL` / `COOPERATIVA`): validación de que solo se puede revertir el último ajuste no revertido, rechazo de doble reversión, omisión de rutas modificadas posteriormente sin sobrescribirlas, preservación inmutable del historial previo con nuevo registro tipo `REVERSION` e invocación de `TripReservationGuard` + `NotificationService` sobre rutas restauradas (RN-15.6, RN-15.8, RN-16.3).
* Ausencia de historial y evento global cuando todas las filas de un ajuste terminan sin cambio efectivo después del redondeo (RN-15.5, RN-15.6).
* Unicidad del nombre de tarifa por cooperativa insensible a mayúsculas/minúsculas y espacios sobrantes respaldada por índice único en PostgreSQL (RN-16.4).
* Conservación del nombre de una tarifa inactiva, exclusión de tarifas inactivas en nuevas reservas y validación completa al reactivarlas (RN-16.4).
* Auditoría de operaciones exitosas, rechazadas y fallidas con valores anterior y nuevo, sin datos sensibles (RN-15.9, RN-16.6).
* Exclusión de rutas específicas pertenecientes a cooperativas desactivadas en el ajuste porcentual masivo del `ADMIN_GENERAL` (RN-15.3, CA-112).
* Invocación al enlace `TripReservationGuard` + `NotificationService` (validada con guard simulado) en cambio de precio fijo, ajuste porcentual masivo con cambios efectivos y desactivación de tarifa de cooperativa, notificando únicamente a pasajeros con reservas futuras y nunca a `ADMIN_COOPERATIVA` (RN-15.8, RN-16.4, CA-113, CA-114, CA-125).
* Etiqueta actualizada en navegación lateral y especificación de acceso por rol: **"Precios y tarifas específicas"** para `ADMIN_COOPERATIVA`.
