# Especificación de Requisitos - Módulo de Cooperativas

**Módulo:** Cooperativas  
**Submódulo:** 08 - Gestión de Turnos  

---

## Convenciones del Submódulo

* **Turno y Frecuencia:** un **Turno** es un viaje concreto de una cooperativa en una ruta, con fecha/hora de salida y bus asignado. Una **Frecuencia** es una plantilla recurrente a partir de la cual se generan turnos individuales (no existen turnos «flotantes»).
* **Estado efectivo:** toda regla de negocio, validación, transición y consulta evalúa siempre el **estado efectivo** del turno (`compute_effective_status(turno, ahora_ecuador)`), nunca un estado guardado obsoleto.
* **Zona horaria:** almacenamiento en UTC; captura y visualización en hora de Ecuador (`America/Guayaquil`, UTC-5, sin horario de verano). La «fecha» de un turno es la fecha local de su salida.
* **Intervalos de tiempo:** todo intervalo se evalúa como semiabierto `[inicio, fin)`. Un turno que termina exactamente a la hora en que inicia otro no se solapa con este.
* **Precio:** el turno **no almacena precio**. Consulta la tarifa vigente de la ruta (Submódulo 06) y, cuando corresponde a categoría `VIP`, la tarifa `RECARGO` seleccionada. La **reserva congela el monto al reservar** (módulo de Reservas).
* **Hora de salida en prototipo:** la hora programada equivale a la hora real de salida; el registro de retrasos en andén queda fuera de alcance.

---

## RF-19: Gestión de Frecuencias y Generación de Turnos

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador de Cooperativa definir, desde **"Turnos"** (`/dashboard/turnos`), plantillas recurrentes de salida (**Frecuencias** por hora fija o por intervalo), generar turnos `REGULAR` de forma masiva (`1` a `30` días, por defecto `15`), registrar turnos manuales `EXTRA`, y editar o reprogramar turnos futuros.

### Reglas de Negocio Específicas
* **RN-19.1 (Acceso, Pertenencia y Cooperativa Activa):**
  * Aplican las reglas de RN-17.1: solo `ADMIN_COOPERATIVA` de una cooperativa activa gestiona frecuencias y turnos; pertenencia validada con `current_user.cooperativa_id` (HTTP 403 en recursos ajenos); con cooperativa desactivada, el backend permite solo lectura y rechaza escrituras con HTTP 403.
* **RN-19.2 (Campos y Validaciones de Frecuencia):**
  * **Ruta (obligatoria):** elegible según RN-19.3. El formulario informa al usuario que solo se cargan las rutas adoptadas y específicas activas con precio configurado.
  * **Modo (obligatorio):** `HORA_FIJA` (`hora_salida` en `HH:MM` de `00:00` a `23:59`) o `INTERVALO` (`hora_inicio` y `hora_fin` inclusiva del mismo día; `intervalo_minutos` entero **múltiplo de `5` entre `10` y `120`**, limitado a `3` dígitos en interfaz; `hora_fin >= hora_inicio + intervalo_minutos`, mínimo `2` salidas).
  * **Días de la semana (obligatorio):** al menos `1` día (lunes a domingo).
  * **Vigencia:** `vigente_desde` obligatoria (`>= hoy` hora Ecuador al crear); `vigente_hasta` opcional (`>= vigente_desde`).
  * **Categoría de servicio (obligatoria):** `NORMAL` (defecto) o `VIP`.
  * **Tarifa de recargo (según categoría):**
    * En categoría `NORMAL`: **no se admiten recargos** (`tarifa_recargo_id = NULL`, selector oculto en la interfaz).
    * En categoría `VIP`: **obligatoria**; referencia a una tarifa activa de tipo `RECARGO` perteneciente a la cooperativa (`CooperativaFare`, Submódulo 06). Los descuentos aplican por pasajero en Reservas, no a nivel de turno. Si la tarifa se desactiva luego en Submódulo 06, se limpia (`tarifa_recargo_id = NULL`) en frecuencias activas (que serán rechazadas en el generador hasta asignar un nuevo recargo activo) y en turnos futuros (que pasan a precio general notificando vía `get_affected_passengers_for_fare(fare_id)` sin cancelar reservas).
  * No se permiten dos frecuencias activas idénticas (misma cooperativa, ruta, modo, horario/intervalo, días y categoría). Frecuencias con horarios solapados sí se permiten; el generador evita duplicados (RN-19.5).
  * Estados: `ACTIVA` e `INACTIVA` (baja lógica). Editar o desactivar una frecuencia **no modifica turnos ya generados** (la frecuencia es solo la plantilla generadora; los turnos emitidos son instancias operativas independientes). Al desactivar una frecuencia, se muestra un modal de confirmación indicando que la desactivación no alterará turnos existentes y que deberá cancelarlos individualmente si lo necesita. La ruta no es editable si ya generó turnos.
* **RN-19.3 (Rutas Elegibles):**
  * Solo **rutas específicas activas** de la cooperativa o **rutas generales adoptadas y activas** (`CooperativaGeneralRoute`), con **precio vigente** (`current_price IS NOT NULL`), **tiempo estimado** (`estimated_time_minutes`) y **no suspendidas efectivamente** (ver RN-21.4: una suspensión con `fecha_estimada_fin` termina automáticamente a las `00:00` hora Ecuador de dicha fecha). Una ruta con precio nunca vuelve a «Sin precio».
* **RN-19.4 (Modelo de Turno y Generación Masiva):**
  * Campos: `frecuencia_id`, `turno_par_id` (opcional), `cooperativa_id`, `ruta_id`, `bus_id` (nulo en `PENDIENTE_BUS`), `fecha_hora_salida`, `fecha_hora_programada` (slot original inmutable), `fecha_hora_llegada_estimada`, `tipo` (`REGULAR`, `EXTRA`), `estado`, `categoria_servicio`, `tarifa_recargo_id`, `motivo` (obligatorio en `EXTRA`, `5` a `200` caracteres).
  * Generación masiva: selecciona frecuencias `ACTIVAS`, `fecha_inicio` (`>= hoy`, defecto hoy) y `cantidad_dias` (`1` a `30`, defecto `15`, limitado a `2` dígitos en interfaz), con un **tope máximo de `2.000` turnos por solicitud** (inserción por lotes; cubre una frecuencia de alta rotación por un mes completo acotando memoria, tiempo de respuesta y bloqueos en BD).
  * Fechas efectivas = intersección entre el rango solicitado y la vigencia/días de cada frecuencia. Para hoy se omiten salidas pasadas o dentro del cierre en línea (`-30 min`).
  * Cada turno `REGULAR` nace en `PENDIENTE_BUS` con `fecha_hora_llegada_estimada = fecha_hora_salida + route.estimated_time_minutes` (soporta cruce de medianoche; copia congelada al crear/reprogramar). Opcionalmente encadena la asignación directa de bus (RF-20).
  * **Resultado parcial:** cada frecuencia corre en su propia transacción; nunca se rechaza todo el lote por un fallo parcial. Devuelve resumen con **creados**, **omitidos** (`YA_EXISTE`, `HORA_PASADA`, `EN_CIERRE_DE_VENTA`) y **rechazados** (`RUTA_INACTIVA`, `RUTA_SUSPENDIDA`, `RUTA_SIN_PRECIO`, `RUTA_NO_ADOPTADA`, `SIN_TIEMPO_ESTIMADO`, `TARIFA_RECARGO_INVALIDA`, `ERROR_INESPERADO`).
* **RN-19.5 (Unicidad e Idempotencia):**
  * **Unicidad operativa `REGULAR`:** índice único parcial `(cooperativa_id, ruta_id, fecha_hora_salida, categoria_servicio) WHERE tipo = 'REGULAR' AND estado <> 'CANCELADO'`. Permite `NORMAL` y `VIP` a la misma hora y libera el horario si un turno fue cancelado.
  * **Idempotencia del generador:** índice único parcial `(cooperativa_id, ruta_id, fecha_hora_programada, categoria_servicio) WHERE tipo = 'REGULAR'` (en cualquier estado, incluyendo cancelados y reprogramados). Evita que dos frecuencias con borde compartido o una re-ejecución regeneren un slot ya creado.
  * La restricción `REGULAR` no aplica a `EXTRA`.
* **RN-19.6 (Turnos `EXTRA` y Edición):**
  * **`EXTRA`:** único tipo de turno manual del prototipo (no existen turnos de refuerzo ni rescates independientes). Requiere ruta elegible, salida `>= ahora`, categoría (`NORMAL` sin recargo; `VIP` con recargo obligatorio) y motivo obligatorio (`5` a `200` caracteres). Nace en `PENDIENTE_BUS` o `PROGRAMADO` si se le asigna un bus `EN_REPOSO` al crear (RN-20.1).
  * **Edición:** solo en estado efectivo `PENDIENTE_BUS` o `PROGRAMADO` (fecha/hora, categoría, recargo, motivo; nunca ruta ni cooperativa). Cambiar fecha/hora recalcula llegada, revalida RF-20 y, si hay reservas (vía guard), exige motivo (`5` a `200` caracteres) y notifica. Cambiar categoría o recargo se rechaza si hay reservas.
* **RN-19.7 (Listados y Auditoría):**
  * Listados con búsqueda y filtros (frecuencias: ruta, modo, categoría, estado; turnos: rango de fechas —defecto de hoy hasta mañana en horario Ecuador—, ruta, bus, estado efectivo, tipo, categoría, frecuencia). Toda operación (exitosa, rechazada o fallida) se audita en módulo `TURNOS` (lotes con identificador compartido).

### Criterios de Aceptación (RF-19)

**CA-142: Registrar frecuencias de hora fija y por intervalo**
* **Dado** que el Administrador de Cooperativa se encuentra en la pestaña «Frecuencias» de su cooperativa activa y existen rutas elegibles con precio vigente y tiempo estimado.
* **Cuando** registra una frecuencia en modo `HORA_FIJA` con una hora válida (`00:00` a `23:59`) y vigencia desde hoy en adelante, y otra frecuencia en modo `INTERVALO` con un rango horario válido del mismo día, un intervalo múltiplo de `5` entre `10` y `120` minutos (`hora_fin >= hora_inicio + intervalo`), al menos un día de operación y categoría válida (`NORMAL` sin recargo o `VIP` con tarifa `RECARGO` activa).
* **Entonces** el sistema crea ambas frecuencias en estado `ACTIVA`, calcula y muestra la cantidad diaria de salidas correspondiente al intervalo inclusivo, las presenta en el listado y registra la auditoría en el módulo `TURNOS`.

**CA-143: Validar datos de frecuencia y rechazar rutas o tarifas no elegibles**
* **Dado** que el Administrador de Cooperativa intenta registrar o editar una frecuencia en su cooperativa activa.
* **Cuando** ingresa un intervalo fuera del rango `10` a `120` minutos o no múltiplo de `5`, una hora de fin menor a `hora_inicio + intervalo`, ningún día de operación, una vigencia inválida (`vigente_desde` anterior a hoy al crear o `vigente_hasta` anterior a `vigente_desde`), una categoría `NORMAL` con recargo, una categoría `VIP` sin tarifa `RECARGO` activa, una frecuencia activa idéntica ya existente, o selecciona una ruta inactiva, suspendida, sin precio, no adoptada o de otra cooperativa.
* **Entonces** el sistema rechaza la operación indicando el motivo específico (HTTP `403` o `422`), no persiste cambios y registra el intento rechazado en auditoría.

**CA-144: Desactivar frecuencia con confirmación informativa sin afectar turnos existentes**
* **Dado** que existe una frecuencia en estado `ACTIVA` que ya generó al menos un turno futuro.
* **Cuando** el Administrador de Cooperativa solicita desactivar la frecuencia y confirma la acción en el modal de confirmación.
* **Entonces** el modal informa previamente que la desactivación no alterará los turnos ya generados y que deberán cancelarse individualmente si fuera necesario; al confirmar, la frecuencia pasa a estado `INACTIVA`, los turnos previamente generados permanecen sin cambios y se registra la auditoría correspondiente.

**CA-145: Generar turnos masivos desde frecuencias respetando vigencia y días de operación**
* **Dado** que existen frecuencias en estado `ACTIVA` sobre rutas elegibles, incluyendo al menos una cuya fecha `vigente_hasta` finaliza antes del límite del rango solicitado.
* **Cuando** el Administrador de Cooperativa ejecuta la generación masiva seleccionando una fecha de inicio válida (`>= hoy`) y una cantidad de días dentro del rango permitido (`1` a `30`, por defecto `15`).
* **Entonces** el sistema genera turnos de tipo `REGULAR` en estado `PENDIENTE_BUS` únicamente para las fechas que intersectan el rango solicitado con la vigencia y los días de operación de cada frecuencia (omitiendo horarios ya pasados o dentro del cierre en línea del día actual), calcula la llegada estimada sumando el tiempo estimado de la ruta (soportando cruce de medianoche), presenta el resumen de creados, omitidos y rechazados y audita el lote.

**CA-146: Validar rango de días, fecha inicio y tope de 2.000 turnos por generación**
* **Dado** que el Administrador de Cooperativa abre el diálogo de generación masiva de turnos.
* **Cuando** solicita una cantidad de días fuera del rango `1` a `30`, una fecha de inicio anterior a hoy en hora Ecuador o una selección de frecuencias y días cuya expansión supera el tope máximo de `2.000` turnos por solicitud.
* **Entonces** el sistema impide la generación sin crear registros en base de datos, informa el límite incumplido y registra el rechazo cuando se envía al backend.

**CA-147: Registrar turno manual `EXTRA`**
* **Dado** que el Administrador de Cooperativa dispone de una ruta elegible y un bus `EN_REPOSO` disponible.
* **Cuando** registra un turno manual de tipo `EXTRA` con fecha y hora de salida futuras, categoría válida (`NORMAL` sin recargo o `VIP` con recargo activo) y motivo obligatorio (`5` a `200` caracteres).
* **Entonces** el sistema crea el turno `EXTRA` sin infringir la unicidad de turnos `REGULAR`.

---

## RF-20: Asignación de Buses e Inventario de Asientos del Turno

**Prioridad:** Alta  
**Descripción:** El sistema debe permitir al Administrador de Cooperativa asignar buses a turnos mediante asignación manual o directa en lote, validar elegibilidad, solapamiento y continuidad de ubicación, reemplazar o desasignar buses con control de concurrencia, y mantener el inventario de asientos por turno sincronizado con el bus.

### Reglas de Negocio Específicas
* **RN-20.1 (Elegibilidad del Bus):**
  * El bus debe pertenecer a la cooperativa (HTTP 403 en caso contrario) y no estar `INACTIVO` (los buses `INACTIVO` nunca se muestran como opciones elegibles).
  * **Turnos `REGULAR` en `PENDIENTE_BUS`:** solo buses `EN_SERVICIO`.
  * **Turnos `EXTRA` (al crear o al asignar en `PENDIENTE_BUS`):** **solo buses `EN_REPOSO`**.
  * **Reemplazos (`PROGRAMADO` / `PENDIENTE_REPROGRAMACION`):** buses `EN_SERVICIO` o `EN_REPOSO`.
  * La ruta del turno debe seguir siendo elegible y no suspendida efectivamente (salvo reprogramación permitida en RN-21.4).
* **RN-20.2 (Solapamiento de Horarios):**
  * Un bus no puede tener dos turnos en estado efectivo `PROGRAMADO` o `EN_CURSO` cuyos intervalos `[fecha_hora_salida, fecha_hora_llegada_estimada + margen_minutos)` se crucen (`margen_minutos = 0` por defecto; borde exacto válido).
  * Aplica igual en asignación regular, turnos extra, reemplazos y reprogramaciones. Respaldado en PostgreSQL con restricción de exclusión (cuando la extensión esté disponible) y validación transaccional.
* **RN-20.3 (Continuidad de Ubicación del Bus):**
  * Ubicación lógica del bus = `destination_id` (comparado por `locality_id`) de su último turno anterior en estado efectivo `PROGRAMADO`, `EN_CURSO` o `FINALIZADO`. Sin historial previo, se asume ubicado en el origen del turno evaluado.
  * Si el último turno previo fue **`INTERRUMPIDO`** (sin dar de baja el bus), su ubicación lógica pasa a **`DESCONOCIDA`**: en `ADVERTENCIA` avisa al asignar manualmente y en `ESTRICTO` bloquea.
  * Se valida coincidencia con el turno anterior y con el siguiente turno ya asignado al bus (si existe), emitiendo mensajes descriptivos con las localidades, ruta y fecha/hora (`DD-MM-YYYY HH:MM`, hora Ecuador) sin corchetes:
    * Interrupción previa: `"El turno previo del bus ({Origen} a {Destino} {fecha_hora}) sufrió una interrupción, asegúrese de que el bus se encuentre disponible antes de asignar el nuevo turno."`
    * Respecto al turno anterior: `"El último turno registrado para el bus finaliza en {Destino_prev} ({Origen_prev} a {Destino_prev} {fecha_hora_prev}), pero el turno que intenta asignarle inicia en {Origen}."`
    * Respecto al siguiente turno: `"El destino del turno a asignar: {Destino}, no coincide con el origen del siguiente turno ya asignado al bus ({Origen_sig} a {Destino_sig} {fecha_hora_sig})."`
  * Constante `modo_continuidad = ADVERTENCIA` (`ESTRICTO`, `ADVERTENCIA`, `DESACTIVADO`).
* **RN-20.4 (Turno Par de Ida y Retorno, Opcional):**
  * Dos turnos de la misma cooperativa pueden enlazarse simétricamente vía `turno_par_id` (máximo `1` par por turno) si tienen origen/destino invertidos, `salida_retorno >= llegada_ida + margen_minutos` y, si ambos tienen bus, el mismo bus.
  * Asignar, reemplazar o desasignar el bus se aplica a ambos en la misma transacción; si el par no puede recibirlo, se rechaza completo. Cancelar uno rompe el enlace sin cancelar al par.
* **RN-20.5 (Modalidades de Asignación, Reemplazo y Concurrencia):**
  * **Alcance de modalidades:** el prototipo contempla únicamente **asignación manual** y **asignación directa en lote**; la asignación aleatoria/automática queda fuera de alcance considerando que las cooperativas administran internamente sus horarios y asignaciones de unidades.
  * **Manual:** lista solo buses elegibles que cumplen RN-20.1 a RN-20.3, señalando advertencias de continuidad con confirmación explícita.
  * **Directa en lote:** valida turnos `PENDIENTE_BUS` seleccionados en orden cronológico para un bus; asigna los válidos e informa los fallidos con motivo sin rechazar el lote completo.
  * **Reemplazo:** exige **siempre** `capacidad_nueva >= capacidad_original` (haya o no reservas) y suficientes asientos activos para reservas vigentes. Si no hay bus elegible, sugiere cancelar.
  * **Desasignación (`PROGRAMADO → PENDIENTE_BUS`):** solo si el turno no tiene reservas vigentes. No se puede cambiar/quitar bus en `EN_CURSO`.
  * **Concurrencia:** toda asignación, reemplazo o reprogramación bloquea los buses involucrados con `SELECT ... FOR UPDATE` (orden ascendente de `id`) y revalida dentro de la transacción, coordinándose con la edición de estructura del bus (RN-17.5).
* **RN-20.6 (Inventario de Asientos del Turno y Sincronización con RF-18):**
  * Al asignar bus se crea `trip_seats` copiando número y piso de los asientos del bus: `Activo → DISPONIBLE`, `Inactivo → BLOQUEADO` (`origen_bloqueo = ASIENTO_INACTIVO_BUS`). Un turno `PENDIENTE_BUS` no tiene inventario. Al reemplazar bus, el inventario se regenera conservando reservas vigentes (vía Reservas).
  * Estados: `DISPONIBLE`, `RESERVADO`, `VENDIDO` (usados por Reservas) y `BLOQUEADO` (guarda `motivo_bloqueo` hasta `200` caracteres, `origen_bloqueo`: `MANUAL` o `ASIENTO_INACTIVO_BUS`, usuario y fecha).
  * **Bloqueo/desbloqueo manual:** solo sobre asientos `DISPONIBLE` / `BLOQUEADO (MANUAL)` cuyo asiento físico siga `Activo` en el bus, en turnos con estado efectivo `PROGRAMADO`, con motivo obligatorio al bloquear y respetando siempre un **mínimo de `10` asientos no bloqueados**.
  * **Sincronización con bus (RF-18):** desactivar un asiento del bus bloquea (`ASIENTO_INACTIVO_BUS`) ese asiento en sus turnos futuros **tanto si estaba `DISPONIBLE` como si tenía un bloqueo `MANUAL` previo** (prevalece la inhabilitación física del bus), e impide desbloquearlo desde el turno mientras siga inactivo en el bus; reactivarlo en el bus devuelve a `DISPONIBLE` los asientos de origen `ASIENTO_INACTIVO_BUS`.
  * El turno muestra croquis por piso con contadores, contraste claro entre asientos disponibles y bloqueados (tokens semánticos del tema) y audita toda asignación, reemplazo, desasignación, bloqueo y sincronización en `TURNOS`.

### Criterios de Aceptación (RF-20)

**CA-148: Asignar bus a turno pendiente y generar inventario de asientos**
* **Dado** que existe un turno `REGULAR` en estado `PENDIENTE_BUS` y un bus elegible en estado `EN_SERVICIO` sin conflictos de horario que posee asientos activos e inactivos en su configuración física.
* **Cuando** el Administrador de Cooperativa asigna el bus al turno y confirma la operación.
* **Entonces** el turno pasa a estado `PROGRAMADO`, se genera su inventario de asientos reflejando cada asiento activo del bus como `DISPONIBLE` y cada asiento inactivo como `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS`, y se registra la auditoría correspondiente.

**CA-149: Impedir solapamiento de horarios del bus y aceptar borde exacto**
* **Dado** que un bus elegible ya tiene asignado un turno en estado efectivo `PROGRAMADO` o `EN_CURSO` dentro de un intervalo horario definido `[salida, llegada_estimada)`.
* **Cuando** el Administrador de Cooperativa intenta asignar al mismo bus un turno cuyo intervalo se superpone parcialmente con el existente, y posteriormente asigna otro turno cuya salida coincide exactamente con la llegada estimada del turno previo (`margen_minutos = 0`).
* **Entonces** el sistema rechaza la asignación con solapamiento parcial e informa el conflicto, y acepta la asignación en el borde exacto sin conflicto.

**CA-150: Validar continuidad de ubicación del bus con advertencias descriptivas**
* **Dado** que un bus tiene un turno previo cuyo destino difiere del origen del turno a asignar (o fue `INTERRUMPIDO` dejando ubicación `DESCONOCIDA`), o tiene un turno posterior cuyo origen difiere del destino del turno a asignar.
* **Cuando** el Administrador de Cooperativa selecciona dicho bus en la asignación manual en modo `ADVERTENCIA` y reconoce la advertencia para confirmar.
* **Entonces** el sistema muestra la advertencia indicando explícitamente las localidades, la ruta y la fecha/hora del turno conflictivo o interrumpido (sin corchetes), exige confirmación antes de completar la asignación y registra la operación en auditoría; en modo `ESTRICTO` bloquea la asignación.

**CA-151: Reemplazar bus respetando capacidad mayor o igual a la original**
* **Dado** que existe un turno en estado efectivo `PROGRAMADO` (o `PENDIENTE_REPROGRAMACION`) con un bus asignado de determinada capacidad total, y la cooperativa dispone de buses elegibles (`EN_SERVICIO` o `EN_REPOSO`) con capacidad inferior y con capacidad mayor o igual a la original.
* **Cuando** el Administrador de Cooperativa abre el reemplazo de bus y selecciona una unidad elegible.
* **Entonces** el sistema muestra únicamente los buses con capacidad total mayor o igual a la original (`capacidad_nueva >= capacidad_original`) y suficientes asientos activos para las reservas vigentes, aplica el reemplazo regenerando el inventario de asientos del turno y registra la auditoría; si no existen buses elegibles, informa que debe cancelar el turno.

**CA-152: Sincronizar desactivación y reactivación de asientos del bus con los turnos futuros**
* **Dado** que un bus tiene turnos futuros en estado efectivo `PROGRAMADO` con asientos en estado `DISPONIBLE` y al menos un asiento con bloqueo `MANUAL`, manteniendo más de `10` asientos no bloqueados.
* **Cuando** el Administrador de Cooperativa desactiva en «Gestionar asientos» del bus (RF-18) tanto un asiento `DISPONIBLE` como el asiento que tenía bloqueo `MANUAL`, consulta el croquis del turno intentando desbloquearlos y posteriormente reactiva los asientos en el bus.
* **Entonces** al desactivarlos en el bus, ambos asientos pasan en los turnos futuros a `BLOQUEADO` con origen `ASIENTO_INACTIVO_BUS` (distinguidos visualmente de los `DISPONIBLE`), no pueden desbloquearse desde la interfaz del turno mientras sigan inactivos en el bus (respetando además el mínimo de `10` asientos no bloqueados), y al reactivarlos en el bus regresan a `DISPONIBLE` con registro en auditoría.

---

## RF-21: Ciclo de Vida, Cierres de Venta y Contingencias Operativas

**Prioridad:** Alta  
**Descripción:** El sistema debe gestionar la máquina de estados del turno (con estado efectivo por reloj), calcular ventanas de venta y pago sin almacenarlas como estados, gestionar cancelaciones, bajas normales y de emergencia de buses, desactivación indefinida y suspensión temporal de rutas, ofrecer la vista **«Turnos afectados»** (`/dashboard/turnos/afectados`) e implementar la integración real de `TripReservationGuard` para Turnos.

### Reglas de Negocio Específicas
* **RN-21.1 (Máquina de Estados y Reloj):**
  * `7` estados: `PENDIENTE_BUS`, `PROGRAMADO`, `EN_CURSO`, `FINALIZADO`, `PENDIENTE_REPROGRAMACION`, `INTERRUMPIDO` y `CANCELADO` (los `3` últimos son finales e inmutables).
  * Transiciones permitidas: `PENDIENTE_BUS → PROGRAMADO | CANCELADO`; `PROGRAMADO → PENDIENTE_BUS | EN_CURSO | PENDIENTE_REPROGRAMACION | CANCELADO`; `PENDIENTE_REPROGRAMACION → PROGRAMADO | CANCELADO`; `EN_CURSO → FINALIZADO | INTERRUMPIDO`.
  * **Estado efectivo por reloj:** sobre `PROGRAMADO` o `EN_CURSO`, `salida <= ahora < llegada_estimada` es `EN_CURSO` y `ahora >= llegada_estimada` es `FINALIZADO` (calculado al vuelo en hora Ecuador, sin escrituras en `GET`). Nunca sobrescribe `INTERRUMPIDO`, `CANCELADO`, `PENDIENTE_BUS` ni `PENDIENTE_REPROGRAMACION`.
  * **Expiración de pendientes vencidos:** la tarea periódica idempotente `expire_overdue_pending_trips()` (ejecutada cada `5` minutos) persiste como `CANCELADO` los turnos `PENDIENTE_BUS` (`SIN_BUS_ASIGNADO`) y `PENDIENTE_REPROGRAMACION` (`VENCIDO_SIN_REPROGRAMAR`) cuya salida ya pasó, con auditoría `SISTEMA` y notificaciones vía guard. Antes de correr la tarea, las consultas muestran estado efectivo `CANCELADO` (virtual) y bloquean escrituras.
* **RN-21.2 (Cierres de Venta, Plazo de Pago y Liberación de Asientos — Base para Reservas):**
  * Constantes técnicas fijas en backend (sin UI): `cierre_venta_online_minutos = 30`, `cierre_pago_minutos = 10`, `ttl_minimo_reserva_minutos = 5` (`30 >= 10 >= 0`).
  * **1. Reservas y ventas en línea (pasajero):** habilitadas solo si el turno está en estado efectivo `PROGRAMADO`, tiene bus asignado, cuenta con `>= 1` asiento `DISPONIBLE` y `ahora <= salida - 30 min`. Superado ese límite, se bloquean las reservas en línea.
  * **2. Plazo de pago en ventanilla para reservas previas (`salida - 30 min` hasta `salida - 10 min`):** los pasajeros que ya agendaron una reserva tienen hasta `salida - 10 min` inclusive para acercarse a ventanilla a pagar. Durante ese lapso su asiento permanece en estado `RESERVADO` y **no puede venderse** a otro pasajero presencial; los asientos en estado `DISPONIBLE` sí pueden venderse en ventanilla a quienes lleguen al terminal.
  * **3. Reserva sin pagar en ventanilla y TTL mínimo (`5 min`):** una reserva sin pagar vence en `min(TTL, salida - 10 min)`. Si falta menos de `5 min` para el cierre de pago (es decir, después de `salida - 15 min`), en ventanilla ya no se permiten nuevas reservas sin pago — únicamente **venta directa** con cobro inmediato.
  * **4. Liberación por vencimiento de pago y venta directa final (`salida - 10 min` hasta `salida`):** superado el límite de pago, toda reserva no pagada vence y el asiento regresa a `DISPONIBLE`, pudiendo venderse directamente en ventanilla a cualquier pasajero presencial en el terminal hasta la hora exacta de salida (`ahora < salida`).
  * *(Nota de integración: en Submódulo 08 se calculan y exponen estas ventanas derivadas en `TripResponse`; la expiración efectiva de reservas impagas y el flujo de cobro en ventanilla se completan en el Módulo de Reservas).*
* **RN-21.3 (Cancelación, Baja Normal y Baja de Emergencia de Bus):**
  * **Cancelación:** permitida en estado efectivo `PENDIENTE_BUS`, `PROGRAMADO` o `PENDIENTE_REPROGRAMACION` con motivo obligatorio (`5` a `200` caracteres) y confirmación (individual o en lote con resultados parciales). Informa reservas afectadas vía guard. Rechazada en `EN_CURSO` (requiere interrupción) y estados finales.
  * **Baja normal de bus (RN-17.6):** bloqueada si tiene turno efectivo `EN_CURSO` (ofrece baja de emergencia). Si tiene turnos futuros `PROGRAMADO`, el modal muestra turnos y reservas afectados; al confirmar, el bus pasa a `INACTIVO`, los turnos a `PENDIENTE_REPROGRAMACION` (`causa_afectacion = BAJA_BUS`), conservan reservas, cierran ventas y redirige a «Turnos afectados».
  * **Baja de emergencia de bus:** disponible con turno `EN_CURSO`; exige `ADMIN_COOPERATIVA`, motivo (`10` a `200` caracteres) y escribir `CONFIRMAR`. En una transacción: bus a `INACTIVO`, turno `EN_CURSO` a `INTERRUMPIDO`, futuros `PROGRAMADO` a `PENDIENTE_REPROGRAMACION` (`BAJA_BUS`) para su gestión desde «Turnos afectados», y auditoría `BAJA_EMERGENCIA`. También existe «Registrar interrupción» manual sobre `EN_CURSO` sin dar de baja el bus.
* **RN-21.4 (Desactivación Indefinida y Suspensión Temporal de Ruta):**
  * **Desactivación indefinida — hasta nuevas disposiciones (Submódulo 05):** futuros (`PENDIENTE_BUS`, `PROGRAMADO`, `PENDIENTE_REPROGRAMACION`) pasan a `CANCELADO` (`RUTA_DESACTIVADA`) y frecuencias activas a `INACTIVA`. Si hay turno `EN_CURSO`, exige vía de emergencia (`INTERRUMPIDO`).
  * **Suspensión temporal:** acción distinta con motivo obligatorio y `fecha_estimada_fin` opcional. Mientras la suspensión esté vigente, la ruta no se muestra en el listado para crear nuevas frecuencias ni turnos `EXTRA`, y bloquea nuevas generaciones y asignaciones; los turnos futuros `PROGRAMADO` pasan a `PENDIENTE_REPROGRAMACION` (`SUSPENSION_RUTA`).
  * **Levantamiento automático por fecha:** si se registró `fecha_estimada_fin`, al llegar las **`00:00` (hora Ecuador) de dicha fecha** el sistema considera la suspensión terminada automáticamente (la ruta vuelve a figurar activa para nuevas frecuencias y turnos `EXTRA` sin requerir acción manual). Si no tiene `fecha_estimada_fin`, permanece suspendida hasta levantarla manualmente.
  * **Reprogramación durante la suspensión:** si existe `fecha_estimada_fin`, se permite reprogramar turnos afectados desde «Turnos afectados» hacia fechas **a partir de `fecha_estimada_fin` inclusive (`>= fecha_estimada_fin`)**; si no existe, debe levantarse la suspensión primero (o cancelar).
  * **Cascada por `ADMIN_GENERAL` en ruta general:** afecta a todas las cooperativas adoptantes; en auditoría figura `ADMIN_GENERAL` con un evento por cooperativa afectada (`cooperativa_id`), y se notifica (in-app y correo vía `NotificationService`) a los `ADMIN_COOPERATIVA` activos de cada cooperativa afectada.
* **RN-21.5 (Vista «Turnos Afectados» y Resolución):**
  * Lista turnos `PENDIENTE_REPROGRAMACION` (filtros: causa, ruta, fecha). Acciones individuales: **reemplazar bus** (RN-20.5), **cambiar fecha/hora** (con bus elegible si la causa es `BAJA_BUS`), **reanudar sin cambios** (solo `SUSPENSION_RUTA` con suspensión levantada o vencida, bus elegible y salida futura) o **cancelar**. Resolución **en lote**: cancelar o desplazar `N` días (mismo horario) con resultados parciales. Al resolver, regresa a `PROGRAMADO` (o `CANCELADO`), limpia `causa_afectacion` y notifica vía guard.
  * Cuando se reprograma el horario de un turno afectado por `SUSPENSION_RUTA`, la notificación informa al pasajero el nuevo horario asignado y le indica que, en caso de no estar de acuerdo, puede cancelar su reserva del turno reprogramado y reservar en otras rutas alternas disponibles.
* **RN-21.6 (`TripReservationGuard` Real para Turnos):**
  * Sustituye `NoopTripReservationGuard` en `backend/src/services/trip_guard.py`:
    * `bus_has_trip_history(bus_id)` → `True` ante cualquier turno histórico (bloquea estructura del bus, CA-141).
    * `get_bus_deactivation_impact(bus_id)` → `BusDeactivationImpact` real (`has_in_progress_trip` por estado efectivo, `future_trips_count`, reservas en `0` hasta Reservas).
    * `check_active_trips_or_reservations(route_id)` → turnos activos futuros de la ruta.
    * `route_has_trip_or_frequency_history(route_id)` → `True` ante cualquier turno o frecuencia histórica (bloquea origen/destino de la ruta, CA-79).
    * `get_affected_passengers_for_routes`, `get_affected_passengers_for_fare`, `seat_has_active_reservations` → se mantienen devolviendo vacío/`False` hasta el módulo de Reservas.

### Criterios de Aceptación (RF-21)

**CA-153: Evaluar estado efectivo por reloj y expirar pendientes vencidos**
* **Dado** que existen un turno en estado `PROGRAMADO` con intervalo horario definido, turnos en estados finales (`INTERRUMPIDO` y `CANCELADO`) y un turno `PENDIENTE_BUS` cuya hora de salida ya transcurrió.
* **Cuando** el reloj en hora Ecuador se ubica dentro del intervalo `[salida, llegada_estimada)`, posteriormente alcanza o supera `llegada_estimada`, y se ejecuta la tarea periódica idempotente de expiración de turnos pendientes vencidos.
* **Entonces** el turno `PROGRAMADO` se evalúa como `EN_CURSO` durante el viaje y como `FINALIZADO` desde `llegada_estimada`, los estados finales no se alteran, y el turno `PENDIENTE_BUS` vencido pasa a `CANCELADO` con motivo `SIN_BUS_ASIGNADO` y auditoría de `SISTEMA` (sin duplicar registros en ejecuciones repetidas).

**CA-154: Calcular ventanas de reserva en línea, plazo de pago en ventanilla, liberación y agotamiento**
* **Dado** que existe un turno en estado efectivo `PROGRAMADO` con bus asignado y al menos un asiento `DISPONIBLE`.
* **Cuando** se consultan sus ventanas de venta hasta `salida - 30 min` inclusive, después de `salida - 30 min` (con plazo de pago hasta `salida - 10 min`), dentro de los últimos `5` minutos previos al cierre de pago (`salida - 15 min` en adelante), entre el vencimiento del plazo de pago (`salida - 10 min`) y la salida, y finalmente cuando no quedan asientos `DISPONIBLE`.
* **Entonces** la reserva en línea permanece habilitada hasta `salida - 30 min` inclusive y se bloquea tras ese límite; la ventanilla permanece abierta hasta la salida (marcando solo venta directa cuando faltan menos de `5` minutos para el cierre de pago de `salida - 10 min`, momento tras el cual las reservas impagas se liberan para venta presencial directa); al agotarse todos los asientos `DISPONIBLE`, ambos canales figuran cerrados.

**CA-155: Cancelar turno con motivo y bloquear cancelación en curso o finalizado**
* **Dado** que existen turnos en estado efectivo `PROGRAMADO`, `EN_CURSO` y `FINALIZADO`.
* **Cuando** el Administrador de Cooperativa cancela el turno `PROGRAMADO` ingresando un motivo válido (`5` a `200` caracteres) con confirmación, e intenta cancelar los turnos `EN_CURSO` y `FINALIZADO`.
* **Entonces** el turno `PROGRAMADO` pasa a estado `CANCELADO` con auditoría y notificación a los pasajeros con reservas vigentes; la cancelación de los turnos `EN_CURSO` y `FINALIZADO` es rechazada indicando que un turno en curso requiere interrupción.

**CA-156: Baja normal de bus con turnos futuros y bloqueo con turno en curso**
* **Dado** que un bus activo tiene turnos futuros `PROGRAMADO` sin viaje en curso y otro bus activo tiene un turno en estado efectivo `EN_CURSO`.
* **Cuando** el Administrador de Cooperativa ejecuta la baja normal sobre ambos buses.
* **Entonces** en el primer bus el modal muestra el impacto y, al confirmar, el bus pasa a `INACTIVO`, sus turnos futuros pasan a `PENDIENTE_REPROGRAMACION` con causa `BAJA_BUS` y redirige a «Turnos afectados»; en el segundo bus la baja normal es bloqueada y se ofrece la baja de emergencia.

**CA-157: Baja de emergencia de bus con turno en curso**
* **Dado** que un bus activo tiene un turno en estado efectivo `EN_CURSO` y turnos futuros en estado `PROGRAMADO`.
* **Cuando** el Administrador de Cooperativa ejecuta la baja de emergencia ingresando un motivo válido (`10` a `200` caracteres) y escribiendo exactamente `CONFIRMAR`.
* **Entonces** en una sola transacción el bus pasa a `INACTIVO`, el turno en curso pasa a `INTERRUMPIDO`, los turnos futuros pasan a `PENDIENTE_REPROGRAMACION` (`BAJA_BUS`) para su atención en «Turnos afectados» y se registra la auditoría `BAJA_EMERGENCIA`.

**CA-158: Desactivar ruta indefinidamente y suspender ruta temporalmente con levantamiento automático**
* **Dado** que existen rutas activas con frecuencias activas y turnos futuros en estado `PROGRAMADO`.
* **Cuando** se suspende temporalmente una ruta con motivo obligatorio y `fecha_estimada_fin`, se consulta el listado de rutas para crear frecuencias o turnos `EXTRA` antes y a partir de las `00:00` (hora Ecuador) de `fecha_estimada_fin`, y en otra ruta se confirma su desactivación indefinida (hasta nuevas disposiciones).
* **Entonces** la suspensión temporal pasa los turnos futuros a `PENDIENTE_REPROGRAMACION` (`SUSPENSION_RUTA`), oculta la ruta del listado para nuevas frecuencias y turnos `EXTRA` mientras esté vigente y la vuelve a habilitar automáticamente a las `00:00` (hora Ecuador) de `fecha_estimada_fin`; la desactivación indefinida cancela los turnos futuros (`RUTA_DESACTIVADA`) y pasa sus frecuencias activas a `INACTIVA`.

**CA-159: Resolver turnos afectados desde «Turnos afectados» con notificación de nuevo horario**
* **Dado** que existen turnos en estado `PENDIENTE_REPROGRAMACION` por `BAJA_BUS` y por `SUSPENSION_RUTA` (con `fecha_estimada_fin` definida o suspensión ya levantada).
* **Cuando** el Administrador de Cooperativa reemplaza el bus, reprograma la fecha y hora (permitiendo fechas `>= fecha_estimada_fin` en ruta suspendida), reanuda sin cambios tras levantarse la suspensión o resuelve un lote desplazando días o cancelando.
* **Entonces** cada turno válido regresa a `PROGRAMADO` (o `CANCELADO`), limpia `causa_afectacion`, registra la auditoría (con resultados parciales en lote) y notifica a los pasajeros con reservas vigentes; en reprogramaciones por `SUSPENSION_RUTA`, la notificación informa el nuevo horario e indica que pueden cancelar el turno reprogramado y reservar en otras rutas alternas si no están de acuerdo.

---

## Parámetros de Configuración del Módulo

*Constantes técnicas fijas en el backend (sin interfaz de configuración en este submódulo).*

| Parámetro                                 | Valor                  | Regla                                                          |
| ----------------------------------------- | ---------------------- | -------------------------------------------------------------- |
| `generacion_dias_min` / `max` / `default` | `1` / `30` / `15`      | Rango de días por generación                                   |
| `generacion_max_turnos_por_lote`          | `2000`                 | Tope de turnos por corrida de generación                       |
| `intervalo_min` / `max` / `paso`          | `10` / `120` / `5` min | Intervalo de frecuencias                                       |
| `margen_minutos`                          | `0`                    | Descanso/retorno sumado a llegada en solapamientos y pares     |
| `modo_continuidad`                        | `ADVERTENCIA`          | `ESTRICTO`, `ADVERTENCIA` o `DESACTIVADO`                      |
| `cierre_venta_online_minutos`             | `30`                   | Debe ser `>= cierre_pago_minutos`                              |
| `cierre_pago_minutos`                     | `10`                   | Debe ser `>= 0`                                                |
| `ttl_minimo_reserva_minutos`              | `5`                    | Debajo de `5 min` antes del cierre de pago, solo venta directa |
| `expiracion_pendientes_intervalo_minutos` | `5`                    | Frecuencia de `expire_overdue_pending_trips()`                 |
| `minimo_asientos_operativos`              | `10`                   | Mínimo de asientos no bloqueados por turno                     |

---

## Integración con Submódulos Anteriores y Reservas (pendiente)

* **Submódulo 07 (Buses):** activar `TripReservationGuard` real (`CA-135`, `CA-141`), actualizar `RN-17.6` para reflejar la baja de emergencia con turno en curso, coordinar edición de estructura con `FOR UPDATE` sobre el bus y sincronizar `bus_seats → trip_seats` (incluyendo prevalencia sobre bloqueos `MANUAL`).
* **Submódulo 05 (Rutas):** agregar acciones «Suspender ruta» / «Levantar suspensión», aplicar RN-21.4 al desactivar/suspender/desadoptar (con cascada y notificaciones por `ADMIN_GENERAL` y levantamiento automático a las `00:00` de `fecha_estimada_fin`) y usar `route_has_trip_or_frequency_history` para bloquear origen/destino (`CA-79`).
* **Submódulo 06 (Precios):** validar `CooperativaFare` tipo `RECARGO` de la cooperativa (obligatorio en `VIP`, no permitido en `NORMAL`); al desactivar un recargo, limpiar `tarifa_recargo_id = NULL` en frecuencias activas y turnos futuros y notificar vía `get_affected_passengers_for_fare(fare_id)`.
* **Módulo de Reservas (futuro):** vista previa y reasignación de asientos al reemplazar bus o ante asiento dañado, cancelación/reubicación y notificación real de pasajeros, expiración de reservas sin pago al superar `salida - 10 min`, y congelación de monto al reservar.
* **Evolución futura (fuera de alcance):** asignación aleatoria/automática de buses, turnos de refuerzo/rescate diferenciados, impacto de desactivar cooperativa sobre turnos futuros, cierres configurables por cooperativa/turno, calendario de feriados/excepciones, agrupación de localidades por ciudad/terminal, registro de salida real en andén, documentación de buses (SOAT/revisión técnica) y asignación de personal.
