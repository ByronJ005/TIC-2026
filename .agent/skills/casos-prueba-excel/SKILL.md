---
name: casos-prueba-excel
description: Redacta y registra casos de prueba manuales en las columnas E a K de la matriz compartida de BoletoYa a partir de los criterios de aceptación y reglas de negocio de un archivo submoduleNN.md.
---

# Casos de prueba en la matriz compartida

Lee el archivo de submódulo indicado y sus reglas de negocio. Prepara una fila por criterio de aceptación solicitado, en el orden del archivo o según la correspondencia de filas indicada por el usuario. Conserva las marcas como «PENDIENTE» en el título del caso. Las verificaciones identificadas como exclusivamente unitarias quedan fuera de esta matriz manual.

Usa el conector de Google Sheets para consultar la pestaña [(1) Test Cases de la matriz compartida](https://docs.google.com/spreadsheets/d/15GHEhlqiIP7FccyJfPGVGFdHznXj_s6H-0W_RjgGhps/edit#gid=149562196), salvo que el usuario indique otro destino. Lee los encabezados, las filas de destino y un caso cercano antes de escribir. Usa los identificadores CP y RF existentes para comprobar la ubicación. La numeración de CP puede diferir de la de CA. Si solo se indica el archivo, busca el bloque correspondiente al requisito. Si hay varios destinos plausibles o una fila contiene un caso ajeno que la solicitud no pide reemplazar, aclara la ubicación antes de sobrescribirlo.

| Columna | Cómo redactarla |
|---|---|
| E · Tipo | Elige **Completo** para un flujo principal o un comportamiento específico del requerimiento. Elige **Correcto** para verificaciones complementarias de campos, controles o visibilidad de la interfaz. Clasifica por el objetivo del criterio. |
| F · Escenario | Transcribe el criterio del archivo en tres párrafos con las etiquetas de la matriz: GIVEN (Dado), WHEN (Cuando) y THEN (Entonces). Conserva las condiciones, los límites y el resultado originales. Los ejemplos que elijas para ejecutar el caso van en I. |
| G · Título | Empieza con un verbo en infinitivo e identifica la acción y la condición que distingue el caso, por ejemplo «Validar el límite superior del precio fijo». |
| H · Precondiciones | Incluye siempre «Prototipo en ejecución y base de datos activa». Indica el usuario o rol, su estado de sesión y la pantalla de partida. Añade los registros, permisos o estados previos necesarios para reproducir el caso. |
| I · Datos de prueba | Especifica los campos y valores concretos que se introducirán al registrar o actualizar un formulario, o los datos que la acción requiera. Para un rechazo, elige un valor que infrinja la regla evaluada y mantén válidos los demás campos. Si solo se verifica la interfaz sin ingresar datos, escribe exactamente «N/A Verificación de interfaz». |
| J · Pasos de prueba | Numera las acciones en orden, una por línea. Empieza en la pantalla definida en H, utiliza los datos de I e indica dónde observar el efecto de la acción. |
| K · Resultado esperado | Expresa el resultado observable que exige el Entonces. Cuando corresponda, precisa el valor final para los datos elegidos, el mensaje, el estado del registro o el alcance por rol. Cubre todos los efectos del criterio. |

Por ejemplo, para comprobar que una cooperativa ve sus rutas adoptadas en modo de solo lectura, sitúa al administrador en la pestaña de precios e indica en H que existe una ruta adoptada. En I escribe «N/A Verificación de interfaz». En J pide abrir el historial de esa ruta y revisar las acciones disponibles. En K indica que el precio y el historial son consultables y que la ruta carece de controles de edición.

Escribe únicamente los valores de E a K en las filas acordadas, manteniendo los formatos y validaciones de la hoja. Vuelve a leer los rangos escritos y contrástalos con los casos preparados antes de informar los criterios y filas completados. Las columnas de ejecución corresponden a la ejecución real de las pruebas.
