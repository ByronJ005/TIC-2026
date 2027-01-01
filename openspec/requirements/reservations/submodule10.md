# Especificación de Requisitos - Módulo de Reservas

**Módulo:** Reservas  
**Submódulo:** 10 - Creación y visualización de reservas  

---

## Convenciones del Submódulo

* **Continuidad con Submódulo 09:** extiende la vista **"Reservas"** (`/dashboard/reservas`) habilitando la selección interactiva de asientos en el paso **`2. Asientos`**, el paso **`3. Ocupantes y confirmación`** (basado en la estructura de `code.html` y adaptado al sistema de diseño Soft Pop y datos reales del proyecto) y la pestaña **`Historial`** en modo consulta.
* **Acceso autenticado y roles combinados:** las operaciones de creación y consulta de reservas propias (`POST /api/v1/reservas`, `GET /api/v1/reservas/mias`) requieren usuario autenticado con rol `PASAJERO` y no filtran por `current_user.cooperativa_id`, permitiendo que usuarios con roles combinados reserven y consulten sus reservas en cualquier cooperativa activa.
* **Concurrencia y tiempo real:** la selección en el croquis no bloquea asientos de forma previa; la integridad se garantiza mediante bloqueo pesimista transaccional en PostgreSQL (`SELECT ... FOR UPDATE` ordenado ascendentemente por número de asiento) y actualización en tiempo real del croquis mediante Server-Sent Events (SSE) por turno.
* **Liberación automática:** las reservas en estado `RESERVADA` que superan su plazo límite de pago (`payment_closes_at`, fijado en `10` minutos antes de la salida según `CIERRE_PAGO_MINUTOS`) transicionan automáticamente a `EXPIRADA` y liberan sus asientos a `DISPONIBLE` mediante un proceso idempotente ejecutado tanto de forma periódica en `lifespan` como bajo demanda.
* **Estrategia de pruebas:** las validaciones de formato ya cubiertas en submódulos previos (estructura de cédula ecuatoriana, pasaporte, nombres, correo electrónico, elegibilidad de turnos y bloqueo defensivo de turnos sin precio configurado) se cubren mediante pruebas unitarias y de integración automatizadas; los criterios de aceptación de este documento se concentran en los comportamientos clave e indispensables propios de este submódulo.

---

## RF-25: Creación de reservas

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir a los pasajeros autenticados seleccionar uno o varios asientos disponibles de un turno elegible, registrar los datos de cada ocupante y la tarifa aplicable por boleto, validar atómicamente la disponibilidad al confirmar y emitir la reserva con su comprobante digital y notificación in-app.

### Reglas de Negocio Específicas

* **RN-25.1 (Selección Interactiva, Límite por Transacción y No Bloqueo Previo):**
  * En el paso **`2. Asientos`** el pasajero puede seleccionar y deseleccionar únicamente asientos en estado `DISPONIBLE`, con un mínimo de `1` y un máximo de `6` asientos por transacción. Si desea reservar más de `6` asientos, debe completar la reserva actual y realizar un nuevo proceso.
  * El panel lateral de resumen muestra los asientos elegidos, el contador de plazas, el aviso explícito de que seleccionar no bloquea los asientos hasta registrar la reserva y el botón **"Continuar a ocupantes"** (habilitado solo con al menos `1` asiento seleccionado).
* **RN-25.2 (Datos de Ocupantes, Autocompletado y Duplicados):**
  * En el paso **`3. Ocupantes y confirmación`** se genera un formulario por cada asiento seleccionado.
  * El primer ocupante (**titular**) ofrece la opción de autocompletar sus datos desde el perfil del usuario autenticado (`first_name`, `last_name`, `document_type`, `document_number`, `email`, `phone`). El **teléfono celular del titular es obligatorio** (`10` dígitos numéricos); si el usuario no lo tiene registrado en su perfil, debe ingresarlo antes de confirmar.
  * Para los demás ocupantes (**acompañantes**) se solicitan nombres, apellidos y documento de identidad, soportando tanto **`CEDULA`** ecuatoriana como **`PASAPORTE`**.
  * No se permite registrar el mismo tipo y número de documento (`document_type`, `document_number`) en más de un ocupante dentro de la misma reserva.
* **RN-25.3 (Tarifas por Ocupante, Redondeo, Congelamiento y Tasa del Terminal):**
  * Para cada ocupante el pasajero elige una tarifa entre: **Tarifa Regular** (`0%` sobre el precio efectivo del turno), **Tarifas Preferenciales Nacionales** (`50%` de descuento) y **tarifas activas de tipo `DESCUENTO`** pertenecientes a la cooperativa del turno (las tarifas inactivas o de tipo `RECARGO` no aparecen en el selector).
  * Cuando el pasajero selecciona una tarifa preferencial nacional o una tarifa de cooperativa marcada con `requires_verification = true`, la interfaz muestra de forma inmediata un aviso informativo indicando que deberá presentar la documentación de respaldo correspondiente en ventanilla (incluyendo las condiciones configuradas si existen).
  * El precio de cada boleto se calcula aplicando el porcentaje de descuento sobre el precio efectivo del turno y redondeando hacia arriba al múltiplo inmediato de `$0.05`, congelando el monto y el detalle de la tarifa en la reserva para que cambios posteriores de precios o tarifas no alteren boletos ya registrados.
  * La tasa de ingreso al andén del terminal **no se suma** al total de la reserva; el resumen final muestra un aviso informativo indicando que el valor a pagar en ventanilla corresponde únicamente al pasaje y no incluye tasas de ingreso a los terminales.
  * Como validación defensiva, el backend rechaza el registro si el turno carece de precio configurado (`effective_price = null`).
* **RN-25.4 (Concurrencia, ventana de venta y límite de intentos):**
  * Cada pasajero puede intentar registrar una reserva hasta el límite configurado para el período. Véase «Pruebas unitarias pendientes».
  * Dentro de una transacción en PostgreSQL, el sistema expira previamente reservas vencidas del turno, bloquea las filas de los asientos solicitados en `TripSeat` mediante `SELECT ... FOR UPDATE` ordenado ascendentemente por número de asiento, y verifica simultáneamente que el turno siga en estado efectivo `PROGRAMADO`, con bus asignado, ruta y cooperativa activas, precio configurado, ventana de venta en línea abierta (`can_sell_online = true`) y todos los asientos solicitados en estado `DISPONIBLE`.
  * Si uno o más asientos ya no están disponibles, la transacción se revierte sin crear reservas parciales, responde HTTP `409` identificando los asientos en conflicto y la interfaz actualiza el croquis para que el usuario ajuste su selección.
* **RN-25.5 (Persistencia, Confirmación y Notificación In-App):**
  * Al completarse la transacción, el sistema genera un código único de reserva, persiste la reserva en estado **`RESERVADA`** con plazo límite de pago `payment_closes_at` (`10` minutos antes de la salida según `CIERRE_PAGO_MINUTOS`), actualiza los asientos seleccionados a estado **`RESERVADO`**, emite el evento SSE del turno, muestra el mensaje de éxito junto al comprobante digital y registra una **notificación in-app** para el pasajero con el código y el plazo límite de pago.

### Criterios de Aceptación (Escenarios BDD)

**CA-167: Seleccionar asientos hasta el límite permitido y registrar reserva exitosa con tarifas y avisos normativos**
* **Dado** que un usuario autenticado con rol `PASAJERO` visualiza el paso **`2. Asientos`** de un turno elegible con precio configurado, asientos en estado `DISPONIBLE`, tarifas preferenciales nacionales y al menos una tarifa activa de descuento de la cooperativa (incluyendo verificación requerida).
* **Cuando** selecciona una cantidad de asientos disponibles dentro del rango permitido (`1` a `6`), observa el aviso de no bloqueo previo, avanza al paso **`3. Ocupantes y confirmación`**, completa los datos del titular (utilizando el autocompletado de perfil y asegurando un teléfono válido), ingresa los datos válidos de los acompañantes con documentos distintos, asigna a cada ocupante una tarifa disponible (combinando tarifa regular y una tarifa que requiere verificación) y pulsa **"Registrar reserva"**.
* **Entonces** el sistema muestra el aviso informativo de documentación de respaldo en ventanilla para las tarifas que lo exigen, calcula cada boleto aplicando el descuento sobre el precio efectivo del turno redondeado hacia arriba al múltiplo de `$0.05` sin sumar tasas del terminal (mostrando el aviso de exclusión de tasas de terminales), registra la reserva en estado **`RESERVADA`** con código único y plazo límite de pago (`10` minutos antes de la salida), marca los asientos seleccionados como `RESERVADO`, muestra el mensaje de éxito junto al comprobante digital y registra una notificación **in-app** para el pasajero.

**CA-168: Impedir el registro al incumplir límite de asientos, teléfono obligatorio del titular o unicidad de documento en la reserva**
* **Dado** que un usuario autenticado con rol `PASAJERO` se encuentra en el proceso de reserva de un turno elegible.
* **Cuando** intenta seleccionar más de `6` asientos en la misma transacción, o intenta registrar la reserva omitiendo el teléfono obligatorio del titular, o ingresa el mismo tipo y número de documento en dos o más ocupantes dentro de la misma reserva.
* **Entonces** el sistema impide completar la operación (y el backend rechaza cualquier solicitud inválida con HTTP `422`), mantiene los asientos sin reservar y muestra un mensaje claro indicando la regla incumplida.

**CA-169: Evitar que dos pasajeros reserven el mismo asiento**
* **Dado** que dos pasajeros han seleccionado al menos un asiento en común de un turno elegible y se encuentran en **«3. Ocupantes y confirmación»**.
* **Cuando** ambos pulsan **«Registrar reserva»** al mismo tiempo.
* **Entonces** solo se registra una reserva. Al otro pasajero se le indican los asientos que dejaron de estar disponibles y se le muestra el croquis actualizado. Ningún asiento queda reservado a su nombre por ese intento.

---

## RF-26: Visualización de estado de reserva

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al pasajero visualizar el estado de su reserva como **`RESERVADA`** una vez finalizado el proceso tanto en el comprobante inmediato como en la pestaña **"Historial"**, actualizar en tiempo real el croquis de asientos diferenciando visualmente los asientos reservados de los ya confirmados, y liberar automáticamente las reservas no confirmadas al vencer su plazo límite de pago.

### Reglas de Negocio Específicas

* **RN-26.1 (Comprobante Inmediato y Pestaña "Historial" en Modo Consulta):**
  * Inmediatamente tras registrar la reserva, el pasajero visualiza su comprobante digital con estado **`RESERVADA`**, código único, datos del turno, lista de ocupantes con asiento y tarifa aplicada, total a pagar, plazo límite en ventanilla (`payment_closes_at`), aviso de exclusión de tasas de terminal y acciones rápidas para **"Ver croquis actualizado"** e **"Ir a Mis reservas"**.
  * La pestaña **"Historial"** lista las reservas del usuario autenticado en orden cronológico descendente de creación mostrando código, estado (`RESERVADA`, `CONFIRMADA`, `CANCELADA`, `EXPIRADA`), cooperativa, ruta, fecha y hora de salida, asientos asignados, total y plazo límite de pago (sin acción de cancelación manual en este submódulo).
* **RN-26.2 (Actualización en Tiempo Real del Croquis y Diferenciación Visual):**
  * El croquis de asientos del paso **`2. Asientos`** mantiene una suscripción SSE (`GET /api/v1/catalogo/turnos/{trip_id}/asientos/stream`) para reflejar en tiempo real, sin recargar la página, los asientos que pasan a `RESERVADO` o vuelven a `DISPONIBLE`.
  * La paleta visual (compatible con modo claro y oscuro) diferencia los cinco estados: **`Disponible`**, **`Seleccionado`**, **`Reservado`** (color diferenciado de los ya confirmados), **`Confirmado`** (`VENDIDO`) y **`No disponible`** (`BLOQUEADO`). Si un asiento que otro usuario tenía preseleccionado pasa a `RESERVADO` en tiempo real, se retira automáticamente de su selección local informándole el cambio.
* **RN-26.3 (Liberación Automática de Reservas Vencidas):**
  * Toda reserva en estado `RESERVADA` cuyo instante `payment_closes_at` sea menor o igual a la hora actual (hora Ecuador / UTC) cambia automáticamente a estado **`EXPIRADA`** mediante un proceso idempotente ejecutado tanto periódicamente en el ciclo `lifespan` del backend como bajo demanda antes de consultar el croquis, crear una reserva o consultar el historial.
  * Al expirar la reserva, sus asientos asociados que permanezcan en estado `RESERVADO` vuelven a estado **`DISPONIBLE`**, se emite el evento SSE para refrescar en tiempo real el croquis del turno y se registra una notificación **in-app** informando al pasajero que su reserva expiró por vencimiento del plazo de pago.

### Criterios de Aceptación (Escenarios BDD)

**CA-170: Visualizar el estado "Reservada" en comprobante e Historial y reflejar cambios del croquis en tiempo real**
* **Dado** que un pasajero ha registrado exitosamente una reserva sobre un turno elegible mientras otro usuario mantiene abierto el paso **`2. Asientos`** del mismo turno (el cual también contiene asientos previamente `VENDIDO` y `BLOQUEADO`).
* **Cuando** finaliza el registro de la reserva y el pasajero revisa el comprobante inmediato, navega a la pestaña **"Historial"** y consulta el croquis del turno.
* **Entonces** el comprobante y el registro en **"Historial"** muestran la reserva en estado **`RESERVADA`** con su código único, asientos, total y plazo límite de pago; simultáneamente, el croquis de asientos de ambos usuarios se actualiza en tiempo real sin recargar la página marcando los asientos recién reservados con el color de **`Reservado`**, claramente diferenciado de los estados **`Disponible`**, **`Seleccionado`**, **`Confirmado`** y **`No disponible`**.

**CA-171: Liberar automáticamente los asientos y actualizar el estado al vencer el plazo de pago**
* **Dado** que existe una reserva vigente en estado **`RESERVADA`** cuyos asientos figuran como `RESERVADO` en el croquis del turno y su plazo límite de pago (`payment_closes_at`) se cumple sin haber sido confirmada en ventanilla.
* **Cuando** se ejecuta el proceso automático de expiración (periódico o bajo demanda al consultar el croquis o el historial).
* **Entonces** la reserva cambia automáticamente a estado **`EXPIRADA`** en la pestaña **"Historial"**, sus asientos vuelven a estado **`DISPONIBLE`** reflejándose en tiempo real en el croquis del turno para permitir nuevas reservas, y el pasajero recibe una notificación **in-app** informando la expiración de su reserva.

---

## Pruebas unitarias pendientes

* **RF-25 · Límite de intentos por pasajero (RN-25.4).** Al implementar la creación de reservas, probar con un reloj controlado y el máximo de intentos configurado. El último intento permitido debe pasar este control. El siguiente, dentro del mismo período, debe rechazarse con HTTP 429 y un mensaje que indique al pasajero que debe esperar antes de volver a intentarlo. Comprobar que el conteo es independiente para cada usuario y que se admiten nuevos intentos al concluir el período.

---

## Integración y Alcance Pendiente (Siguientes Submódulos de Reservas)

* **Cancelación de reservas por el pasajero:** incorporación del botón y flujo de cancelación manual desde la pestaña **"Historial"** con liberación inmediata de asientos.
* **Confirmación y venta en ventanilla (`SECRETARIA_COOPERATIVA`):** búsqueda de reservas por código o documento, validación de documentación de tarifas preferenciales y transición de `RESERVADA` → `CONFIRMADA` (`TripSeat` → `VENDIDO`).
* **Enlace con desactivación de tarifas (`CA-126`):** conexión del servicio de tarifas de cooperativa con las reservas futuras vigentes para notificar a pasajeros cuando una tarifa aplicada sea desactivada.
* **Notificación por correo electrónico:** extensión opcional para remitir el comprobante de reserva también vía SMTP.
