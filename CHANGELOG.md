# Registro de cambios

Todos los cambios notables de este proyecto se documentan en este archivo.

El formato está basado en [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
y este proyecto sigue el [Versionado Semántico](https://semver.org/spec/v2.0.0.html).

## [Sin publicar]

## [1.25.4] - 2026-12-21

### Seguridad
- Dependencias de compilación al día (alertas de Dependabot): vite del panel de administración 8.3.5 → 8.4.5
  (fallo del servidor de desarrollo; no estaba en uso), cross-spawn 7.0.6 → 7.1.2 y minimatch 11.0.5 → 11.0.21
  (herramientas de revisión de código). Solo cambian `package.json`/`package-lock.json`: lo que se publica no cambia.
  Los dos frontales compilan igual. css-what (vía vite-plugin-sri) queda pendiente: solo actúa al compilar.

## [1.25.3] - 2026-12-21

### Corregido
- Calendario: cada asistente recibía **dos** invitaciones al crear o editar un evento desde el webmail. Al guardar,
  el servidor ya envía la invitación (`_auto_invite_attendees`) y el webmail pedía además `/invite`
  (`send_invitations`). Ahora el envío automático lleva Message-ID propio y deja una marca corta en Redis
  (`calendar/invitaciones_unicas.py`, 5 min, compartida entre procesos y con la instancia de respaldo);
  `/invite` no repite a quien la acaba de recibir y devuelve ese Message-ID, así el aviso de entrega sigue
  funcionando. Los clientes que no llaman a `/invite` (programas, app Android) no cambian. Si Redis falla, se
  envía como antes. Prueba nueva: `tests/test_invitaciones_unicas.py`.
- Retirar un correo con varios destinatarios externos: el remitente recibe **una sola** copia de constancia
  (antes, una por cada destinatario; 16/12/2026).
- Borradores con imágenes pegadas o citadas (`data:`): se guardan como partes `cid`, igual que al enviar; al
  reabrir el borrador ya no salen huecos en el correo (reenvíos de tablas pegadas; 18/12/2026).

### Cambiado
- Formato black/isort en los ficheros del backend que estaban en producción sin formatear (solo forma: el código
  es equivalente, comprobado con su árbol sintáctico).

## [1.25.2] - 2026-12-17

### Añadido
- Envío: el registro `ENVIO_TRAMOS` parte el antiguo tramo `smtp_y_enviados` en sus pasos reales:
  `armado`, `smtp_mime`, `smtp_conexion` (TCP + STARTTLS), `smtp_auth`, `smtp_datos` (entrega; aquí esperan los
  milters de Postfix), `enviados` (copia en Enviados por IMAP) y `borrador`; y añade `envio_id`, `dest`
  (destinatarios), `adjuntos` y `kb`. Pedido de la app Teams Maquita (envíos de 15 s o más).
- `GET /api/mail/send-segundo-plano/<id>`: mientras va «enviando», devuelve también `paso`, `paso_texto` y
  `paso_desde` (en qué paso va el envío). Se guarda aparte (`<clave>:paso`), sin pisar el estado final.

### Cambiado
- `smtp_client.send_email`: la sesión SMTP se abre paso a paso (connect, login, send_message, quit) en vez de
  `aiosmtplib.send`, para medir cada uno; mismos parámetros, tiempo máximo y DSN.

## [1.25.1] - 2026-12-17

Arreglos vistos en la prueba completa de la evidencia (17/12/2026).

### Corregido
- Tareas asignadas: al eliminar una tarea se borran también sus archivos del disco (de apoyo y de evidencia). Antes
  solo se borraban las filas y los archivos quedaban huérfanos en `task-attachments/`.
- Tareas: la descarga de archivos de apoyo y de evidencia ya no repite la cabecera `X-Content-Type-Options` (la pone
  nginx en todo `/api/`).
- Tareas: textos de «Asignar tarea» y «Alertas» pasan a tú («déjalo vacío», «Te llegarán…», «tu equipo»).

## [1.25.0] - 2026-12-17

Evidencia al completar las tareas asignadas: un reporte, un correo enviado o un enlace del Drive.

### Añadido
- Tareas asignadas: casilla «Pide evidencia al completarla» al asignar (y en «Editar»). La heredan las tareas que se
  repiten y las que pasan de una lista a tener seguimiento.
- Tareas asignadas: sección «Evidencia» en el detalle con tres formas de entregarla: **subir un archivo** (hasta
  10 MB, con antivirus), **elegir un correo** del buzón (se guarda una copia para que quien asignó la vea aunque no
  le haya llegado) o **un enlace del Drive** (solo `https` y solo sitios de la casa) para lo que pesa más.
- Tareas asignadas: aviso a quien asignó cuando se entrega evidencia; en las tarjetas, «Falta evidencia» o cuántas
  evidencias tiene.

### Cambiado
- Tareas asignadas: una tarea que pide evidencia no se completa sin ella (por el botón, el tablero o la lista); quien
  asignó sí puede cerrarla. Si no la pide, al completarla se pregunta si se quiere adjuntar evidencia.
- La evidencia de una tarea completada queda como constancia: no se puede quitar. Los archivos de evidencia no se
  mezclan con los archivos de apoyo.
- Selector de correos («Adjuntar un correo»): textos con trato de tú.

Migración: `2026-12-17-tareas-evidencia.sql` (también se aplica sola al arrancar el servidor).

## [1.24.0] - 2026-12-16

Tareas asignadas para todo el personal, con supervisores, archivos de apoyo y agenda en el calendario; correo más
rápido y sin cortes al actualizar; protección contra el fraude y preferencias de cada persona en equipos compartidos.
Es lo que corre hoy en producción (verificado con las 265 comprobaciones de la batería de humo).

### Añadido
- Tareas asignadas: archivos de apoyo (Word, txt, PDF… hasta 25 MB, con antivirus) al asignar; al pulsarlos se abren
  en el visor de documentos en solo lectura.
- Tareas asignadas: «En conocimiento», para uno o varios supervisores que ven la tarea, la comentan y reciben los
  avisos, sin poder completarla ni cambiarla.
- Tareas asignadas: registro de quién hizo cada tarea y cada paso, y resumen «Quién hizo las tareas» de los últimos
  30 días.
- Tareas asignadas: **Agenda de tareas** en el calendario. Cada tarea es un bloque con su tiempo estimado que
  termina en el plazo; quien asignó y los supervisores ven esa agenda superpuesta en solo lectura. Al mover el bloque
  más allá del plazo, el plazo se mueve con él dentro de la jornada y se avisa a quien asignó.
- Redactor: «Copiar formato» también en la pestaña Mensaje › Portapapeles.
- Precarga de correos para abrirlos al instante.
- Aviso rojo de posible fraude en el correo y marca «[FRAUDE PROBABLE]» en el asunto desde el filtro de correo.
- Iconos de acciones al pasar el ratón, como preferencia de cada cuenta (apagada por defecto).
- Bandeja de salida: botón «Editar y reenviar».
- Buscador: apartado «¿Con quién fue el correo?» y operadores `directo:`, `meenvio:`, `leenvie:` y `con:`.

### Cambiado
- Tareas asignadas: el plazo solo puede caer en la jornada de 08:00 a 17:00 (hora de Ecuador); se muestran los
  nombres reales de las personas; los selectores ofrecen solo personal activo.
- Buzones de cargo: el nombre de la persona del cargo aparece como remitente, en la firma, en el calendario y en la
  consola.
- Servidor: reinicio sin corte al publicar y mejoras de rendimiento.
- Buscador: «¿Quién lo envió?» y «¿A quién se envió?» pasan a «Más opciones».
- Servidor: el registro anota qué campo falló cuando se rechaza una solicitud inválida, sin guardar su contenido.

### Corregido
- Equipos compartidos: quien entraba después en el mismo navegador veía los colores y el tema de la persona
  anterior y, si no tenía nada guardado, se le copiaban a su cuenta. Ahora cada persona ve solo lo suyo.
- Las notificaciones push se dan de baja al cerrar sesión (ya no llegan avisos de la cuenta anterior).
- Calendario: los calendarios compartidos a veces no se dibujaban.
- Chat: la caché local guarda solo la lista de conversaciones (abrir una conversación ya no la vaciaba).
- Bandeja de salida: un correo atascado o cifrado ilegible ya no falla en silencio ni rompe la lista; aviso fijo con
  la causa cuando el servidor rechaza un correo de la cola.
- Integridad de adjuntos, conversación sin saltos y envío desde una ventana aparte.
- Redactar en ventana aparte y abrir un correo con varias cuentas.
- Base local del navegador: se maneja el bloqueo y se espera hasta 10 s.
- Tareas asignadas: una tarea vencida vuelve a «pendiente» al ampliar su plazo; en el teléfono el detalle se abre a
  pantalla completa.

### Seguridad
- Dependencias del frontend actualizadas: DOMPurify 3.5.1 y React Router 7.18.7.

## [1.23.2] - 2026-11-16

Correcciones del redactor (enlaces y firma) y de la tabla de solicitudes del panel.

### Corregido
- Redactor: lo que se escribe después de un texto vinculado ya no queda dentro del enlace.
- Redactor: si se quita la firma por error, el aviso «Se quitó la firma · Deshacer» y Ctrl + Z la devuelven; Ctrl + Z con el foco fuera del texto deshace el último cambio del mensaje.
- Panel › Recuperación entre servidores: la columna «Desde» de las solicitudes muestra la dirección IP sin la máscara («/32»).

## [1.23.1] - 2026-11-16

Tres correcciones de interfaz en el panel y en el redactor.

### Corregido
- Panel: la ayuda «¿Cómo funciona esta sección?» se cierra con Esc, con la × o pulsando fuera, y deja de tapar los campos.
- Panel › Recuperación entre servidores: «Agregar» valida cada dominio al momento; lo que no es un dominio no entra en la lista y se señala en rojo.
- Redactor: «Vincular» y «Cambiar» el enlace usan un cuadro propio del programa en lugar de la ventana del navegador.

## [1.23.0] - 2026-11-16

El redactor muestra a dónde lleva cada enlace y permite abrirlo antes de enviar.

### Añadido
- Redactor: al pasar el puntero sobre un texto vinculado (o poner el cursor dentro) se muestra a dónde lleva el enlace, con las acciones Abrir, Cambiar y Quitar; Ctrl + clic lo abre en otra pestaña. Los enlaces escritos sin protocolo se completan con `https://`.

## [1.22.0] - 2026-11-16

Recuperación entre servidores con decisión del servidor del destinatario sobre los correos ya leídos (opción y dominios
de confianza administrables desde el panel, con registro de solicitudes), botón «Incluir adjuntos del original» al
responder, y las correcciones de buscador, carpetas, pospuestos, nube y federación surgidas de las pruebas con otra
instalación. Hay una migración nueva y el panel debe reconstruirse; **cambia el comportamiento por defecto**: un correo
ya leído deja de retirarse a pedido de otro servidor, salvo opción o dominio de confianza.

### Corregido

- **Buscador y carpetas del correo: segunda tanda de hallazgos de Andes (15/11/2026)**:
  - *«Todas las carpetas» en un servidor sin buzón virtual*: daba «No se pudo cargar el correo» (404 «Folder
    'Virtual.Todo' not found») y, como la elección se guarda, dejaba a la persona sin buscador. Ahora el servidor
    dice si el buzón virtual existe (`todas_las_carpetas` en `GET /api/mail/search/capacidades`, comprobado por
    IMAP y recordado en Redis) y, si no existe, la interfaz no ofrece «Todas las carpetas», busca en la carpeta
    abierta aunque la preferencia guardada diga otra cosa y deja de lanzar consultas a `Virtual.Todo` (la que se
    hacía al no haber resultados en la carpeta). Si aun así una petición a `Virtual.Todo` responde 404, la lista
    vuelve sola a la carpeta. El ajuste nuevo `deploy/ajustes/84-dovecot-buzon-virtual.sh` crea el buzón virtual
    donde falta (ver `UPGRADING.md`).
  - *El buscador no encontraba palabras del texto*: solo se buscaba en el cuerpo en las cuentas anotadas como
    indexadas, y una cuenta se anota de noche, al terminar su indexación inicial; la creada ese día buscaba solo
    en remitente y asunto aunque Dovecot ya indexa cada correo al llegar. Ahora, con el motor de búsqueda
    instalado, las carpetas de hasta 2 000 mensajes se buscan también en el texto sin esperar a la noche.
  - *Eliminar una carpeta con subcarpetas*: la primera vez decía «Carpeta eliminada» y la carpeta seguía ahí
    (IMAP no borra en cascada: el servidor responde OK y deja el nombre mientras tenga hijas); después, 400
    «Failed to delete folder». Ahora se borran primero las subcarpetas, de la más profunda a la raíz, con sus
    suscripciones, y se comprueba que no queda nada; si queda, la interfaz muestra el motivo en vez de anunciar
    el borrado. También termina de eliminar las carpetas que el fallo anterior dejó a medias.

- **Hallazgos de la prueba completa de la interfaz hecha por Andes (15/11/2026)**:
  - *Lista de correos*: el asunto ya no desaparece cuando el correo tiene varias categorías; se muestran dos y el
    resto se resume en «+N».
  - *Redactar → «Editor»*: llamaba a una ruta que solo existe donde hay una pasarela externa (404). Ahora usa
    `POST /api/ai/review`, del propio servidor, con la misma configuración de IA que el resto.
  - *Sin IA configurada*: los botones de IA de Redactar ya no se muestran y, si la acción llega por otra vía, todos
    dan el mismo aviso.
  - *Tope de peticiones (429)*: la lista dice «Demasiadas acciones seguidas…» en lugar de «Revise la conexión»; el
    cliente de la API expone ahora el código de estado (`ErrorApi`).
  - *Sensibilidad y remitente*: elegidos justo antes de pulsar «Enviar», no llegaban al envío (el correo
    «Confidencial» salía sin su franja).
  - *Error en consola al enviar* (`reading 'commands'`): la firma que llegaba tarde tocaba un editor ya cerrado.
  - *Calendario sin chat instalado*: el evento ya no ofrece «Videollamada» ni llama a `/api/chat/reuniones`, y la
    burbuja del chat deja de sondear tras el primer 404.
  - *Nube → «Compartido conmigo»*: mostraba la unidad propia. Ahora lista lo compartido con la persona, y lo
    compartido desde el diálogo se puede descargar por su enlace (la descarga pública exigía el tipo «enlace»).
  - *Nube → «Mi perfil»*: la ruta `/api/almacen/mi-perfil` del contrato no estaba implementada (404).
  - *Nube → espacio usado*: mostraba siempre «0 B de Sin límite»; leía mal la respuesta de la cuota.
  - *Configuración → Integraciones*: «Crear clave» y «Crear» avisan qué falta en vez de no hacer nada.
  - *Textos*: tildes y trato de usted en Contactos, la nube y la invitación a la videollamada; el aviso de la escala
    dice «se guarda en su cuenta»; sin nombres de marcas en los rótulos de la nube y de Contactos.
- **Chat: el service worker pasa al repositorio (T-116, 15/11/2026)**: el chat abre sin conexión (página y
  estáticos guardados en el equipo, adjuntos ya vistos de hasta 10 MB). Solo existía en el servidor del chat de
  Maquita. Entra ya corregido: al activarse limpia únicamente sus propias copias de versiones anteriores, y no
  las del correo, con el que comparte el almacén de cachés del dominio. Piezas: `chat-sw.js`, `chat-offline.js`
  (registro), la ruta `/chat/sw.js` (sin sesión, sin caché) y su carga en la plantilla del chat. La bandeja de
  salida del chat sin conexión (fase 3) no entra todavía.

- **Editor en línea: la pestaña «AI» se desactiva también por la lista de complementos (15/11/2026)**: en un
  servidor de documentos que no conoce `customization.ai.disabled` la pestaña seguía visible (reprueba de
  Andes). Ahora se envía además `plugins.disable`; si el servidor tampoco la admite, `almacen/README.md` explica
  cómo quitarla en el propio servidor de documentos.

- **Tras la reprueba de Andes (15/11/2026)**:
  - *Sin IA configurada*, el lector ya no ofrece «Respuesta IA» ni «Resumir» (respondían 502). El botón de la
    lista pasa a llamarse «Analizar este mensaje»: no depende de la IA.
  - *Nube › «Compartido conmigo»*: cada elemento tiene «Descargar» (también en la vista de tarjetas) y un menú
    con clic derecho o «Más acciones»; la descarga es directa, y si el enlace tiene clave se abre su página.
  - *Tope de peticiones (429) con la lista en pantalla*: se avisa una vez cada medio minuto de que la lista no se
    actualizó; antes no se decía nada.
  - *Texto*: «Esta nube no tiene editor de diagramas».

- **Correo sin conexión: el service worker ya no borra las copias de otros (15/11/2026)**: al activarse borraba
  todas las cachés del dominio que no fueran la suya, incluidas las del chat (y el del chat hacía lo mismo con las
  del correo, por lo que el correo no arrancaba sin red y el candado `correo-cifrado` fallaba desde el 13/11).
  Ahora solo limpia las suyas de versiones anteriores. Falta el cambio equivalente en el service worker del chat.

- **Correo, cinta y textos: segunda tanda de hallazgos de Andes (15/11/2026)**:
  - *«Informar» y «Marcar como no deseado»*: antes de actuar se pregunta, diciendo que el remitente quedará
    bloqueado y dónde se deshace; el aviso final nombra a quién se bloqueó. Igual en la cinta, el menú del correo
    abierto, el clic derecho y la barra del lector. El «Marcar como spam» del aviso de publicidad llamaba a una
    ruta que no existe; ahora funciona.
  - *«Programar envío»*: la hora propuesta era la UTC tratada como local (5 horas adelantada en Ecuador). Mismo
    defecto corregido en el mínimo de «Posponer › Personalizado» y en la fecha inicial del asistente de reuniones.
  - *Ayuda*: «Comentarios» se dirige al correo de contacto de la instalación (y no se muestra si no hay ninguno);
    «Obtener diagnósticos» muestra la versión instalada en lugar de «v1.0».
  - *Selección*: Ctrl+clic (Cmd+clic) con un correo abierto suma ese correo y el pulsado a la selección.
  - *Textos*: tildes, signos de apertura y trato de usted en firmas, cinta y lista; «puntuación» en lugar de
    «score»; avisos de la aplicación en lugar de ventanas del navegador en las firmas.

- **Nube en celular (15/11/2026, hallazgo de Andes)**: por debajo de 768 px el menú lateral se ocultaba sin
  alternativa (sin «Nuevo», Papelera ni Compartido conmigo) y la cabecera se desbordaba. Ahora hay un botón de
  menú con panel deslizante, un botón «Nuevo» flotante y la cabecera en dos filas, sin desplazamiento horizontal.

- **Segunda tanda de hallazgos de Andes sobre la nube (15/11/2026)**:
  - *Papelera*: el menú del elemento ofrece «Restaurar» y «Eliminar definitivamente», vuelve a verse la franja con
    «Vaciar papelera» (se insertaba en un contenedor que no existe) y, tras restaurar o vaciar, la lista se recarga
    sin la caché de 30 s. El encabezado y la pestaña dicen la sección: Papelera, Destacados, Recientes, Compartido
    conmigo.
  - *Diagramas*: el Almacén del webmail no tiene editor de diagramas ni las rutas `/drawio/*`; «Nuevo» ya no ofrece
    «Diagrama» y un `.drawio` existente se explica y se puede descargar (antes: «No se pudo cargar el diagrama»).
  - *Configuración*: una cuenta normal ya no ve las herramientas de administración (recuperar archivos de otra
    persona, destino del almacenamiento, cuotas); solo su actividad, sus unidades y su espacio.
  - *Cifras de espacio*: el «Por defecto 20 GB» era un valor fijo del navegador que aparecía cuando la petición de
    administración fallaba. Las cifras salen siempre del servidor y cada pantalla dice si es la cuota de la cuenta
    o la cuota por defecto de la instalación (`GET /cuota` añade `cuota_propia`).
  - *Ayuda y texto*: el botón (?) abre una guía breve; los archivos `.txt`, `.md` y `.log` se abren con doble clic
    en un visor de solo lectura.
  - *Editor en línea*: los documentos y presentaciones nuevos declaran su idioma (antes se rotulaban «English –
    United States»); la región del editor es configurable (`ALMACEN_ONLYOFFICE_REGION`) y la pestaña «AI» queda
    oculta salvo `ALMACEN_ONLYOFFICE_IA=1`.

### Cambiado

- **Enviar tarda menos en el servidor**. Las imágenes externas de la firma se descargaban de Internet en cada envío,
  una tras otra (casi 2 s con seis imágenes; con la web de origen caída, hasta 5 s por imagen y la imagen se quitaba
  de la firma). Ahora se recuerdan 24 h por dirección (`FIRMAS_CACHE_DIRECCIONES_S`) y, si la descarga falla, se usa
  la última copia buena. Al guardar la firma en Configuración se sigue descargando siempre.
- **Filtro de adjuntos del servidor de correo: memoria de adjuntos limpios compartida**. La huella de un adjunto ya
  analizado y limpio se guarda en Redis, común a todos los procesos del filtro y resistente a sus reinicios (antes
  cada proceso tenía la suya y la misma firma se analizaba una y otra vez). Vigencia de 24 h
  (`MILTER_CACHE_LIMPIOS_S`); sin Redis sigue con la memoria de cada proceso. Solo se recuerdan resultados limpios.
- **«Deshacer» el envío dura 3 segundos** (antes 5).
- **Aviso al enviar**: sin cuenta atrás ni «Enviando…»; un aviso corto con «Deshacer», y el correo recién enviado
  se ve en la lista mientras el servidor lo entrega.
- **Buscador del correo, palabra por palabra**: cada palabra escrita se busca por separado y puede estar en un sitio
  distinto del correo (remitente, destinatarios, copia, asunto o texto). Antes todo lo escrito tenía que aparecer junto
  en un mismo campo: un nombre y una palabra del asunto no encontraban nada. Lo que va entre comillas sigue siendo una
  frase. Medido con 156 búsquedas reales de varias palabras: 107 traen ahora más resultados.
- **Las tildes ya no cuentan al buscar personas**: «barbara» encuentra a «Bárbara» y «raices» a «Raíces» también en
  remitente, destinatarios y copia (el índice de texto solo las quitaba en asunto y cuerpo). Vale igual para `de:`,
  `para:` y `copia:`, y para la copia (CC), que antes no se miraba.
- **Códigos con guion**: «T-53» o un asunto pegado con guiones y paréntesis ya no dan cero por un trozo de una letra.
- **Buscar con el filtro «No leídos» puesto**: una búsqueda nueva quita el filtro (el correo ya leído no aparecía).
- **Buscar un valor («205,6», «1.250,00»)**: el valor se busca entero y la coma y el punto valen lo mismo. Antes la coma
  partía lo escrito y «205,6» buscaba solo «205» (2 534 correos en un buzón de prueba). Como el índice de texto no
  distingue un valor de sus trozos, el servidor comprueba el valor exacto en el asunto y en el texto de los resultados
  más recientes y los pone delante («205,6» acierta también en «205,60»; no en «1.205,6» ni en «205,65»).
- **Frase entre comillas, primero la frase tal cual**: el índice trataba «"informe mensual"» como dos palabras sueltas.
  Ahora los correos que traen la frase seguida (en el asunto o en el texto) van delante.
- **«¿Quiso decir…?» con varias palabras**: corrige cada palabra y propone la frase entera, primero la combinación que
  es el nombre de una misma persona («fernado pachco» → «fernando pacheco»). Conserva las comillas y, si la búsqueda
  solo encontró coincidencias en el contenido, se ofrece también encima de esos resultados.

### Añadido

- **Panel: «Recuperación entre servidores» (16/11/2026)**. La política sobre los correos ya leídos se administra
  desde el panel (Seguridad → «Recuperación entre servidores»), sin editar el `.env` ni reiniciar: opción «retirar
  correos ya leídos a pedido de cualquier servidor», lista de dominios de confianza y tabla con las últimas
  solicitudes recibidas de otros servidores. Guarda solo un superadministrador y queda en la auditoría del panel.
  Lo guardado en el panel manda sobre el `.env`; mientras no se guarde nada, la pantalla muestra y rige lo del
  `.env`. Migración nueva `migrations/2026-11-16-recuperacion-entre-servidores-politica.sql` (idempotente); tras
  actualizar, reconstruir el panel (`npm ci && npm run build` en `admin-panel/frontend`) y reiniciar `maquita-admin`.

- **Recuperación entre servidores: los correos ya leídos los decide el servidor del destinatario (16/11/2026)**.
  Acordado con otra instalación de la suite tras la prueba cruzada:
  - *Por defecto ya no se retira un correo leído cuando lo pide otro servidor*: se queda en el buzón, el servidor
    responde `leido_no_retirado` y quien lo pidió envía al destinatario el aviso de «enviado por error», como a un
    servidor no compatible (una versión anterior no conoce ese estado y hace lo mismo). **Cambio de
    comportamiento**: antes se retiraba aunque estuviera leído.
  - *Opción de cada instalación*: `RECALL_FEDERADO_RETIRAR_LEIDOS=true` lo permite para todos;
    `RECALL_FEDERADO_DOMINIOS_CONFIANZA` (dominios separados por coma) lo permite solo para esos dominios
    (`federacion/recuperacion_politica.py`).
  - *Auditoría*: toda solicitud confirmada de otro servidor queda en `audit_log` del servidor del destinatario, se
    retire o no: remitente, fecha, Message-ID, IP y, en el detalle, `pedido_por_otro_servidor`,
    `dominio_solicitante` y `retirado`.
  - Dentro de una misma instalación no cambia nada. La comprobación previa sigue sin revelar si el correo fue
    leído. Detalle en `docs/RECUPERACION-ENTRE-SERVIDORES.md`.

- **Responder con los adjuntos del original (16/11/2026)**: al responder a una persona o a todos, si el correo
  original trae archivos adjuntos, el redactor muestra debajo del asunto la franja «El correo original tiene N
  archivos adjuntos que no van en esta respuesta» con el botón **«Incluir adjuntos del original»** (lo tenía
  Zimbra y lo pidió el personal). No se cargan solos; al pulsarlo entran al redactor como en un reenvío: se ven,
  se pueden abrir y se puede quitar alguno. Funciona desde la vista del correo, la barra superior, el menú de la
  lista, las teclas `r`/`R` y las respuestas sugeridas (`compose/IncluirAdjuntosOriginal.tsx`, dato
  `respuesta_de`). Solo interfaz: sin cambios en el servidor.

- **Filtro de adjuntos: un adjunto sin analizar ya no pasa en silencio**. Si el análisis de un adjunto agota su
  tiempo o falla el motor, el correo se entrega igual, pero con la cabecera `X-Maquita-Scan: sin-analizar=N`, una
  línea `ADJUNTO_SIN_ANALIZAR` en el registro y una anotación en el contador que vigila `vigilar-milter.sh`.
- **Registro de tiempos de cada envío**: una línea `ENVIO_TRAMOS` por correo enviado con lo que tardó cada paso del
  servidor (límites, protección de datos, firma, antimalware, entrega y copia en Enviados). Solo mide.
- **Configuración → Apariencia**: cada persona elige el color principal y cómo ve su correo; la elección sigue a la
  cuenta.
- **Imágenes del cuerpo de un correo**: menú «⋮» sobre cada imagen para descargarla.
- **Adjuntos**: abrir en una pestaña aparte del navegador, preferencia de cómo se abren al hacer clic y tamaño de la
  vista previa.
- **Búsqueda en todas las carpetas**: un correo que está en varias carpetas se muestra una sola vez, con una nota.
- **Aplicación de escritorio**: «Bandeja de salida» con los correos pendientes de salir y vista «Tareas» disponible
  sin conexión (solo lectura) para las listas ya abiertas.
- **Equipos administrados**: comando propio de soporte para reparar el acceso remoto de un equipo.
- **Panel, tablero inicial: tarjeta de verificación en dos pasos**. Muestra cuántas cuentas activas la tienen activa, cuántas faltan y cuántas de las obligadas siguen sin activarla, y lleva a la lista de buzones ya filtrada por las que faltan (`/mailboxes?dos_pasos=sin`).
- **Panel → Buzones: quién tiene la verificación en dos pasos**: la lista muestra en cada cuenta el distintivo
  «2 pasos: Activa / Sin activar», un filtro («Todas», «Con verificación en dos pasos», «Sin verificación en dos
  pasos») que se combina con la búsqueda, y el recuento «N de M cuentas activas la tienen activa». Las cuentas
  obligadas a usarla (las de administración del correo) que aún no la activaron salen señaladas y contadas aparte.
  Cuenta como activa solo la que la persona ya confirmó con un código. La API de buzones acepta `dos_pasos=con|sin`
  y hay un recuento en `/api/mailboxes/dos-pasos/resumen`. Sin migración.
- **Panel, Alertas de seguridad: botón «Enviar mensaje» a la persona**. Cuando los intentos fallidos de entrar a
  una cuenta vienen todos del país o de la red interna (lo habitual: un celular u otro programa de correo con una
  contraseña anterior guardada), la alerta ofrece escribirle. Se abre el mensaje ya redactado, en lenguaje llano y
  de usted, con el destinatario fijo y el asunto y el texto editables: qué detectó el servidor y cuándo, qué debe
  hacer (actualizar la contraseña guardada o quitar la cuenta y volver a agregarla; avisar si no reconoce el
  equipo) y qué pasará si no lo atiende (Tecnología desactivará el acceso desde ese equipo; el correo por la web
  sigue). Sale con el remitente de los avisos del servidor (`ORG_REMITENTE_AVISOS`) y las respuestas van a
  Tecnología. Cada envío queda registrado (quién, a quién, cuándo y el texto) y la alerta muestra «Mensaje enviado
  el … por …»; si ya se escribió a esa cuenta en las últimas 24 horas, pide confirmación. No se ofrece en los
  ataques del exterior ni en cuentas ya protegidas, y no cierra ningún acceso: solo avisa. Requiere la migración
  `2026-11-13-alertas-mensajes-a-personas.sql`; sin ella, la pantalla sigue como antes. Ajustes opcionales en
  `organizacion.env`: `ORG_REMITENTE_MENSAJES_ALERTAS`, `ORG_CORREO_TECNOLOGIA` y `ORG_URL_APP_CORREO` (enlace de
  la aplicación de correo; vacío por defecto: el mensaje no la menciona).
- **Sesiones por dispositivo y aviso de ingreso desde un equipo nuevo**. En Configuración → Seguridad, las sesiones
  abiertas se agrupan por equipo y se pueden cerrar una a una, por equipo, todas las demás o todas; Tecnología tiene una
  vista «Sesiones» con el resumen por cuenta. Cuando la cuenta se abre en un equipo que no había usado antes, la persona
  recibe un correo con el dispositivo, la fecha y el lugar (ciudad y país por la dirección de quien entra, o «red
  interna»), y un aviso al teléfono si lo tiene registrado. El primer equipo de cada cuenta se anota sin avisar. La
  persona puede apagarlo en esa misma pantalla y Tecnología para todos con `AVISO_INGRESO_NUEVO=0`. Cada navegador
  recibe un identificador aleatorio propio; hay un tope de 15 sesiones por cuenta.
- **Avisos de correo al instante para la app móvil, sin servicios de Google**. Al registrar el teléfono
  (`POST /api/mobile/register-device`, con sesión) el servidor le entrega un tema secreto del ntfy propio; cuando llega
  un correo, publica ahí un aviso **sin contenido** («hay correo nuevo» y la cuenta) y la app pide el detalle con su
  sesión. Deja de avisarse al dar de baja el teléfono, al cerrarse su sesión, si apaga los avisos o si lleva 45 días
  sin sincronizar. Un teléfono con varias cuentas tiene un tema por cuenta. Requiere `NTFY_TOKEN` y la migración
  `2026-11-13-avisos-app-movil.sql`; sin ntfy configurado, todo sigue como antes.
- **Panel, Alertas de seguridad: cuentas bloqueadas por escribir a muchas personas**. El vigilante de envío masivo
  desactivaba la cuenta y el administrador solo se enteraba cuando la persona llamaba. Ahora el bloqueo aparece en
  Alertas explicado en lenguaje llano (cuántos correos, a cuántas personas, por qué listas) y con la decisión a un clic:
  «Es correcto» (le permite escribir a esas listas y reactiva la cuenta), «Reactivar la cuenta» o «Dejar bloqueada».
  Los permisos son por cuenta y lista (`outbound_anomaly_permisos`), se ven y se quitan en la misma pantalla y no
  cambian quién puede escribir a la lista. Requiere la migración `2026-11-13-permisos-envio-a-listas.sql`.
  También se puede dar el permiso **por adelantado** («Permisos para escribir a listas»: persona y lista), sin esperar
  a un bloqueo. El correo de aviso del vigilante se reescribió en lenguaje llano y dice dónde resolverlo.
  La franja de alertas al entrar al panel avisa también de las cuentas bloqueadas por este motivo.
- **Vigilante de envío masivo: el correo entre cuentas de la casa no cuenta**. Solo suman los destinatarios de fuera
  (dominios que el servidor no aloja); una jefatura que escribe a una lista interna ya no queda bloqueada. Cada
  destinatario se cuenta una vez aunque haya reintentos. `CONTAR_INTERNOS = True` en el guion vuelve a lo anterior.
- **Vigilante de envío masivo**: respeta esos permisos y los remitentes autorizados de cada lista, espera a conocer las
  entregas antes de bloquear y guarda a quién iba el envío.
- **Resultados en otras carpetas**: si al buscar dentro de una carpeta no hay ningún resultado y en el resto del
  correo sí, la búsqueda pasa sola a todas las carpetas y lo explica, con un botón para volver. (El recuento de
  «N resultados más en otras carpetas» en cada búsqueda se retiró el mismo día: lanzaba una búsqueda en todo el
  correo por cada búsqueda normal y saturaba el disco de buzones.) Medido: en 9 de cada 10 búsquedas había más resultados
  en otras carpetas, y 1 de cada 3 búsquedas «sin resultados» sí tenía el correo en otra carpeta.
- **«¿Quiso decir…?»**: cuando una búsqueda no encuentra nada y parece un nombre mal escrito, propone la forma correcta
  a partir del directorio y de la agenda de la persona (`GET /api/mail/search/sugerencias`).
- **Memoria breve de resultados**: los resultados de una búsqueda con texto se recuerdan un minuto, para que bajar por
  la lista o pasar a «todas las carpetas» no repita la búsqueda entera (hasta 30 s en buzones grandes).
- **Panel, Flota: túnel de soporte para equipos fuera de la red**. En la ficha de cada equipo, «Abrir túnel de
  soporte» (15, 30, 60 o 120 minutos) y «Cerrar túnel», con motivo obligatorio y la confirmación reforzada
  (escribir «CONFIRMO»), cuenta atrás en vivo y una pestaña «Túnel de soporte» con la auditoría: quién lo pidió, a qué
  equipo, cuándo, con qué resultado y cuánto duró. Órdenes nuevas `abrir_tunel_soporte` y `cerrar_tunel_soporte`
  (solo a un equipo cada vez, validez de 2 horas y 12 como máximo); la carga firmada lleva los campos del túnel en el
  nivel superior, que es donde los lee el agente. Rutas nuevas `GET /api/flota/tunel/estado` y
  `GET /api/flota/tunel/auditoria` (solo operadores). El puerto de cada equipo (22001-22999) lo reparte el servidor.
  La clave privada del equipo, si va en la orden, solo existe dentro de la carga firmada: no se guarda en
  `parametros`, no se anota en ningún registro ni se devuelve al navegador, y se retira de la carga guardada en cuanto
  el equipo contesta, la orden se anula o caduca (queda constancia en `flota_registro`). Sin migración. Ajustes:
  `FLOTA_TUNEL_HOST`, `FLOTA_TUNEL_HOST_INTERNO`, `FLOTA_TUNEL_PUERTO_SSH` (443) y `FLOTA_TUNEL_USUARIO` (`tunel`).
  El modo automático (un par de claves nuevo en cada apertura, registrado y revocado en el servidor de túneles por
  SSH con la clave de host fijada) queda programado y **apagado**: se activa con `FLOTA_TUNEL_BROKER=true` y los
  ajustes `FLOTA_BROKER_*` (ver `admin-panel/backend/app/flota/broker.py`).
- **Resultados de búsqueda por niveles**: al buscar varias palabras, un valor o una frase, la lista trae primero las
  coincidencias exactas —todas las palabras en el remitente, los destinatarios, la copia o el asunto (las de persona, en
  un mismo campo), o correos de la persona que se llama así— y después, tras el rótulo «Coincidencias en el contenido
  del correo», las que solo coinciden dentro del texto. Cada grupo va por fecha y no se pierde ningún resultado. Medido
  en un buzón de 209 847 correos: de los 50 primeros resultados de «fernando pacheco» eran de esa persona 19; ahora, los
  50. La respuesta de `GET /api/mail/messages/{carpeta}` añade `total_exactos` y, por mensaje, `coincidencia`
  («exacta» o «contenido»); son campos opcionales y una sola palabra se busca como antes. Toda orden nueva al servidor
  de correo tiene tope de tiempo: si lo agota, la conexión se cierra y la lista sale como siempre.

### Corregido

- **Informe de Andes del 15/11/2026** (dos servidores actualizados a la rama principal):
  - **Guardar ajustes daba 500 fuera de la instalación de origen**: faltaba la migración de
    `user_preferences.acuse_lectura` (la orden solo estaba en la documentación). Añadida
    `migrations/2026-11-15-preferencias-acuse-lectura.sql`, una prueba que exige migración para toda columna
    que el código escribe en `user_preferences` y la prueba de humo `ajustes` (lee y vuelve a guardar).
  - **nginx no arrancaba tras reiniciar el servidor con ActiveSync**: escucha en la IP del puente de Docker y
    podía subir antes que Docker. El instalador de ActiveSync y el ajuste 83 hacen que arranque después y
    reintente si falla.
  - **«La base local del navegador no responde» en un navegador limpio**: la migración a caché cifrada creaba
    la base vacía y retenía la conexión, y eso bloqueaba la creación de los almacenes. Ya no la crea ni la retiene.
  - **Sin chat instalado ya no se pide `/api/chat/conversations`**: si el panel no decidió nada, el chat se da
    por activo solo donde existe (otro origen, o `CHAT_INTERNAL_URL` en el `.env` del correo).
  - **Los temporizadores del asistente respetan el «disable»**: el ajuste 56 los enciende una sola vez; después
    manda lo que decida la organización.
  - **Sin IA configurada no se enseña el asistente** (`GET /api/ai/disponible`, que solo mira la configuración), y
    un 502/503/504 de `/api/ai/*` o `/api/rag/*` ya no enciende «El servidor de correo no responde».
  - **Marca fija**: el panel del asistente decía «IA de Maquita»; ahora «IA propia».
  - **Filtro por país sin filtro (ajuste 82)**: la lista abierta incluye IPv6; antes quien llegaba por IPv6
    recibía 444. Se regenera con `geo-nginx-rebuild.sh`.
  - **Ajuste 81**: tras recargar Dovecot prueba una clave inventada; si entrara, reinicia y, si persiste, restaura.
  - **Validador, TLS/SNI**: un `SSL_accept error` de un escáner (IPv6 o con puerto) ya no se anuncia como
    «malformed BASE64 / lookup problem»; esas dos líneas siguen siendo fallo y lo demás es aviso con la línea.
  - **logrotate de sitios-waf**: `sitios-waf.log` estaba repetido con la regla de serie de nginx y logrotate
    descartaba el bloque entero cada noche; ahora solo rota los registros por sitio.
  - Tras su prueba de la rama: **sin app móvil publicada ya no se pide su manifiesto** (era un 404 en cada carga;
    `/api/branding` trae `app_movil`), y la prueba de humo `ajustes` admite `HUMO_CONECTAR` para servidores
    detrás de un proxy.
- **Redactor: la ventana del correo se duplicaba y parpadeaba**. Al ir a Calendario, Contactos o Configuración y
  volver, el correo en redacción se «recuperaba» otra vez (1, 2, 4, 7 ventanas), con varios guardados de borrador a
  la vez: de ahí los borradores repetidos y, si se enviaba más de una copia, los envíos repetidos. La recuperación
  ocurre ahora una sola vez por carga de página; lo recuperado de otra pestaña se abre minimizado, sin quitar lo que
  se está escribiendo, y una pestaña abierta ya no pierde su correo a manos de otra (señal de vida con Web Locks).
- **Redactor: una tecla fuera del texto minimizaba el correo o abría otro**. Con el cursor fuera del cuerpo, una
  flecha abría otro mensaje y la «n» un correo nuevo. Los atajos de la lista quedan en pausa mientras hay un correo
  en redacción a la vista.
- **La página se recargaba sola con un correo abierto** al sincronizar las preferencias de la cuenta. Con un correo
  en redacción ya no se recarga.
- **Publicar una versión recargaba las páginas abiertas** («como si alguien pulsara F5»): el guion de despliegue
  borraba y volvía a copiar la carpeta publicada. Ahora arma la carpeta nueva aparte y la cambia en un solo paso, y
  no permite dos despliegues a la vez.
- **Cola de salida: un correo no se envía dos veces**. Cada intento de envío lleva un identificador único que el
  servidor reconoce; un reintento por conexión lenta o adjunto pesado ya no repite el correo.
- **«Deshacer» tras enviar conserva los adjuntos** del correo que se vuelve a abrir.
- **Tablas pegadas desde hojas de cálculo o procesadores de texto** conservan colores, bordes y alineación.
- **Multicuenta: se abría el correo de otra cuenta**. La copia local de los correos se guardaba por «carpeta y número»
  sin distinguir la cuenta; con una cuenta asignada, si fallaba la red se abría el correo con el mismo número de la
  cuenta propia. Ahora cada cuenta guarda sus copias aparte y lo guardado antes se borra una vez por equipo.
- **El aviso «Actualizando a la nueva versión…» se quedaba para siempre** si había un correo en redacción (aunque
  estuviera minimizado): la página seguía con la versión anterior y, tras un cambio de la base local, el editor no
  cargaba. Al aplazarse la recarga, el aviso se convierte en un botón para actualizar.
- **Base local del navegador con versión más nueva**: si otra pestaña ya la subió de versión, se abre la que haya en
  vez de fallar.
- **Redactor con muchos destinatarios**: con 50 o más, las fichas de «Para» tapaban el asunto y el cuerpo. La lista
  crece hasta unas cuatro filas y luego tiene su propia barra de desplazamiento.
- **Una carpeta dejaba de abrirse por un solo correo mal formado**: si un correo traía un salto de línea dentro del
  nombre de un destinatario, la lista entera de la carpeta respondía con error. Ahora esa cabecera se lee tal como
  vino y la carpeta se lista y el correo se abre con normalidad.
- **Buscar en «todas las carpetas» letra a letra**: la primera letra tecleada ya lanzaba una búsqueda de esa sola
  letra sobre todo el correo (hasta 20 s y cientos de miles de resultados). Ahora espera a tener 3 letras y a que la
  persona deje de escribir, como dentro de una carpeta.
- **Chat sin módulo de reuniones**: en una instalación sin la tabla de reuniones programadas, el servicio de
  recordatorios dejaba un error por minuto en el registro. Ahora lo detecta, lo anota una sola vez y queda en pausa.
- **Una búsqueda larga ya no se queda viva en el servidor de correo**: el listado de correos (carpeta o búsqueda) tiene
  un tope de 45 s y se corta también si el navegador cerró la petición; en ambos casos la conexión con el servidor de
  correo se cierra en el acto en vez de seguir trabajando para nadie. El 13/11 una búsqueda en todas las carpetas
  estuvo cinco minutos leyendo buzones después de que el navegador dejara de esperarla.

## [1.21.1] - 2026-11-13

El chat del repositorio se pone al día con el que está en servicio (llamadas, archivos, contadores y un tema nuevo en
vista previa) y se corrige la burbuja del chat. Reinicia el servicio de chat: hay rutas y eventos nuevos.

### Añadido

- **Chat, llamadas y reuniones**: un solo timbre por persona (al contestar en un equipo, los demás callan); botón de
  cámara siempre presente en la llamada de voz; estado «en una reunión»; grabaciones en el Drive; en la conferencia,
  aro alrededor de quien habla y micrófono apagado visible en cada mosaico.
- **Chat, archivos**: lista de archivos por conversación y general (página «Archivos») y aviso al enviar un documento
  con el mismo nombre y contenido distinto.
- **Chat, respuesta rápida** desde la notificación y **contadores por socket** (no leídos y llamadas perdidas).
- **Chat, sección «Llamadas» rehecha**: historial con filtros, grabaciones y marcación rápida.
- **Tema nuevo del chat (Fluent 2), en vista previa**: no cambia nada para quien no lo active (`/chat/?tema=fluent` o
  la variable opcional `CHAT_TEMA_PREVIA_USUARIOS`, ver `UPGRADING.md`).

### Corregido

- **Burbuja del chat con el tema nuevo**: en la burbuja del correo y de la nube, y en teléfonos, la lista de
  conversaciones quedaba en 352 px y el alto reservaba una barra que ahí no existe; se veía cortada. Ahora ocupa
  todo el recuadro. En «Llamadas», la hora ya no se sale de la fila.
- **Burbuja del chat dentro de la app de escritorio**: ya no se pinta, porque la app tiene su propio botón Chat
  (requiere la marca de nginx de `deploy/webmail/nginx/cliente-escritorio.conf`; sin ella nada cambia).
- **Alerta «el socket del chat se cae»**: cuenta solo las caídas, no los reintentos mientras sigue caído, y descarta
  las que ocurren en el mismo minuto en tres o más equipos (reinicio del servidor). Antes daba falsas alarmas.

## [1.21.0] - 2026-11-12

Avisos de «correo no entregado» explicados en español para quien no es técnico, asuntos sin marcas de SPAM puestas
por otros servidores y sello de firma electrónica nítido.

### Añadido

- **Rebotes explicados en español**: al abrir un aviso de «correo no entregado», encima del texto técnico aparece por cada
  destinatario qué pasó, de quién es el problema y qué hacer (buzón lleno, dirección o dominio mal escritos, cuenta
  desactivada, correo demasiado grande, rechazo del servidor de destino, sin conexión, entrega demorada). El detalle
  técnico queda plegado para enviarlo a Tecnología.

### Cambiado

- **Asuntos sin marcas de SPAM ajenas**: se quitan del asunto las marcas que ponen otros servidores («[===SPAM===]»,
  «***SPAM***», «[SPAM]»…), que volvían en cada respuesta y hacían creer que nuestro servidor consideraba spam la
  conversación. También los «�» que traen algunos boletines con emojis dañados.

### Corregido

- **Firma electrónica de PDF**: el sello visible (QR y «Firmado electrónicamente por…») se dibuja con trazos y texto
  reales en lugar de una imagen. Antes el visor reducía esa imagen y el sello salía gris y borroso junto a los de
  FirmaEC; ahora se ve negro y definido a cualquier tamaño y al imprimir. Si no se pudiera generar, se usa el anterior.

## [1.20.0] - 2026-11-12

Búsqueda más útil para quien no es técnico: buscar por una persona trae también lo que ella escribió y otro reenvió, y
el panel de búsqueda avanzada pregunta en lenguaje llano y dice en una frase lo que va a buscar.

### Añadido

- **Búsqueda avanzada en lenguaje llano**: el panel pregunta («¿Quién lo envió?», «¿Qué decía el asunto?», «¿De cuándo es?»),
  guarda lo poco usado en «Más opciones», ofrece el tamaño como lista y dice en una frase lo que va a buscar, en lugar
  de mostrar la consulta con operadores. Botón «Limpiar».
- **Búsqueda por remitente con reenviados**: `de:persona` (y el botón «Solo de «…»» de la barra «Acotar») trae también los
  correos que esa persona escribió y otro reenvió: asunto con marca de reenvío y su nombre en el cuerpo. Solo en buzones
  con índice de texto. Operador nuevo `reenviado:persona` para ver únicamente esos.

## [1.19.0] - 2026-11-12

La recuperación de correos y las reacciones entre servidores funcionan entre instalaciones de países distintos: el filtro
por país del puerto 443 pasa del cortafuegos a nginx, que cierra el webmail por país y deja abiertas las rutas entre
servidores y el enlace seguro. Las instalaciones existentes lo reciben con el ajuste 82 (automático al actualizar).

### Cambiado

- **Filtro por país del puerto 443: de nftables a nginx.** El webmail sigue cerrado fuera de los países permitidos,
  pero quedan abiertas a todo el mundo las rutas entre servidores (`/api/federacion/`: recuperación y reacciones), el
  enlace seguro (`/api/safelink`) y `/.well-known/`. Sin esto, dos instalaciones en países distintos no podían
  recuperar correos ni intercambiar reacciones si alguna filtraba por país. La lista de nginx sale de los mismos
  conjuntos del cortafuegos (`geo-nginx-rebuild.sh`); IMAP y envío siguen filtrados en el cortafuegos. Instalaciones
  existentes: ajuste 82 (respalda, valida nginx y solo entonces retira la regla del 443). De paso queda filtrado HTTP/3.

## [1.18.1] - 2026-11-12

Enlace seguro: los enlaces que salen de la instalación (al enviar, responder, reenviar o copiar desde el lector) llevan
su destino real, de modo que abren en cualquier país aunque el servidor de correo filtre por país. Tras actualizar,
reiniciar también el filtro de entrada (`maquita-milter`) si la instalación lo usa.

### Corregido

- **Enlace seguro**: al enviar un correo (también al responder o reenviar), los enlaces de nuestra pasarela vuelven a
  su destino real, de modo que quien los recibe en cualquier país puede abrirlos sin pasar por el servidor de correo.
  Los enlaces de los dominios de la casa ya no se envuelven.
- **Enlace seguro al copiar**: en el lector, el enlace que se copia («Copiar dirección de enlace», o seleccionar y
  copiar) es el destino real y no la envoltura; el clic sigue pasando por la revisión del enlace seguro. Así un enlace
  pegado en un chat u otro programa abre en cualquier país.

## [1.18.0] - 2026-11-12

Seguridad: cuentas «solo webmail» (cierra IMAP, POP3 y SMTP por cuenta) y sección «Alertas de seguridad» en el panel,
con aviso al entrar. Correcciones en tareas asignadas (subtareas visibles para quien recibe la tarea), contactos y panel
de carpetas. Para instalaciones existentes: aplicar `migrations/2026-11-12-cuentas-solo-webmail.sql` y el ajuste 81
(`deploy/ajustes/81-dovecot-cuentas-solo-webmail.sh`), y compilar de nuevo el panel de administración.

### Corregido

- **Contactos**: el «+» junto al remitente ya no se queda en un visto mudo cuando la dirección existía. Si el contacto
  estaba sin nombre (importado del historial) le pone el del correo; si tenía otro nombre, pregunta antes de cambiarlo;
  y dice en una frase qué hizo. El nombre nuevo se refleja también en el autocompletado de destinatarios.
- **Tareas asignadas**: quien recibe una tarea ya ve sus subtareas y puede marcarlas como hechas (el servidor se las
  negaba porque la tarea no está en sus listas). Al añadir subtareas a una tarea asignada se avisa a las demás
  personas de la tarea, una vez por tanda.
- **Panel de carpetas**: la barra para ensanchar el panel ya no tapa la barra de desplazamiento de las carpetas; cada
  una tiene su propia franja y se puede arrastrar la de desplazamiento con el ratón.

### Añadido

- **Cuentas solo webmail** (panel de administración → Seguridad): cierra IMAP, POP3 y SMTP cuenta por cuenta, sin
  tocar el resto del servidor. En una cuenta protegida, quien pruebe la contraseña desde fuera recibe «contraseña
  incorrecta» aunque acierte; el webmail y las contraseñas de aplicación siguen funcionando. La pantalla muestra
  si está activo o inactivo y una indicación por cuenta (si usa Outlook o celular, si recibe intentos fallidos).
  Requiere la migración `2026-11-12-cuentas-solo-webmail.sql` y el ajuste 81.
- **Alertas de seguridad** (panel de administración): al entrar, una franja avisa si hay algo pendiente. La sección
  explica en lenguaje llano qué cuentas reciben intentos de adivinar su contraseña (tres o más direcciones que fallan
  y nunca acertaron), sugiere la acción y ofrece el botón «Cerrar IMAP y SMTP»; reúne también los inicios de sesión
  riesgosos y las anomalías abiertas. La franja nombra también las cuentas «por revisar» (fallos desde el país o la
  red interna) y la lista pone primero lo que pide actuar.

## [1.17.0] - 2026-11-11

El correo nuevo aparece en segundos, sección «Programados» (los envíos salen aunque no haya sesión iniciada), borradores
sin duplicados, reacciones en la campanita y en la lista, y errores de la interfaz con su ubicación en la telemetría.
Paso manual para instalaciones existentes: copiar `scripts/aviso_entrega_filtro.py` junto al filtro de correo y actualizar
`spam-filter-service.py` (sin eso todo funciona, pero el correo nuevo se sigue viendo con la espera de 45 s).

### Añadido
- **Los errores de la interfaz llegan a la telemetría con su ubicación** (archivo, línea, primeras líneas de la pila y pantalla), también desde un navegador normal; antes solo los enviaba la aplicación de escritorio y sin decir dónde. Sin contenido de correos; como mucho 10 por sesión (lib/erroresNavegador.ts).

### Cambiado
- **El correo nuevo aparece en segundos.** El webmail preguntaba al buzón cada 45 s; ahora el filtro de correo avisa al reinyectar cada mensaje (`scripts/aviso_entrega_filtro.py` → `POST /api/interno/correo-en-camino`, solo desde la propia máquina) y el sondeo de ese destinatario corre enseguida. Los 45 s quedan como tope. Instalaciones existentes: copiar `scripts/aviso_entrega_filtro.py` junto al filtro (`/opt/maquita-mail-filter/`) y actualizar `spam-filter-service.py`.

### Añadido
- **Reacciones: aviso en la campanita y marca en la lista.** Quien envió el correo recibe una notificación en la campanita cuando alguien reacciona (aunque no esté conectado en ese momento), y los correos con reacciones llevan una marca con los emojis y el total en la lista.

### Corregido
- **Un envío programado sale aunque la persona no tenga sesión iniciada** (equipo apagado, sesión cerrada): antes quedaba pendiente hasta que volviera a entrar. Sin sesión viva se usa la credencial maestra del servidor de correo.

### Añadido
- **Sección «Programados»** en el panel de carpetas: lista de los correos programados para enviar más tarde (con el número de pendientes), «Cambiar fecha», «Editar» (vuelve a la redacción) y «Cancelar envío». Los envíos que fallan quedan a la vista con «Reintentar…», y al salir o fallar un envío programado se avisa en pantalla.

### Corregido
- **Una carpeta renombrada con punto no se podía abrir** (error 400): el punto especial «․» que la interfaz usa en lugar del punto normal no estaba entre los caracteres aceptados. La validación de nombres de carpeta pasa a un solo sitio (app/mail/nombre_carpeta.py) y rechaza solo lo peligroso para IMAP.
- **Borradores repetidos.** Dos guardados casi simultáneos del mismo borrador dejaban dos copias (el segundo llegaba con el identificador viejo, o sin él). Ahora el servidor pone en fila los guardados de cada persona, traduce un identificador viejo al vigente y no duplica un borrador nuevo idéntico a otro creado hace segundos (`app/mail/services/borrador_cadena.py`).

## [1.16.0] - 2026-11-11

Toda la personalización se guarda en la cuenta, colores para las carpetas, búsqueda que se acota con un clic y
confirmación de lectura permanente. Sin migraciones ni pasos manuales.

### Añadido
- **Toda la personalización se guarda en la cuenta**: tema claro/oscuro, carpetas favoritas, orden de la lista, chinchetas, secciones plegadas, cinta contraída, «Mi día», zoom, ajustes de firma, vistas de Tareas, Seguimiento y la Nube, entre otras. Siguen a la persona en cualquier navegador o equipo (`lib/preferenciasCuenta.ts`). Lo propio del equipo (cachés, cifrado, descargas sin conexión) no se sincroniza.

### Cambiado
- `PUT /api/settings`: el campo `vista` se fusiona por clave en lugar de reemplazarse entero.

### Añadido
- **Pedir siempre confirmación de lectura**: Configuración → General → «Pedir siempre confirmación de lectura en los correos que envío». Queda guardado en la cuenta; cada correo nuevo sale con la confirmación marcada y se puede quitar en uno concreto desde Opciones → Seguimiento.

### Añadido
- **Acotar una búsqueda con muchos resultados**: sobre la lista se indica cuántos resultados hay y, con un clic, se limita al remitente, al asunto, a los últimos 30 días, al año en curso o a los que traen adjuntos. La opción elegida queda escrita en la caja de buscar (de:, asunto:, despues:, tiene:adjunto) y «Quitar filtros» vuelve a la búsqueda simple.

### Añadido
- **Colores para las carpetas**: clic derecho en una carpeta → «Color de la carpeta…» y se elige entre diez colores (o «Sin color»). El icono de la carpeta se pinta de ese color; el color acompaña a la carpeta al renombrarla y se guarda en la cuenta, así que se ve igual en cualquier navegador o equipo.

## [1.15.0] - 2026-11-11

Reacciones a los correos (también entre servidores de la suite), preferencias de «Vista» guardadas en la cuenta, panel de
carpetas ajustable y contador de no leídos en carpetas con tildes. El actualizador aplica solo las tres migraciones.

### Añadido
- **Reacciones entre servidores de la suite.** Si quienes tienen el correo están en otro servidor que usa esta suite, la reacción también les llega (y se actualiza o se quita allí). El otro servidor solo la acepta de alguien que figura en ese correo y si el servidor de esa persona confirma el aviso; sin claves compartidas. A servidores que no usan la suite (Gmail, Outlook…) no se envía nada. `REACCIONES_ENTRE_SERVIDORES=false` lo apaga. Migración `2026-11-11-reacciones-entre-servidores.sql`.

### Corregido
- **El contador de no leídos no aparecía en las carpetas con tildes o caracteres especiales** (Dirección, Planificación…): el nombre se codificaba dos veces al pedir el conteo y el servidor respondía que la carpeta no existía.

### Añadido
- **Reacciones a los correos**, como en Outlook: carita junto a Responder con 👍 ❤️ 🎉 😂 😮 😢. No envía ningún correo: la reacción se guarda junto al mensaje y la ven al instante quienes tienen ese correo en este servidor; a quien lo envió le sale un aviso. Una por persona (otra la cambia, la misma la quita); al pasar el cursor se ve quién reaccionó. Migración `2026-11-11-reacciones-correo.sql`.

### Añadido
- **El panel de carpetas se puede ensanchar**: barra arrastrable en su borde derecho (doble clic vuelve al ancho normal); el ancho se recuerda.
- **Las preferencias de «Vista» se guardan en la cuenta** (densidad, líneas de vista previa, orden de la fila, conversaciones, anchos): ya no se pierden al cambiar de navegador, de equipo o tras reinstalar la aplicación. Migración `2026-11-11-preferencias-vista.sql`.
- Botón «Ir al inicio» cuando la lista está muy abajo.

### Corregido
- **El panel de lectura «Rellenar pantalla» y «Solo elementos emergentes» no se restauraba al entrar** (se guardaba, pero al cargar solo se aceptaban tres de los cinco modos).
- **Cambiar una preferencia borraba las demás**: `PUT /api/settings` con un solo campo dejaba el resto en su valor por defecto (nombre visible, correos por página, respuesta automática). Ahora solo cambia lo que se envía.
- **Shift + flecha** tras hacer clic en otro correo seguía usando el punto de partida anterior: saltaba el correo elegido y seleccionaba otros. La casilla y Ctrl/Shift + clic también mueven el resaltado.
- **En «Rellenar pantalla», al cerrar un correo la lista volvía al inicio**: ahora queda donde se dejó, con lo ya cargado.
- Dos búsquedas seguidas podían dar error 500 si la conexión IMAP del fondo se había cerrado: se reintenta con una nueva.

## [1.14.0] - 2026-11-11

Recuperar un correo enviado por error funciona también entre servidores distintos que usan esta suite. El actualizador
aplica solo el ajuste 80 (rspamd añade `Authentication-Results`) e instala la dependencia nueva (`dnspython`).

### Añadido
- **Recuperación entre servidores.** Si el destinatario está en otro servidor que usa esta misma suite, «Recuperar mensaje»
  le pide a ese servidor que retire el correo de su buzón (mismo plazo, auditoría en ambos lados). El otro servidor solo
  lo hace si él mismo recibió y autenticó ese correo (DKIM/DMARC) y si el servidor del dominio remitente confirma la
  solicitud; sin claves compartidas. Si no es compatible o no se puede, se envía el aviso de «enviado por error».
  `RECALL_ENTRE_SERVIDORES=false` lo apaga. Dependencia nueva: `dnspython`. Ver `docs/RECUPERACION-ENTRE-SERVIDORES.md`.
- En «Recuperar mensaje», un correo con solo destinatarios externos ya ofrece «Confirmar recuperación» (antes el aviso a
  externos solo salía si además había algún destinatario interno).

## [1.13.0] - 2026-11-11

Recuperar un correo enviado tiene plazo (1 hora) y a los destinatarios externos se les avisa en la misma conversación;
las reglas de correo se pueden aplicar a lo ya recibido y siguen a la carpeta cuando se renombra; «Mover a…» en árbol con
«Deshacer», y la lectura cabe en portátiles de 1366×768. Sin pasos manuales para instalaciones existentes.

### Añadido
- Reglas de correo: casilla «Aplicar también a los correos que ya están en la Bandeja de entrada» al crear o editar
  una regla, y botón «Aplicar ahora» en Ajustes › Reglas de correo. El servidor busca por IMAP los correos que cumplen
  la regla (misma semántica que Sieve) y los mueve, copia o marca; «eliminar» los manda a la Papelera y el reenvío
  no se aplica hacia atrás (`POST /api/sieve/filters/aplicar`).
- **Reglas de correo avanzadas y «Crear regla con este correo…».** Clic derecho en un correo (o Reglas → Crear
  regla en la barra) abre una ventana con el remitente y el asunto ya cargados. Una regla admite varias condiciones
  («todas» o «alguna»), negaciones, cuerpo del mensaje, tamaño, cualquier encabezado, expresiones regulares y «Para o
  Cc»; y varias acciones: mover, copiar, marcar, marcar como leído, eliminar, reenviar o reenviar una copia, con
  «no aplicar más reglas» y «regla activa». La misma ventana sirve en Ajustes → Reglas de correo. La API acepta
  `conditions`/`actions` (y sigue aceptando `condition`/`action`); el script Sieve se relee con un analizador propio
  (`backend/app/sieve/analizador.py`). Documentación: `docs/REGLAS-DE-CORREO.md`.
- **«Mover a…» en árbol con buscador.** En la barra superior, el clic derecho y el menú móvil, las carpetas se muestran
  como madre → hijas desplegables, con un cuadro «Buscar carpeta…» (Intro mueve si hay una sola coincidencia). Con 60
  o más carpetas la lista plana se salía de la pantalla (`components/mail/ArbolMoverCarpetas.tsx`, `lib/arbolCarpetas.ts`).
- **«Deshacer» al mover.** El aviso «Movido a X» (barra, clic derecho, icono de eliminar, arrastrar a una carpeta)
  lleva un botón «Deshacer» que devuelve los correos a su carpeta. El servidor responde a `/api/mail/bulk-action` y
  `/api/mail/move` con `movidos` = {uid origen: uid destino} (COPYUID) (`lib/deshacerMover.ts`).
- **Firmar un PDF: la persona dibuja dónde va la firma y puede «Firmar y responder».** El diálogo muestra la página
  del PDF (el servidor la dibuja con pypdfium2: `GET /api/mail/firma-pdf/pagina`, `services/pdf_paginas.py`), se pasa de
  hoja y se arrastra con el ratón o el dedo el rectángulo del sello, como en el Editor PDF de Raíces
  (`components/mail/firma/SelectorAreaFirma.tsx`; `posicion=manual` con `x, y, ancho, alto` en puntos PDF). Opción «sin
  sello visible». El botón principal «Firmar y responder» firma y abre enseguida la respuesta al mismo correo con
  `nombre_firmado.pdf` adjunto y el texto automático editable; «Solo firmar» muestra el resultado para descargar o
  reenviar. Además: aceptar los términos de la firma desde el correo y guardar el .p12 subido (con contraseña opcional).
- **Confirmaciones de lectura y de entrega, como Outlook.** Al abrir un correo que pide confirmación de lectura
  (`Disposition-Notification-To`) aparece el aviso «¿Desea enviarla?» con Enviar / No enviar y «no volver a preguntar»;
  el acuse estándar «Leído: asunto» sale por SMTP como la persona y el correo queda marcado `$MDNSent`
  (`services/acuse_lectura.py`, `routers/acuse_lectura.py`, `components/mail/AvisoAcuseLectura.tsx`). Preferencia
  en Configuración → General (preguntar / siempre / nunca; columna `user_preferences.acuse_lectura`). La «confirmación
  de entrega» de Opciones → Seguimiento ahora pide un DSN real al servidor (`NOTIFY=SUCCESS,FAILURE`).
- **Redactar: menú «Insertar» completo y «Correo como adjunto».** El botón «Adjuntar» de la cinta (pestañas Mensaje e
  Insertar) ahora despliega todas las formas de insertar algo: archivo del equipo, archivo de la Nube (Almacén),
  correo como adjunto, imagen en el texto y enlace (`compose/MenuInsertar.tsx`). «Correo como adjunto» abre un
  selector (`SelectorCorreoAdjunto.tsx`) que lista los correos recientes de la carpeta elegida, busca por asunto o
  remitente (parámetro `search` de `/api/mail/messages/{carpeta}`) y adjunta uno o varios como `.eml` por la misma vía
  que el arrastre y «Reenviar como adjunto». Funciona igual en un correo nuevo, una respuesta o un reenvío.
- **Redactar: los correos adjuntos se ven antes de enviar.** En la lista de adjuntos, un `.eml` sale con icono de sobre,
  asunto legible, remitente y fecha (`ChipCorreoAdjunto.tsx`); el botón «Ver» abre el correo original en su propia
  ventana si salió del buzón (el adjunto guarda su origen `correo: {folder, uid, subject, from, date}`,
  `lib/origenCorreoAdjunto.ts`) o, si el `.eml` vino del equipo, una vista previa que lee el archivo en el navegador
  (`lib/parseEml.ts`, `VistaPreviaCorreoAdjunto.tsx`; HTML saneado en un iframe aislado). Los botones grande y mediano
  de la cinta pasan a `compose/BotonesCinta.tsx`.
- **Recuperar correo: el enviado pasa a Borradores.** Cuando la recuperación sale bien para todos los destinatarios
  locales, el correo del remitente deja «Enviados» y pasa a «Borradores» (UID MOVE con `\Draft` y la palabra clave
  IMAP `$Recuperado`) para corregirlo y volverlo a enviar; la respuesta trae `movido_a_borradores` y la interfaz
  avisa «Mensaje recuperado. Lo encontrará en Borradores…», cierra el correo y refresca la lista. Con destinatarios
  externos (solo solicitud) o fallos no se mueve y se informa por destinatario. Al abrir ese borrador se señala
  «Mensaje recuperado: corríjalo y vuelva a enviarlo». Lógica en `app/mail/services/recuperar_correo.py`; panel
  propio `PanelRecuperarCorreo.tsx`.

- **Etiquetas: las etiquetas siguen al correo.** Al mover o archivar (acción individual o en lote) las asignaciones
  pasan a la carpeta destino con el uid nuevo que informa el servidor (`COPYUID`, RFC 4315; si no viene, se
  resuelve por Message-ID en el destino); al eliminar definitivamente se borran. Nunca se borra una asignación
  por un fallo de IMAP (`services/etiquetas_reubicar.py`, `clients/imap_copyuid.py`).
- **Etiquetas: contador y listado coherentes.** Nueva columna `message_labels.faltante_desde`
  (`migrations/2026-11-09-etiquetas-faltantes.sql`): al listar una etiqueta, el correo que IMAP ya no devuelve se
  marca faltante y deja de contar en la barra lateral y en el `total` de `/labels/{id}/mensajes`; la página se
  rellena con las siguientes asignaciones. Si el correo reaparece en su carpeta, la marca se quita. Tarea diaria
  que borra las que llevan más de 7 días faltantes, con registro (`services/etiquetas_huerfanas.py`; también
  `python -m app.mail.services.etiquetas_huerfanas --simular`).
- **`POST /api/mail/labels/predeterminadas`**: crea las cinco etiquetas iniciales solo si la cuenta no tiene ninguna.
  El navegador lo pide una vez cuando la lista llega vacía.
- **Script `scripts/unificar_etiquetas_dominio_doble.py`**: pasa las etiquetas y asignaciones de `usuario@dominioA`
  a `usuario@dominioB` (fusión por nombre, sin duplicar carpeta+uid+etiqueta; uids resueltos por Message-ID con
  `doveadm` cuando los buzones son distintos). Simula por defecto, `--aplicar` escribe con respaldo JSON en
  `/var/lib/maquita-webmail/`. Para las 4 cuentas con etiquetas repartidas entre `.org` y `.com.ec`.

### Corregido
- **Recuperar un correo enviado a un externo deja constancia.** En vez de una «solicitud de recuperación» suelta con el identificador del mensaje, se responde en la misma conversación avisando de que el correo se envió por error y que no se tenga en cuenta su contenido; quien lo envió recibe copia (`app/mail/services/aviso_envio_por_error.py`). Vale el mismo plazo de 1 hora.
- **Recuperar un correo tiene plazo.** Solo se puede recuperar durante 1 hora desde la entrega (`RECALL_MAX_MINUTOS`); antes no había límite y se podían retirar correos de hace semanas. Pasado el plazo el servidor no toca el buzón del destinatario, la pantalla avisa con la fecha de entrega y el intento queda en la auditoría (`app/mail/services/plazo_recuperacion.py`).
- En móvil, «Más acciones → Mover a…» carga las carpetas aunque el cajón lateral nunca se haya abierto; muestra un aviso y permite reintentar si la carga falla.
- El atajo E archiva también los correos seleccionados mediante la casilla de la lista y permite deshacer el archivo.
- Ajustes muestra los avisos de las reglas, incluido el fallo al aplicar una regla a correos anteriores y el resultado de «Aplicar ahora».
- **El punto en el nombre de una carpeta ya no la parte en dos.** El servidor usa el punto como separador de
  jerarquía: «7. Servicios Generales» quedaba como carpeta «7» con una subcarpeta « Servicios Generales». Al crear o
  renombrar, el punto del nombre se cambia por un carácter de aspecto idéntico (`lib/nombreCarpeta.ts`).
- **Los correos que una regla archiva en una subcarpeta avisan también a la app de escritorio y por push.** Antes
  solo avisaban al navegador abierto; la app y el push se mandaban únicamente desde la Bandeja de entrada
  (`backend/app/websocket/avisos_subcarpeta.py`). El aviso dice la carpeta con su nombre visible («001 Maria Jesus»,
  «2_ Financiero / Contabilidad»), no el interno «INBOX.…».
- **El correo no cabía en pantallas de 1366×768.** Más de quince personas reclamaron que, a diferencia de Zimbra, el
  correo con su firma no se veía entero sin desplazarse: la cinta, la cabecera, los adjuntos y el pie se llevaban más de
  la mitad de la ventana. Con poca altura de ventana (hasta 819 px) la cinta usa iconos más pequeños sin nombre de
  grupo, el asunto es más pequeño, la fecha va junto a las acciones, «Para» y «Más detalles» comparten línea, los
  adjuntos y el cuerpo tienen menos margen y el pie de acciones es una fila baja (`estilos/lectura-compacta.css`).
  La cinta recuerda si la persona la contrajo (`lib/cintaContraida.ts`). En pantallas altas nada cambia.
- **«Conversaciones agrupadas» parecía no hacer nada.** Al cambiar la vista con un correo ya abierto no se cargaba su
  hilo (solo al hacer clic en otro correo después), y al recargar volvía a «Mensajes individuales». Ahora el hilo se
  carga al cambiar la vista (`hooks/useHiloAlCambiarVista.ts`) y la vista elegida se recuerda.
- **Pestaña «Otros» escondía correos importantes.** Un correo externo dirigido directamente a la persona (su
  dirección en Para) y con adjuntos va siempre a Prioritarios aunque la clasificación automática lo marque bajo
  (`lib/pestanaPrioritarios.ts`). Caso: un acta de finiquito de una contraparte quedó en «Otros» y no aparecía ni
  buscándola.
- **El refresco automático repetía la búsqueda activa.** La lista se vuelve a pedir cada 45 s; con una búsqueda en
  curso volvía a lanzar la misma búsqueda una y otra vez (23 111 resultados cada 45 s durante 10 minutos). Mientras
  hay búsqueda no se sondea (`lib/sondeoLista.ts`).
- Notificaciones del navegador: el permiso se pedía al cargar la página y al llegar correo, fuera de un gesto de la
  persona; Firefox lo rechazaba con un error en consola y Safari lo ignoraba. Ahora se pide en el primer clic o tecla
  (`lib/notificacionSegura.ts`).
- Reglas de correo: las sesiones abiertas con el usuario maestro (panel de administración, SSO) no podían leer ni
  guardar reglas (ManageSieve rechazaba la autenticación, error 424). Ahora se autentica con el mismo nombre que IMAP.
- Los desplegables de la barra superior se limitan al alto de la pantalla y se desplazan (antes el de «Mover» se
  cortaba con muchas carpetas). El menú contextual ya no se recorta a sí mismo cuando un submenú es más alto que él.
- **Recuperar correo: el destinatario lo seguía viendo hasta 5 minutos** (incidente 09/11/2026). Tras cada
  `doveadm expunge` se invalida la caché Redis del destinatario (INBOX y la carpeta real donde estaba, que ahora se
  lee de `doveadm fetch mailbox`) y se le publica `correo_recuperado` por el canal WebSocket de correo nuevo: su
  lista se refresca al instante, sin aviso ni sonido. El expurgo se hace en la carpeta real en vez de dar por
  bueno el primer OK de INBOX.
- **Recuperar correo: no quedaba rastro en `audit_log`.** El INSERT usaba una columna inexistente (`username`) y
  el error se silenciaba. Ahora se registra con las columnas reales (`admin_user, action, target, details,
  ip_address`): remitente, destinatarios, Message-ID, resultado por destinatario, si ya lo había leído y si pasó a
  Borradores; un fallo de auditoría queda en el registro del servidor.
- **Recuperar correo: textos.** La comprobación previa dice «Recuperable» o «Recuperable (ya lo leyó)» (antes «Ya
  leído», que parecía impedimento: por decisión de la dirección el correo se quita aunque ya se haya leído); tras
  recuperar: «Recuperado» / «Recuperado (ya lo había leído)» / «Externo: solicitud enviada» / «No encontrado».
  Tildes corregidas en los literales del servidor («recuperación», «buzón», «eliminación»).
- **`GET /api/mail/labels` ya no escribe**: antes insertaba las etiquetas predeterminadas al consultar.
- **Vista por etiqueta**: «No leídos» y «Marcados» ahora filtran también ahí; las pestañas Prioritarios/Otros no se
  muestran (mezclan carpetas); «Eliminar» de la barra de selección manda cada correo a la papelera desde su carpeta
  real (antes usaba la carpeta actual y podía señalar a otro correo con el mismo uid); la franja «Etiqueta: X» ya
  no muestra un instante el total de la carpeta anterior.
- **Firmar un PDF adjunto desde el correo.** En la vista previa de un PDF hay un botón «Firmar» que abre un diálogo
  sencillo (apto para el celular): certificado guardado en Raíces o un .p12 del dispositivo, contraseña, página y
  posición del sello. La firma la hace Raíces con el mismo motor del Editor PDF (`/api/pdf/firma-servicio/*`, token
  de servicio `RAICES_FIRMA_TOKEN`); el correo solo lee el adjunto del IMAP y lo manda (`mail/routers/firma_pdf.py`,
  `mail/services/firma_raices.py`). El PDF firmado se descarga o se adjunta a una respuesta o reenvío
  («Responder con el PDF firmado»); el adjunto original no cambia (`components/mail/firma/*`, `lib/firmaPdf.ts`,
  `lib/archivosParaRedaccion.ts`).
- **Ventana emergente: «Cancelar y volver al correo».** Al responder o reenviar desde `/mensaje`, una barra con ese
  botón permite abandonar la redacción y volver a leer el correo (guarda en Borradores si ya había algo escrito;
  `components/mail/BarraVolverAlCorreo.tsx`, evento `compose-cerrar`).
- **Tareas: vista «Tablero»** junto a «Cuadrícula» y «Lista», en cualquier lista (Mi día, Importante, Tareas, listas
  propias). Columnas Vencidas / Pendiente / En curso / Completada como en Seguimiento; arrastrar una tarea cambia su
  estado (`PATCH /api/tasks/tasks/{id}/estado`). Completar o reabrir pasa por el mismo camino que el círculo
  (repetición, bandera del correo marcado, calendario); una tarea con seguimiento cambia por Seguimiento. En
  «Completada», las de los últimos 30 días. La vista Lista muestra la etiqueta «En curso».

- **Reglas de correo: «De/Para es exactamente» y «coincide con patrón» ahora funcionan.** Para De y Para se genera
  `address :is` / `address :matches` (compara solo la dirección, sin el nombre visible); antes `header :is "From"`
  no coincidía nunca porque el encabezado es «Nombre <dirección>». «Contiene» sigue con `header :contains`, así
  «contiene example.org» vale como filtro por dominio. Los scripts antiguos se leen igual y, al volver a guardarse,
  se regeneran con `address`.
- **Reglas de correo: comillas y barras invertidas.** Toda cadena del script escapa `\` y `"`; el analizador las
  entiende al releer. Una regla con comillas ya no desaparece al releer ni se borra en el siguiente guardado, un
  valor terminado en `\` ya no produce un 500, y editar reglas ya no apaga «Fuera de la oficina» si su texto lleva
  comillas. Antes de subir el script se comprueba que se relee igual; si no, se niega a guardar y lo dice.
- **Reglas de correo: una regla que mueve, elimina o reenvía detiene las siguientes** (`stop;`): el mismo correo ya
  no acaba copiado en dos carpetas ni en la carpeta y en No deseado. «Marcar con bandera» no detiene nada y usa
  `addflag` (añade la bandera en lugar de borrar las demás). «Mover a carpeta» usa `fileinto :create`: si la
  carpeta se borró o renombró, se crea en lugar de dejar el correo en la bandeja con error.
- **Reenvío a dominios propios.** La política de reenvío y el detector de fraude traían una lista de dominios de
  ejemplo, así que todo reenvío (incluso a un dominio de la casa) recibía 403 y generaba alerta de «reenvío
  externo». Ahora ambos usan `app/sieve/dominios.py`: dominios de la organización más los activos de la tabla
  `domain`, con caché de 10 minutos. El reenvío externo sigue requiriendo aprobación.
- **Reglas de correo: ya no expulsa de la sesión.** Si ManageSieve rechaza las credenciales de la sesión
  (impersonación, SSO), el servidor devuelve 424 con el aviso «No se pudo conectar con el servicio de reglas de
  correo…» y registra el motivo; antes devolvía 401 y el cliente cerraba la sesión. La pestaña muestra el aviso
  con «Reintentar» y los errores de crear/guardar/eliminar enseñan el motivo que manda el servidor.
- Código de reglas repartido en módulos: `sieve/modelos.py`, `escapado.py`, `generador.py`, `analizador.py`,
  `dominios.py`; `router.py` queda con el protocolo ManageSieve y los endpoints.

## [1.12.0] - 2026-11-08

El correo se ve y se maneja como Outlook, el asistente de IA responde en segundos sobre el correo del día, y
Tareas queda unificado con Seguimiento. Para instalaciones existentes, el actualizador aplica solo el ajuste 56
(temporizadores del asistente).

### Añadido
- **Asistente de IA en todo el correo**: panel lateral «Asistente» con acciones sobre el correo abierto (resumir,
  ideas para responder) y «Pregúntale a tu correo»; cada respuesta muestra en qué correos se basó y abre el correo
  con un clic. Espera visible con segundos y botón «Cancelar».
- **Lo recibido en el día se puede preguntar enseguida**: pasada `rag-recientes` cada 15 min (06:45–20:45) sobre
  Bandeja de entrada y Enviados; la pasada nocturna sigue haciendo el resto. `deploy/ajustes/56-asistente-rag-temporizadores.sh`
  instala ambas en cualquier servidor; documentado en `docs/AI.md`.
- **Correo al estilo Outlook**: tarjetas con avatar, adjuntos visibles en la lista (nombres con tipo), barra inferior
  con Responder/Responder a todos/Reenviar, menú «⋯» completo (eliminar, leído, bandera, reenviar como adjunto,
  no deseado, phishing, bloquear, imprimir, traducir, ver origen, abrir en otra ventana, guardar .eml), menú «▾» en
  cada adjunto, Favoritos elegibles (clic derecho y ⭐, por cuenta), orden recordado por carpeta («Por fecha ▾»),
  chincheta visible, «3 de 48» en las flechas, filas compactas, puntito de no leído clicable y papelera «Descartar» al
  redactar con «Deshacer» de 5 s.
- **Redactar**: al arrastrar imágenes, dos zonas claras («Adjuntar» arriba, «Insertar en el texto» abajo) separadas
  por el borde del editor; firma visible también en modo oscuro.
- **Impresión completa en A4** del correo con cabecera, adjuntos e imágenes.
- **Menús manejables con teclado** (↑/↓, Inicio/Fin, Escape devuelve el foco) en «⋯», «▾» y «Ordenar».
- **Tareas**: «Asignado a mí» reúne todo lo asignado; un solo cuadro y un solo modelo de asignación; las completadas se
  archivan sin borrarse; soltar varios correos crea una tarea por correo; recordatorios como Outlook; Seguimiento con
  tablero por defecto, columna «Vencidas» y arrastre entre estados.
- **Menú del perfil**: descarga directa de la app de Windows; «Configurar mi correo» con Teams y acceso directo web.
- **Almacén y panel**: compartir, desbloqueo de buzones y dominios del grupo.

### Cambiado
- **Las versiones ya no se instalan solas**: la pasada nocturna solo busca y anuncia la versión disponible en el
  panel (Protección → Actualizaciones); instalarla es decisión de cada organización con «Instalar ahora», porque
  puede tener sus propios ajustes. Quien quiera la instalación automática la activa en el panel. El ajuste 79 pasa a
  manual, una sola vez, los servidores ya instalados.
- **«Pregúntale a tu correo» responde con el modelo normal** (4–8 s). El de calidad tardaba 20–35 s y el navegador
  cerraba antes de ver la respuesta. `RAG_CALIDAD=1` vuelve al modelo grande.
- **Qué no se indexa para el asistente**: además de Papelera, No deseado y Borradores, se omiten el spam marcado por
  el servidor, los rebotes y avisos automáticos y la publicidad masiva (`List-Unsubscribe` + `Precedence: bulk`); los
  remitentes de los dominios habilitados nunca se omiten. Eliminar, mover, archivar o informar como no deseado desde
  el webmail quita el correo del índice al instante.
- **Milter con varios procesos** (`MILTER_PROCESOS`, 6 por defecto), caché de adjuntos limpios y análisis por trozos:
  con adjuntos pasa de 3,3 a 6,7–10 correos/s; en texto, ≈48 correos/s.
- Nombres de adjuntos del listado en caché Redis (2 días); «Traducir» avisa de que el texto sale a un servicio externo.

### Corregido
- Nombres de adjuntos con paréntesis, ñ o tildes (RFC 2231) y literales IMAP; una conexión IMAP con tiempo agotado ya
  no vuelve al grupo de conexiones; imágenes incrustadas enviadas como adjunto con `Content-ID` se muestran.
- Ventana propia del correo a todo el ancho y adaptable; Favoritos ya no se vacía al plegarse.
- Un correo nuevo da un solo aviso del navegador, en cualquier orden de llegada.
- Tareas: la configuración guarda solo lo que cambia; el detalle de Seguimiento reconoce a la persona de la sesión;
  «Abrir la tarea» en la misma pestaña; sin emojis en la interfaz.
- CI: candado de textos de marca y prueba del correo marcado.
- Un correo que llega como una sola parte no textual (los informes DMARC de Google en `application/zip`) se
  muestra como adjunto descargable; antes se volcaba el binario como cuerpo y se veía ilegible.

## [1.11.8] - 2026-10-30

Tareas al estilo Microsoft To Do: listas propias y compartidas, grupos, detalle con pasos, repetición y archivos, asignar tareas con plazo e indicaciones, recordatorios, Sugerencias y configuración.

### Añadido
- **Listas inteligentes** como To Do: Mi día (por persona y día, hora de Guayaquil), Importante, Planeado, Asignado a mí, Correo electrónico marcado y Tareas, con su contador.
- **Listas propias y grupos**: crear, renombrar, colorear, duplicar, imprimir y eliminar listas; un emoji al inicio del nombre hace de ícono. Grupos de listas que se pliegan, y arrastrar para ordenar. Cinco órdenes (personalizado, vencimiento, importancia, alfabético y creación); en una lista el orden se guarda para todas sus personas.
- **Panel de detalle**: completar, título editable, importancia, pasos («n de m» en la fila), Mi día, recordatorio, fecha de vencimiento, repetición (diaria, laborables, semanal, mensual, anual o personalizada), categoría, archivos adjuntos y nota, con la actividad de la tarea. Mover entre listas y búsqueda en título, nota y pasos.
- **Compartir listas** con personas de la organización (propietaria y miembros), con actividad y cambios en tiempo real.
- **«Asignar tarea a:»** desde el panel o el clic derecho, en cualquier vista: personas del directorio o cuentas de área escritas completas. Con plazo («Hoy», «Mañana», «En 3 días», «La próxima semana» o una fecha) e indicaciones de hasta 2.000 caracteres. Quien la recibe la ve en «Asignado a mí» con «Asignada por …», recibe un correo con el plazo y las indicaciones, y al marcarla como realizada avisa a quien la asignó.
- **Recordatorios y «Vence hoy»** (desde las 08:00) en pantalla y como notificación del navegador. El recordatorio abre Tareas.
- **Barra para agregar** como Outlook (fecha, recordatorio y repetición antes de crear), **Sugerencias** en Mi día (vencidas, para hoy, próximas y recientes), **Grupo** (por lista, vencimiento o categoría) y **⚙ Configuración** guardada en el servidor: confirmar antes de eliminar, importantes arriba, sonido al completar, listas inteligentes visibles y avisos por correo.

### Corregido
- **Tareas: tableros y listas «Tareas» duplicados.** Al abrir Tareas por primera vez, las peticiones simultáneas creaban cada una su tablero: 13 personas tenían dos listas «Tareas». «Mover a…» la repetía y, con la misma hora de creación, una tarea nueva podía ir a la lista que no se ve. Ahora se crea con un candado por persona, y una migración une los repetidos sin perder nada.
- **Tareas en el teléfono**: la cuadrícula medía 540 px y la estrella y la fecha quedaban fuera de la pantalla. Ahora cabe en 390 px, y los botones de la cabecera bajan de línea.
- **Tareas: la búsqueda no encontraba si faltaba una tilde.** Ahora «accion» encuentra «Acción»; la ñ se respeta.
- **Tareas: la fecha se ve igual en Cuadrícula y Lista**: «Hoy», «Mañana» o «Ayer»; en rojo si venció, en azul si vence hoy y en gris si está completada.
- **La burbuja del chat tapaba** la papelera del panel de detalle de Tareas y las tarjetas de recordatorio, que ahora se apilan encima de ella. La ⚙ junto al buscador de Tareas ya no queda cortada.
- **Tildes y eñes en textos visibles**: «Confirmar recuperación», «Cada día», «Cada año» y «reenvíos». «Descubrir grupos» ya no cita una dirección de ejemplo: ahora remite al Departamento de Tecnología.
- **Candado (pruebas de humo), prueba T-40**: salía en rojo en falso cuando caducaba la sesión de pruebas guardada.

### Al actualizar
- El actualizador aplica siete migraciones de Tareas, todas idempotentes:
  - `2026-10-29-tareas-to-do-f0.sql`, `2026-10-30-…-f3`, `2026-10-31-…-f4`, `2026-11-01-…-f5` y `2026-11-02-…-f6`;
  - `2026-11-03-tareas-tablero-unico.sql`, que une los tableros repetidos y crea índices únicos;
  - `2026-11-04-tareas-asignacion-plazo.sql`.
- Las tareas y listas existentes se conservan. Cada lista recibe a su propietaria como miembro, y lo que estaba en «Mi día» sigue ahí.
- No hay servicios, temporizadores ni variables de entorno nuevos.

## [1.11.7] - 2026-10-29

Redactor con grupo «Párrafo» como Outlook e importancia que por fin viaja en el correo; el Calendario avisa si una invitación no llega; Tareas con contadores y vista Cuadrícula; sitios en .rar y .7z (entrega de Andes).

### Añadido
- **Grupo «Párrafo» completo en la pestaña Mensaje del redactor**, como en Outlook: viñetas, numeración, aumentar y disminuir sangría (también en párrafos normales; en listas la sangría acompaña a la viñeta), Estilos (Normal, Título 1–3, Cita, Código), cita, alinear, espaciado (interlineado 1,0 a 3,0 y espacio antes y después del párrafo) y dirección de izquierda a derecha o de derecha a izquierda. Todo se guarda como estilos en línea y atributo `dir`: el correo se ve igual en Outlook, Gmail y móviles. Nuevos `compose/formatoParrafo.ts` y `compose/GrupoParrafo.tsx`; prueba de navegador `pruebas-navegador/pruebas/21-cinta-parrafo.spec.js` (envía y compara el HTML recibido).
- **Sitios: .rar y .7z en «Subir y migrar» y en el administrador de archivos** (entrega 1 de Andes). Módulo `deploy/sitios/lib/archivos_7z.py` con 7-Zip, sin shell: lista antes de extraer y rechaza enlaces, archivos especiales, contraseña y rutas peligrosas; topes de elementos y bytes, y `RLIMIT_FSIZE` sobre 7z contra bombas de descompresión. Toda la cadena los acepta: portal (`subidas.py`, por los primeros bytes), orden `paquete` de `maquita-sudo`, administrador de archivos del portal y del panel general, y formularios del panel. Los .rar necesitan el códec propietario `7zip-rar` (sección non-free); sin él, el panel dice claramente que no hay soporte para .rar.
- **El Calendario avisa cuando una invitación no llega al destinatario** (dirección mal escrita, IP bloqueada, error de autenticación): cada invitación lleva su propio Message-ID y la pantalla muestra si quedó entregada, rechazada o en espera, con el motivo explicado. Nuevo `backend/app/calendar/estado_invitaciones.py`.
- **Tareas: número de pendientes en cada vista de la barra lateral** (Mi día, Importante, Planeado, Asignado a mí, Correo marcado, Tareas), con `GET /api/tasks/views/counts`, y **vista Cuadrícula** como Outlook To Do (columnas Título y Fecha de vencimiento).
- **Arrastrar un correo al Calendario abre el evento encima del correo**, como Outlook: título «RE: asunto», el remitente como asistente, la próxima media hora, videollamada activada y el correo citado en la descripción.
- **Teams Maquita (app de escritorio): la sesión queda abierta hasta cerrar sesión desde la app.** En el navegador no cambia nada; cerrar sesión, cambiar la contraseña o revocar la sesión la cierran al instante, como siempre.

### Cambiado
- **El aviso de recordatorio en pantalla tiene un botón «Entrar a la reunión»**, que abre el enlace en otra pestaña. Al pulsar la notificación del navegador también se abre la reunión directamente, en lugar del Calendario. El servidor envía el enlace aparte en el aviso (`link`) y la interfaz solo acepta enlaces http(s).

### Corregido
- **Los botones «Importancia alta» e «Importancia baja» no hacían nada**: el correo salía siempre sin importancia. Ahora la importancia viaja en el envío inmediato, en la cola sin conexión y en el envío programado, y las cabeceras (`Importance`, `X-Priority`, `Priority`) se agregan solo si se elige Alta o Baja.
- **Soltar un correo en los íconos Calendario y Tareas no hacía nada**: la lista declaraba el arrastre solo como «mover» y el navegador rechazaba el soltado.
- **Segundo paso del 2FA: mensaje único** «Código o contraseña incorrectos…». Antes, con la contraseña errónea, la pantalla decía «Credenciales incorrectas» y la persona insistía con el código. No revela cuál de los dos falló.
- **Enviar con etiqueta de sensibilidad fallaba siempre con «Solicitud inválida»** (400), con cualquier etiqueta (Pública, Interna, Confidencial o Restringida) y cualquier destinatario. El modelo del envío rechaza campos desconocidos y no declaraba `sensitivity`. Ahora la acepta. Si un correo «Confidencial» o «Restringida» va a destinatarios externos, la pantalla lo explica con la lista de externos (antes mostraba el JSON crudo), y un administrador puede enviarlo igual dejando el motivo registrado. Reportado en Fundación Maquita.
- **Los recordatorios de eventos no traían el enlace de la reunión.** El correo de recordatorio decía solo «📅 <título> empieza a las HH:MM». Ahora incluye el horario, un botón «Entrar a la reunión» con el enlace (Meet, Zoom, Teams, Jitsi… tomado del lugar o de la descripción del evento) y el lugar físico si lo hay. Vale también para los eventos recurrentes. Reportado en Maquita Turismo.

### Seguridad
- **Pillow 12.3.0 → 13.0.0** en el backend, el Almacén y el editor de PDF: corrige varias denegaciones de servicio con imágenes manipuladas (bucles infinitos, imágenes de tamaño cero, lectura fuera de memoria, APNG). El webmail procesa imágenes de adjuntos y del Almacén, así que el riesgo era real.
- **certifi 2026.2.25 → 2026.10.19** en el backend (PYSEC-2026-4320).
- **vite 8.3.5** en el panel de administración (avisos altos de vite y launch-editor; solo afectan al servidor de desarrollo).
- Con esto vuelven a verde las auditorías pip-audit, npm audit y Trivy del «Security Scan», que fallaban también en main.

### Al actualizar
- La migración `migrations/2026-10-28-importancia-programados.sql` (columna `importance` en `scheduled_emails`) la aplica el actualizador.
- En servidores con sitios, la sección «sitios» instala `7zip`, y también `7zip-rar` si el servidor tiene habilitada la sección non-free de APT; si no, .zip, .tar.gz y .7z funcionan y un .rar recibe un aviso claro. El ajuste 78 instala el validador nuevo de `maquita-sudo`.
- El grupo «Párrafo» es solo del frontend: no cambia la base de datos.

## [1.11.6] - 2026-10-26

La pestaña del navegador muestra el logo de cada organización en el panel, el webmail y el Drive, también en la pantalla de entrada.

### Corregido
- **Panel de administración (`:8443`): la pestaña mostraba el ícono genérico de Vite (un rayo morado)** en la pantalla de entrada. El panel solo aplicaba el favicon de la marca después de iniciar sesión (exigía el token, aunque `/api/branding` es público). Ahora lo aplica al cargar cualquier página, con `admin-panel/frontend/src/lib/marca.ts`. Reportado en Fundación Maquita.
- **Sin favicon propio se usa el logo de la organización**, en el panel, el webmail y el Drive. Antes, una organización que solo había subido su logo veía el rayo morado en todas partes. El favicon subido en Personalización sigue teniendo prioridad.

### Cambiado
- El ícono de reserva (`favicon.svg` del webmail y del panel), que se ve solo si no hay ni favicon ni logo, deja de ser el ícono de ejemplo de Vite: ahora es un sobre neutro en gris.

## [1.11.5] - 2026-10-23

Drive: «Eliminar definitivamente» un elemento de la papelera vuelve a funcionar.

### Corregido
- **Drive: «Eliminar definitivamente» respondía «Función no disponible: /papelera/eliminar».** El explorador llamaba a `POST /papelera/eliminar`, documentada en el contrato de la API (n.º 38), pero el servicio del Almacén no la implementaba: solo existía en `drive-maquita` y nunca se portó. «Vaciar papelera» sí funcionaba. Ahora el Almacén tiene la ruta (`{ruta}`; 400 sin ruta, 404 si no está en la papelera) y `eliminar_de_papelera`, que igual que vaciar **no destruye**: pasa el elemento a la retención, recuperable por un master. Si en la retención ya hay un elemento con el mismo nombre interno, se guarda con un nombre único en vez de pisarlo. Reportado por Andes con diagnóstico y parche. Pruebas: `almacen/tests/test_papelera_eliminar.py`.

## [1.11.4] - 2026-10-22

Drive: «Mover a…» ya no saca los archivos de una unidad de equipo, aviso al trabajar dentro de una unidad y vista dividida opcional para mover arrastrando entre dos carpetas.

### Añadido
- **Drive: vista dividida (dos paneles)**, apagada por defecto. El botón ◫ de la barra (junto a cuadrícula y lista) abre a la derecha una segunda carpeta con su propio listado: espacio (Mis archivos o una unidad), migas, subir (sin pasar de la raíz del espacio), «ir a la carpeta de la izquierda» y cerrar. Arrastrar filas de un panel al otro, a una carpeta o a una miga mueve con la misma función que «Mover a…» (mismos avisos) y refresca los dos paneles. En pantallas de menos de 1024 px no se ofrece; la preferencia se recuerda en el navegador.
- **Drive: aviso de carpeta compartida.** Dentro de una unidad de equipo, un aviso ámbar recuerda que es una sola carpeta real: lo que se mueve, renombra o borra lo ven los demás miembros, y para llevarse algo a los archivos propios hay que copiarlo. Usa el nombre del Drive de la marca (`drive_name`) y se puede ocultar durante la sesión.

### Corregido
- **Drive: «Mover a…» dentro de una unidad sacaba el archivo de la unidad.** El diálogo arrancaba siempre en «Mis archivos» y el destino perdía el prefijo `/unidades/<id>`: el servidor lo tomaba como un movimiento al espacio personal y el archivo desaparecía de la unidad para todo el equipo, sin error. Ahora arranca en la carpeta actual, sus migas van desde la raíz de la unidad y el destino conserva el prefijo. Pruebas: `almacen/tests/test_mover_dentro_unidad.py` y `frontend/tests/rutasEspacio.test.ts` (`node --test`, Node 22.18 o posterior).

### Cambiado
- `FilesView.tsx` baja de 1001 a 783 líneas: los tipos, los iconos, la miniatura y los diálogos de destino, versiones y miembros pasan a sus propios archivos, sin cambios de comportamiento.

## [1.11.3] - 2026-10-22

`maquita-sudo` en módulos: ya pasaba de 800 líneas. Mismas reglas, sin cambios de comportamiento.

### Cambiado
- **`maquita-sudo` partido en módulos** (de 809 a 269 líneas): los validadores van en `deploy/sudoers/lib/` (`sudo_base.py`, `sudo_correo.py`, `sudo_sitios.py`, `sudo_servidor.py`), instalados en `/usr/local/lib/maquita-sudo/`. Instalado, solo los carga de esa carpeta y si ni ella ni sus archivos los puede escribir otro usuario que root; si no, no pasa ninguna orden. Corre con `python3 -I` (sin PYTHONPATH ni la carpeta actual). Las reglas se movieron tal cual: la comparación línea a línea solo cambia la ruta del validador de git y la de doveadm.
- Un solo instalador, `deploy/sudoers/instalar.sh` (primero los módulos, después el programa), en lugar de copiar el archivo desde trece guiones.

### Al actualizar
- El ajuste `78-maquita-sudo-modular.sh` instala el programa y sus módulos, comprueba que valida y, si no, vuelve al anterior.

## [1.11.2] - 2026-10-22

Lo que pidió Andes al poner el producto delante de un proxy y para muchas organizaciones: fail2ban ya no bloquea al proxy y ve la IP real del visitante, cada cliente puede tener su propio certificado del correo, el actualizador dice qué archivos del sistema cambió y si pisó un parche local, los sitios y aplicaciones se despliegan también desde repositorios privados, y la pantalla de entrada sale con el dominio y la marca de cada organización sin configurar nada.

### Añadido
- **El actualizador informa de los archivos del sistema que cambia** (pedido de Andes, que tenía la actualización automática apagada porque «pisa parches locales y no avisa»): antes de aplicar, `maquita-actualizar` toma las sumas sha256 de las rutas de `deploy/actualizar/vigilados.txt` (bind, nginx, fail2ban, postfix, dovecot, rspamd, systemd, sudoers, cron, `/usr/local/{bin,sbin,lib}`, `/etc/maquita*` y los `.env` de las aplicaciones) y al terminar, también tras volver atrás, lista lo creado, modificado y borrado por grupo en el registro, en `progreso.json` («archivos_sistema») y en el panel (Actualizaciones → «Archivos del sistema cambiados»). Nuevo módulo `deploy/actualizar/lib/vigilados.py`.
- Copia del contenido anterior de cada archivo modificado o borrado en `/var/backups/maquita-actualizar/<fecha>-<versión>/archivos-sistema/` (carpetas 0700, archivos 0600 incluidos los `.env`, sin seguir enlaces, hasta 4 MB por archivo y 256 MB en total), con el informe completo en `archivos-sistema.json`.
- **Detección de parches locales**: lo que el producto instala tal cual (`/usr/local/lib/maquita-dns/*.py`, `/usr/local/sbin/maquita-*`, filtros de fail2ban y perfiles del WAF de sitios…) se compara con el archivo del repositorio en la versión instalada antes de actualizar; si no coincide y la versión lo reemplaza, se marca «tenía cambios locales» y se avisa en el registro y en el panel, sin detener la actualización.
- `docs/ACTUALIZACIONES.md`: «Archivos del sistema cambiados» y «Si tiene parches locales» (qué se regenera, transferencias DNS con `maquita-dns servidor --transferir-a … --notificar-a …` o DNS → Secundarios, y `FAIL2BAN_IGNORAR` y `PROXY_CONFIABLE` de `organizacion.env`).
- **Certificado del correo por dominio de cliente** (pedido de Andes): con `CERTIFICADO_MODO=por-dominio` en `/etc/maquita-mail/organizacion.env`, cada dominio con zona en el servidor, salvo el principal, tiene su linaje `mail.<dominio>` (mail., webmail., autoconfig., autodiscover. y mta-sts. si se publica; solo los nombres que ya resuelven aquí, validación webroot) y deja de compartir el certificado del servidor, que es público en Certificate Transparency. Se instala por SNI en nginx (webmail, portal de dominio 8444 y autoconfiguración, en `sites-available/correo-dominio-<dominio>`), Postfix (`tls_server_sni_maps`, `postmap -F`) y Dovecot (`local_name`, sintaxis de 2.4 o 2.3 según `dovecot --version`), cada uno con copia previa, comprobación (`nginx -t`, `postfix check`, `doveconf -n`) y vuelta atrás; un gancho de renovación recompila el mapa de Postfix. Mientras el dominio no resuelve se sirve con el certificado del servidor y se reintenta en cada pasada; cuando resuelve, se emite y activa solo. Sin la variable no cambia nada (modo «compartido»). El panel muestra el modo y el estado de cada dominio.
- Los linajes que fallan en Let's Encrypt esperan 1 h, 2 h, 4 h… hasta 7 días antes de reintentarse (`/var/lib/maquita-dns/certificados.json`), en vez de pedirse cada media hora.
- **Repositorios privados en el despliegue desde git y en las aplicaciones propias** (Node.js, Python y estáticas): cada sitio elige en «Autenticación» (panel general y portal) cómo entra en su repositorio: **clave de despliegue** ed25519 generada en el servidor (recomendada: de solo lectura, una por sitio, la privada nunca sale ni se muestra), clave SSH propia (ed25519, ECDSA o RSA ≥ 3072, sin frase de paso), token de acceso por HTTPS (GitHub *fine-grained*, GitLab, Gitea, Forgejo, Bitbucket), usuario y contraseña por HTTPS, o ninguna (repositorio público). Las aplicaciones propias aceptan ahora direcciones `ssh://` y `usuario@servidor:ruta`; una dirección con usuario, contraseña o token dentro se rechaza explicando que se use la autenticación. La credencial se prueba con `git ls-remote` antes de guardarla (error claro: credencial rechazada, repositorio no encontrado, servidor desconocido, huella cambiada, rama inexistente) y se guarda 0600, del usuario del sitio, en `despliegues/.ssh` o `despliegues/.credencial`, fuera de la carpeta pública, de PHP y de la aplicación en marcha (`InaccessiblePaths`); nunca vuelve por la API ni va a la auditoría (solo método, huella o cuatro últimos caracteres y fecha) y viaja a `maquita-sitios` en un archivo 0600 de `subidas/`, no en los argumentos de sudo. Git la recibe por `GIT_SSH_COMMAND` o por un ayudante de credenciales que lee el archivo, nunca en la dirección ni en `.git/config`. Módulo común `deploy/sitios/lib/git_clave.py` (también para los sitios PHP, que siguen igual con su clave), órdenes `git-credencial`, `git-credencial-guardar` y `git-credencial-borrar` (la primera, de lectura en el portal y en las fichas de API), validador aparte `sudo_git_credencial.py` para `maquita-sudo`, ajuste `77-repositorios-privados.sh` y sección «Repositorios privados» en `docs/PORTAL-V1.11.md` (métodos, ventajas y riesgos, y por qué no tokens personales ni contraseñas).
- **Pantalla de entrada del webmail por dominio, sin configurar nada** (pedido de Andes): `/api/branding` devuelve, según el nombre de servidor de la petición (`mail.<dominio>` y `webmail.<dominio>` llevan a `<dominio>`; manda el portal de empresa si existe), `dominio`, `login_placeholder` (`usuario@<dominio>`), `bienvenida` («Correo de <org_name>» de la marca de ese dominio, o de la general para los dominios de la casa), `contacto_admin` (el `org_email` de la marca del dominio o, si no hay, el correo de su administrador en `pd_admins` o `domain_admins`; nunca listas de usuarios) y su `primary_color`. El nombre de servidor no se da por bueno: se normaliza (minúsculas, sin puerto ni punto final), debe estar bien formado y el dominio debe existir y estar activo en el servidor; si no, se devuelven los valores generales. Caché de un minuto (`backend/app/branding/entrada.py`).
- La pantalla de entrada usa esos datos: sugerencia del campo de correo, bienvenida bajo el logo, «¿Olvidaste tu contraseña?» con el correo al que escribir (enlace `mailto:`) y el color de la marca en el botón y los enlaces; sin datos, los textos neutros de siempre (`frontend/src/components/auth/AyudaEntrada.tsx`).

### Corregido
- **DOMPurify 3.4.17** en el webmail: la 3.4.16 tenía avisos críticos (GHSA-cg2g-xh64-v4q7, GHSA-mrv2-3pqr-j5jr, GHSA-c6gr-qvv4-5v3f); es la que limpia el HTML de los correos.
- **La corrección de `maquita-contener` de la v1.11.1 no llegaba a los servidores** (ajuste `76-contencion-al-dia.sh`): el instalador de la protección de salida nunca sobrescribe `maquita-contener`, `maquita-outbound` ni `maquita-anomalia-salida.py`, y el actualizador no los reinstalaba. El ajuste reemplaza cada uno solo si lo instalado es idéntico a una versión anterior del repositorio; si alguien lo cambió a mano, no lo toca y lo avisa. Lo descubrió el nuevo informe de archivos del sistema del actualizador.
- **Sitios, autoconfiguración y autodiscover en nginx anterior a 1.25.1** (Debian 12, Ubuntu 22.04): las plantillas usaban `http2 on;`, que esas versiones no conocen, y `nginx -t` rechazaba el sitio nuevo. Ahora se escribe la forma antigua (`listen 443 ssl http2;`) cuando hace falta (`deploy/sitios/lib/nginx_http2.py` y `deploy/tools/nginx-http2-compatible.sh`).
- **`certificado-auto` fallaba cada 30 min con un servidor que no se llama `mail.<dominio>`** (aviso de Andes, `MAIL_HOST=hosting.<dominio>`): el certificado del servidor usa ahora el nombre tal cual como linaje y nombre principal, y el dominio principal sale de `mail.<dominio>`, de `ORG_DOMINIO`, de la zona más corta que lo contiene o del propio nombre. Los errores de configuración salen como aviso con código 0 (el temporizador ya no queda en `failed`) y el panel los muestra en «Certificado del correo».
- El certificado del correo pasa también al portal de dominio (8444), que seguía con el provisional. Toda petición a certbot sigue llevando `--reuse-key --key-type ecdsa` (DANE), ahora en un único sitio (`certificado_base.pedir`).
- **Servidor detrás de un proxy: IP real y lista blanca de fail2ban** (pedido de Andes; `docs/PROXY-CONFIABLE.md`). Variables nuevas en `/etc/maquita-mail/organizacion.env`: `FAIL2BAN_IGNORAR` (direcciones o redes que fail2ban nunca banea), `PROXY_CONFIABLE` (el proxy, que se suma solo a esa lista) y `PROXY_MODO` (`proxy_protocol`, por defecto, para un proxy TLS *passthrough*; `cabecera` si el proxy termina el TLS y manda `X-Forwarded-For`). Cada valor se valida con `ipaddress` (nada que no sea una dirección o red llega a los archivos; se rechazan las redes más amplias que /8 o /16). `deploy/hardening/proxy/` genera `jail.d/zz-maquita-ignorar.local` (`[DEFAULT] ignoreip` para todas las cárceles; se lee después de `jail.local` y le gana, y conserva lo que ya ignoraban `jail.local` y los demás `jail.d/*.local`), `conf.d/maquita-ip-real.conf` (`set_real_ip_from` y `real_ip_header`) y, en modo `proxy_protocol`, entradas dedicadas al proxy en los puertos **4443** (webmail y sitios; el webmail es su servidor por defecto) y **4444** (portal de dominio) con `listen … ssl proxy_protocol`: el 443 sigue directo para la red local, el propio servidor, el guardián y `deploy-webmail.sh`. Los vhosts las incluyen con `include snippets/maquita-ip-real.con[f];`, que no hace nada si el archivo no existe; ya lo traen las plantillas del webmail, de los sitios, de autodiscover/autoconfig, de MTA-STS y del portal. `sitios-acceso.log` registra así la IP del visitante. Documentado con un ejemplo de nginx `stream` con `proxy_protocol on;`.
- Ajuste `75-fail2ban-proxy.sh`: lo aplica en los servidores ya instalados (también lo hacen `deploy/webmail/instalar.sh` y `deploy/sitios/instalar.sh` al terminar). Añade el `include` tras cada `listen 443 ssl` (y `8444`) de IPv4 de `sites-enabled`, copia antes cada archivo (nginx en `/etc/nginx/respaldos/`, fail2ban en `/var/backups/maquita-webmail/`), prueba `nginx -t` y `fail2ban-client -t` y vuelve atrás si alguno falla, y desbanea las direcciones de esas listas que estén baneadas. Sin las variables no cambia nada.
- **Guardián del correo**: prueba también el nombre público (`MAIL_HOST`) con el DNS normal, sin `--resolve`. Si `localhost` responde y el nombre público no, avisa «desde Internet no responde; ¿proxy baneado por fail2ban?» (nunca reinicia nada por eso y solo avisa si ese nombre respondió alguna vez desde el servidor, por los NAT sin *hairpin*; `GUARDIAN_PROBAR_PUBLICO=no` lo apaga). Avisa siempre si fail2ban tiene baneada una dirección de `PROXY_CONFIABLE` o `FAIL2BAN_IGNORAR` (`deploy/vigilantes/lib-proxy.sh`).
- **Lo que banea fail2ban se corta también en nginx** cuando hay proxy (en los dos modos): tras el proxy, el bloqueo del cortafuegos por la IP real no alcanza a quien entra por él. `geo $maquita_baneado` (la IP real tras `realip`) en `conf.d` y `if ($maquita_baneado) { return 444; }` en los snippets de los vhosts; acción nueva `action.d/maquita-nginx-baneo.conf` con su ayudante `/usr/local/sbin/maquita-nginx-baneo` (solo direcciones IP validadas, lista por cárcel y unión sin repetidos, temporal y `mv`, cerrojo `flock` y recargas de nginx agrupadas tras `nginx -t`), sumada con `%(known/action)s` (sin quitar la del cortafuegos ni la del MikroTik) a `sitios-escaneo`, `sitios-abuso`, `sitios-wp-login`, `nginx-http-auth`, `nginx-limit-req` y `maquita-webmail` (`jail.d/zz-maquita-proxy-baneo.local`). La instala el ajuste 75. Las cárceles que la reciben se reinician (`fail2ban-client reload --restart <cárcel>`), porque `reload` no cambia las acciones de una cárcel en marcha; los bloqueos vigentes se restauran desde la base de fail2ban.
- **Cortafuegos del panel: 4443 y 4444 solo para el proxy** (`maquita-cortafuegos`): lee `/etc/maquita-cortafuegos/proxy.json`, que el ajuste 75 escribe desde `PROXY_CONFIABLE` en modo `proxy_protocol` y borra si se quita; persistente al arrancar y nunca abierto a todo Internet (una red /0 se ignora y un valor no válido invalida el archivo entero). Sin ese cortafuegos, el ajuste solo avisa.
- **fail2ban baneaba al proxy TLS y dejaba el servidor entero fuera de Internet** (reportado por Andes): detrás de un nginx `stream` con SNI, las cárceles de los sitios (`sitios-escaneo`, `sitios-abuso`, `sitios-wp-login`) solo veían la IP del proxy en `sitios-acceso.log` y la banearon 24 h; el webmail, el portal 8444 y los sitios estuvieron 11 h sin servicio para Internet, y el guardián, que solo probaba `localhost`, no lo vio. `jail.local` fijaba `ignoreip = 127.0.0.1/8 ::1` sin forma de configurarlo y los instaladores lo reescribían (un `jail.d/*.conf` propio quedaba pisado). Ahora el proxy y las redes propias van en `organizacion.env` y ninguna instalación ni actualización los pisa.
- **Restos de «Maquita» que veían los usuarios de otras organizaciones** (aviso de Andes): el comentario de las tareas devueltas por salida de personal («… ya no labora en …») y la página de la simulación de phishing usan el nombre de la organización de la marca; los mensajes de consola del webmail dicen «[correo]» y «videollamada de la reunión». El APK se descarga con el nombre del producto (`<app_name>.apk`, atributo `download`) sin cambiar la ruta del servidor, para no romper a quien ya tiene la app. Las claves internas (`maquita_*`, `maquita-mail-offline`, `window.maquitaApp`) y la detección de las apps por agente de usuario no cambian: la app Android ya se reconoce también por el agente neutro `CorreoApp`; el cliente de escritorio solo envía `MaquitaTeams`, identificador interno que no ve nadie.
- `deploy/tools/comprobar-textos-marca.py` revisa también las cadenas de Python de `backend/app` y `panel-dominio/backend/app`, f-strings incluidas (con Python 3.12 o posterior no las veía), sin contar registros, rutas ni identificadores técnicos.

### Al actualizar
- El actualizador aplica los ajustes 75 (proxy de confianza: sin `PROXY_CONFIABLE` ni `FAIL2BAN_IGNORAR` no cambia nada), 76 (contención de cuentas al día) y 77 (repositorios privados).
- Detrás de un proxy TLS: ponga `PROXY_CONFIABLE="<IP del proxy>"` en `/etc/maquita-mail/organizacion.env`, aplique el ajuste 75 y apunte el proxy a los puertos 4443 (HTTPS) y 4444 (portal) con `proxy_protocol on;` (`docs/PROXY-CONFIABLE.md`).
- Certificado propio por dominio: `CERTIFICADO_MODO=por-dominio` en el mismo archivo. La clave del certificado principal no cambia (DANE).
- El informe de archivos del sistema aparece a partir de la siguiente actualización (la primera la hace todavía el actualizador anterior).

## [1.11.1] - 2026-10-22

Correcciones pedidas por Andes tras instalar la 1.11.0: el Editor de PDF y los Tableros vuelven a abrir con la sesión del webmail, llevan el nombre de la marca configurada, «Nuevo → Documento» del Drive funciona y nginx sirve el webmail como servidor por defecto.

### Corregido
- **Editor de PDF y Tableros respondían 401 a quien tenía la sesión abierta** (pedido de Andes; desde v1.8.2): su `auth_drive.py` comprobaba en Redis `imap_pass:<usuario>`, y desde el 12/10/2026 el webmail guarda la sesión como `imap_pass:<usuario>:<sid>`. Ahora, si el token trae `sid`, vale solo la clave de esa sesión (una sesión cerrada o revocada no revive por otra ni por la clave antigua); si no lo trae, la clave antigua o cualquier `imap_pass:<usuario>:*`, buscada con SCAN, MATCH (comodines escapados) y COUNT acotado, nunca KEYS. `auth_drive.py` es idéntico en las dos aplicaciones y una prueba falla si divergen.
- Misma comprobación vieja en otros dos sitios: las **invitaciones a reuniones** (`backend/app/meetings/router.py`) leían `imap_pass:<usuario>` y no salían nunca, sin aviso; ahora usan la credencial de la sesión (`get_user_password`, con el usuario de SMTP de las sesiones impersonadas). Y `maquita-contener lock` solo borraba `imap_pass:<usuario>`, así que no cerraba ninguna sesión: ahora borra también `imap_pass`, `imap_master` y `sess` de cada `sid` (SCAN) y `sids:<usuario>`.
- **Nombres fijos en las Aplicaciones del Drive**: el Editor de PDF llevaba «Raíces Maquita» en los títulos, la ayuda y el aviso de la firma (y «FARO Maquita» en el asistente y en los metadatos del OCR), y los Tableros «Drive Maquita». Ahora sale de la marca del Drive: el Almacén publica su `drive_name` (`config_kv`, el mismo del explorador) en `GET /api/almacen/marca` y las aplicaciones lo usan en plantillas (`{{ drive_name }}`) y JS (`window.DRIVE_NAME`) mediante `marca_drive.py` (idéntico en las dos; si el Almacén no responde, `DRIVE_NAME` del entorno; si no, «Nube»). `deploy/tools/comprobar-textos-marca.py` revisa ahora también `almacen/aplicaciones/pdf_editor` y `bi`: plantillas, JS y cadenas de Python (no comentarios ni docstrings), y allí tampoco admite «Raíces» ni «FARO».
- **«Nuevo → Documento (Word)» del Drive daba 405 Method Not Allowed**: `POST /api/almacen/archivos/crear` no existía en el Almacén del webmail (solo en el motor del sistema central) y la petición caía en el comodín `/api/almacen/<ruta>`, registrado solo para GET. Nuevo `api_crear.py` (Documento, Hoja de cálculo, Presentación, Texto y Diagrama) con documentos de Office en blanco armados con `zipfile` (`plantillas_office.py`, sin dependencias nuevas), permiso de edición en unidades compartidas y 409 si ya existe un archivo con ese nombre (antes lo habría convertido en versión). El comodín acepta ahora todos los métodos y responde 404 en JSON, para que una ruta que falte no vuelva a esconderse tras un 405.
- **Las Aplicaciones del Drive no veían la sesión en un Redis con contraseña** (ajuste `74-redis-aplicaciones-drive.sh`): `instalar-app.sh` escribía `REDIS_URL=redis://127.0.0.1:6379/0` en el `.env` del Editor de PDF y de los Tableros; si Redis pide contraseña, la comprobación fallaba y daba 401 aunque la sesión estuviera abierta. El instalador usa ahora el `REDIS_URL` de `backend/.env`, el ajuste lo corrige en los servidores ya instalados (copia del `.env` en `/var/backups/maquita-webmail/` y reinicio de la aplicación) y `auth_drive.py` deja un aviso en el registro cuando Redis no responde.
- **nginx: el webmail es el servidor por defecto** (ajuste `73-servidor-por-defecto.sh` y plantilla `webmail.conf`). Sin `default_server`, las peticiones con un nombre desconocido (la IP, o el nombre del equipo cuando no es `mail.<dominio>`) caían en el vhost del primer sitio de un cliente; `deploy-webmail.sh` veía un 301 y revertía una actualización correcta. El ajuste solo actúa si nadie es ya servidor por defecto, con copia previa y `nginx -t`.
- `deploy-webmail.sh`: la comprobación final prueba el nombre configurado y el del equipo, también contra el propio equipo, y si falla dice a dónde redirige y qué hacer.
- `instalar-app.sh bi` se detiene, con el remedio, en una CPU sin x86-64-v2 (VM de Proxmox con `kvm64`), donde NumPy no arranca; también avisa si `maquita-bi` no queda activo.
- Guía de OIDC: `claims_policies` es opcional; Authelia 4.38 no lo conoce y el panel pide los datos a `userinfo`.

### Al actualizar
- El actualizador aplica los ajustes 73 (nginx) y 74 (Redis de las aplicaciones) y reinicia el Almacén, el Editor de PDF y los Tableros. Si los Tableros no arrancan en una VM de Proxmox, cambie su CPU a «host» (`qm set <vmid> --cpu host`).

## [1.11.0] - 2026-10-21

La versión que cierra la hoja de ruta de hospedaje: ya no queda ninguna función de la tabla «alternativa a cPanel» pendiente. Trae búsqueda en el texto de los adjuntos, tableros de seguridad con Wazuh opcional, preparación para gran escala, entrada por OpenID Connect y soporte «como el cliente», transferencias DNS configurables, importación de cuentas desde CSV, enrutamiento de correo, y para desarrolladores: git en los sitios PHP, Node.js y Python desde el portal, usuarios y acceso remoto a bases, cortafuegos OWASP por sitio, claves SSH, fichas de API y DNS dinámico.

### Añadido
- **Búsqueda en el texto de los adjuntos** (`deploy/dovecot/fts/`, ajuste `63-busqueda-en-adjuntos.sh`, también en el instalador de servidores nuevos): el índice de texto completo de Dovecot 2.4 (fts-flatcurve) incluye ahora el texto de PDF, DOCX/XLSX/PPTX (y sus variantes con macros, sin abrir el VBA), ODT/ODS/ODP, Office 97-2003, RTF, HTML, comprimidos ZIP/TAR/gzip/bzip2/xz/7z (anidados, con nombres de archivo) y los metadatos EXIF de las fotos. Decodificador propio (`fts_decoder_driver = script`) que corre como el usuario sin privilegios `maquita-fts`, con límites de tamaño, bytes descomprimidos reales, archivos, profundidad, proporción de compresión, texto, tiempo y memoria; rechaza bombas de descompresión y XML con entidades, comprueba el tipo por los primeros bytes y nunca ejecuta macros. OCR con Tesseract opcional (`instalar.sh --con-ocr`). Detalle en `docs/BUSQUEDA-TEXTO-COMPLETO.md`.
- La papelera y el correo no deseado ya no se indexan al llegar (siguen siendo buscables).
- Indexación inicial de los buzones existentes en segundo plano (`systemd-run`, prioridad mínima de CPU y disco), sin cortar el servicio.
- **Panel → Servicios → «Búsqueda de texto completo»**: estado del índice (activo, adjuntos, buzones indexados, herramientas) y botón «Reindexar buzón», por el ayudante `maquita-fts` y una orden nueva de `maquita-sudo` validada con `fullmatch` (solo `estado` y `reindexar <buzón existente>`).
- Webmail: con el índice de adjuntos activo, la casilla de la búsqueda avanzada pasa a «Buscar también dentro del texto de los mensajes y de sus adjuntos» (`/api/mail/search/capacidades` devuelve `adjuntos`).
- **Bloqueo distribuido en Redis** (`backend/app/escala/bloqueo.py`): `SET NX` con caducidad, renovación y liberación solo por el titular (Lua), `una_vez_por_intervalo()` y elección de líder (`Lider`). Si Redis no responde, no se concede.
- **Comprobaciones para balanceadores**: `GET /api/salud` (proceso vivo, sin tocar la base) y `GET /api/listo` (PostgreSQL y Redis accesibles; 503 en drenaje o al apagarse) en el webmail; `/api/salud` y `/api/listo` en el panel; `/api/almacen/salud` y `/api/almacen/listo` en el Drive. Públicas y sin detalle.
- **PgBouncer opcional** (`PGBOUNCER=true`, modo transaction): sin caché de sentencias preparadas en asyncpg (servicio, programas `run.py`, conexiones sueltas, panel) y bloqueo de DDL de transacción en el Drive. Tamaño del pool configurable (`DB_POOL_MIN`, `DB_POOL_MAX`) y pool de réplica de lectura (`DATABASE_URL_LECTURA`).
- **Redis Sentinel** en el webmail: `REDIS_URL=redis+sentinel://…` o `REDIS_SENTINELS`, `REDIS_SENTINEL_MASTER`, `REDIS_SENTINEL_PASSWORD`.
- **Despliegue sin corte**: `deploy/escala/actualizar-sin-corte.sh` reinicia las réplicas una a una (drena, reinicia, espera `/api/listo`) y se detiene si una no vuelve. Ejemplos de HAProxy, nginx, PgBouncer, Sentinel y una unidad plantilla `maquita-webmail@.service` en `deploy/escala/`.
- **API v1 estable**: `/api/v1/...` es un alias de `/api/...` (cabecera `API-Version: 1`); las rutas actuales no cambian.
- **OpenAPI exportada**: `scripts/exportar-openapi.py` genera `docs/api/webmail-openapi.json` y `docs/api/panel-openapi.json` (`--comprobar` para el CI, `webmail --v1` para generar clientes).
- **Prueba de carga** `deploy/escala/prueba-carga-webmail.py` (inicio de sesión, bandeja y búsqueda; p50/p95/p99) con objetivos documentados.
- **Soporte largo**: canal de actualización `estable-X.Y` (solo parches firmados de esa serie) y `RAMA=estable/X.Y` en `publicar-version.sh`; política en `docs/SOPORTE-Y-VERSIONES.md` (24 meses de parches de seguridad por serie LTS).
- **Entrada al panel general (8443) con OpenID Connect** (pedido de Andes): configuración desde **SSO / Identidad** (solo superadmin) con emisor, client_id, client_secret cifrado con la llave de credenciales (Fernet), claim de usuario, claim y grupo requerido opcionales, texto del botón y «crear la cuenta si no existe» (apagado por defecto). Flujo *authorization code* con PKCE S256, `state` ligado al navegador y `nonce`; el `id_token` se valida con el JWKS del proveedor (solo firmas asimétricas), `iss`, `aud`/`azp`, `exp`, `iat` y `nonce`, y lo que falte se pide a `userinfo`. Se enlaza con `admin_users` por nombre de usuario o correo; si la cuenta tiene segundo factor, se le sigue pidiendo. Botón «Entrar con Identidad» en la pantalla de entrada solo si está activada. Ejemplo de Authelia en la documentación.
- **Vale de entrada por consola**: `maquita-panel vale-entrada <admin> --vida 120` devuelve `https://<servidor>:8443/entrar?vale=…`, de un solo uso (guardado como hash, 900 s como mucho). La sesión que abre no cuenta como abierta con segundo factor.
- **Soporte «como el cliente» en el portal de dominio (8444)**: botón «Entrar como soporte» en **Dominios** y `maquita-panel-dominio vale-soporte <dominio> [--solo-lectura|--con-acciones] [--vida 300]`. Vale de un solo uso que abre una sesión de soporte de ese dominio (60 minutos, `PD_MINUTOS_SOPORTE`), sin la clave ni el segundo factor del cliente. En solo lectura (lo normal) el portal rechaza con 403 todo POST, PUT, PATCH y DELETE salvo cerrar la sesión, y el intermediario de los sitios solo acepta su lista cerrada de órdenes de lectura; con acciones, cada una queda en `pd_auditoria` con la marca de soporte. Franja visible «Sesión de soporte (solo lectura)» en el portal.
- Auditoría de todas las entradas: `login_oidc`, `login_oidc_fallido`, `login_vale`, `vale_entrada_emitido`, `oidc_config` y `soporte_vale_emitido` en el panel; `soporte_entrada` («el superadmin X entró como soporte de …») en `pd_auditoria`.
- Pruebas del panel general en `admin-panel/backend/tests` (proveedor OIDC simulado) y su trabajo en el CI.
- **Zonas DNS: transferencias a servidores secundarios** (`maquita-dns servidor --transferir-a IP[,RED] --notificar-a IP[:PUERTO] [--tsig generar|quitar] [--maestro-oculto si|no] [--quitar-transferencias]`, `--zona Z` para un ajuste propio y `--mostrar-secreto`): `allow-transfer` y `also-notify` de todas las zonas salen de `/etc/maquita-dns/servidor.json`, fuera del repositorio, así que las actualizaciones ya no los pisan. Clave TSIG `hmac-sha256` opcional en `/etc/bind/maquita-tsig.key` (con clave hacen falta la IP y la clave), nunca impresa sin orden explícita. «Maestro oculto»: comprueba que ningún servidor de nombres apunte a este servidor. Cada cambio pasa por `named-checkconf` y vuelve atrás si BIND lo rechaza; después `rndc reconfig` y aviso a los secundarios. Sin configurar nada, lo de siempre (`allow-transfer { none; }`, `notify no`). Tarjeta «Servidores secundarios» en Zonas DNS → Ajustes (`/api/dns/transferencias`). Guía en `docs/CONFIGURAR-DNS.md` (maestro oculto, secundario público y HE.net); pruebas en `backend/tests/test_dns_transferencias.py`.
- **Seguridad → Tableros** en el panel general (v1.11, sin Grafana ni dependencias pesadas: React y Recharts del propio panel), una página por tablero en `admin-panel/frontend/src/pages/seguridad/`:
  - **Flujo de correo**: entregados a buzones, enviados fuera, rechazados (en la conexión y por el filtro), spam (Rspamd: rechazado, marcado, aplazado), rebotados, diferidos y cola, por hora o por día.
  - **Inicios de sesión**: correctos y fallidos por servicio (webmail, IMAP, POP3, SMTP, ActiveSync y el propio panel) y por país con la base GeoIP local que ya usaba el correo (ninguna IP sale del servidor; sin ASN, la base libre no lo trae), IP con más fallos y cuentas más atacadas. Los accesos del webmail y de Z-Push a IMAP desde 127.0.0.1 o la red de Docker no se cuentan dos veces; ActiveSync cuenta un acceso correcto por hora, cuenta e IP.
  - **Cumplimiento**: búsquedas y exportaciones de eDiscovery, retenciones legales puestas, liberadas y activas, políticas de retención y las acciones de cumplimiento de la auditoría del panel y del webmail.
  - **Anomalías** con reglas simples y explicables: país nuevo para la cuenta (aprende la primera vez), varios fallos seguidos de un acceso correcto, hora inusual (solo webmail y panel, con historial suficiente) y muchas cuentas desde una misma IP. Avisos por correo con `lib-avisos.sh` de los vigilantes (`ORG_CORREOS_AVISOS`), con tope por hora, y escalamiento sencillo: una alerta alta sin reconocer pasadas N horas se avisa otra vez como ESCALADA (también a `ORG_CORREOS_ESCALAMIENTO`). Flujo abierta → reconocida → cerrada (resuelta o falso positivo, con motivo obligatorio).
  - **Informes** en CSV (con BOM y sin inyección de fórmulas) y un informe completo en HTML imprimible para guardar como PDF desde el navegador (el proyecto no tenía biblioteca de PDF).
  - **Ajustes**: reglas y umbrales, avisos, escalamiento, zona horaria y retención (400 días los resúmenes y las alertas cerradas, 90 el detalle por cuenta e IP; configurable).
- **Recolector** `app.seguridad.recolector` (`maquita-seguridad-recolector.timer`, cada 5 minutos): lee solo lo nuevo de `/var/log/mail.log` (o del diario de systemd, por cursor), del acceso de ActiveSync, de la auditoría del webmail y del panel (por último id) y de `/stat` de Rspamd (por diferencia), y guarda totales por hora en tablas propias (`seg_*`); las pantallas no leen registros. Instalación en `deploy/seguridad/instalar.sh`, que usan el instalador y el ajuste 64.
- Endpoints `/api/seguridad/*` solo para operadores (superadmin y admin); la configuración solo superadmin. Reconocer, cerrar, cambiar la configuración y cada descarga de informe quedan en la auditoría del panel.
- **Inicios de sesión fallidos del panel en la auditoría** (`login_failed`, con el motivo: usuario desconocido, contraseña, segundo factor, cuenta bloqueada o desactivada). Antes solo se apuntaban los correctos.
- **Wazuh opcional** (`instalar-app.sh wazuh`, `deploy/wazuh/`): agente del repositorio oficial con la huella de la clave comprobada y versión fija retenida, registro contra el manager que indique el administrador (`WAZUH_MANAGER`, `WAZUH_REGISTRATION_PASSWORD`), bloque propio en `ossec.conf` con los registros de Maquita (`/var/log/maquita/seguridad.json` en JSON, que escribe el recolector: alertas, auditoría del panel y cumplimiento) e integridad de archivos de `/etc/postfix`, `/etc/dovecot`, `/etc/nginx`, `/etc/maquita-mail`, `/etc/rspamd`, `/etc/sudoers.d`, los ayudantes y el código (sin `report_changes`, por las claves). En servidores sin `mail.log`, `maquita-diario-wazuh.service` copia del diario el correo y la autenticación. Decodificadores y reglas del manager (100800-100899) para `maquita-sudo`, el JSON de seguridad y los vigilantes en `deploy/wazuh/manager/`, con `instalar-reglas.sh`. Tarjeta de estado del agente en el panel con el ayudante `maquita-wazuh estado`, validado con `fullmatch` en `maquita-sudo`. Guía para montar el manager todo en uno (con el indexador OpenSearch) en otra máquina: `docs/WAZUH.md`.
- Pruebas: `admin-panel/backend/tests/` (lectura de registros, agregación, reglas de anomalía con datos sintéticos, una pasada completa del recolector, rutas con permisos y auditoría, informes) y `backend/tests/test_wazuh_agente.py` y `test_maquita_sudo.py` (ayudante, bloque de `ossec.conf`, reglas del manager y validación de `maquita-wazuh`). Trabajo nuevo de CI «Panel general Tests».
- **Importar cuentas desde un archivo CSV** en el panel general (Buzones → Importar CSV) y en el portal del dominio (Cuentas → Importar CSV): columnas `correo`, `nombre`, `clave`, `cuota_mb` y `alias` (separados por `;`), con coma o punto y coma como separador. Vista previa fila a fila sin tocar nada (dominio ajeno, ya existe, repetido en el archivo, contraseña débil según la política del portal, cuota excedida, tope de cuentas o alias del dominio), después se crean solo las válidas y se descarga un informe. Las contraseñas que faltan se generan y se entregan una sola vez en un CSV. Hasta 2000 filas y 1 MB; los CSV exportados van protegidos contra fórmulas (`=`, `+`, `-`, `@`). El portal respeta el alcance y los topes del dominio y manda el archivo por bloques (su límite es 64 KB por petición). Auditoría: `mailbox_importar` (panel) y `cuentas_importar` (portal), sin contraseñas. Guía: `docs/IMPORTAR-CSV-Y-ENRUTAMIENTO.md`.
- **Enrutamiento de correo por dominio** (Dominios → Enrutamiento, panel general): MX de respaldo (el servidor acepta y encola el correo de un dominio que vive en otro servidor) y reenvío fijo a `smtp:[servidor]:puerto` con TLS obligatorio opcional; lista opcional de destinatarios válidos. Postfix lo lee de la base con cuatro mapas nuevos (`pgsql-enrutamiento-*.cf`: `relay_domains`, `relay_recipient_maps`, `transport_maps`, `smtp_tls_policy_maps`) y el dominio enrutado sale de `virtual_mailbox_domains`. Sin relé abierto: dominio exacto, `relay_recipient_maps` siempre puesto (sin lista, solo `@dominio` exacto; nunca subdominios ni otros dominios) y el ajuste 68 se niega a aplicar si Postfix no rechaza destinos ajenos o si `mynetworks` abarca Internet. Pruebas con las consultas reales sobre SQLite y con el ajuste sobre una configuración de Postfix de prueba.
Guía: [docs/BASES-WAF-CLAVES.md](docs/BASES-WAF-CLAVES.md). En el panel general (Sitios web) y en el portal del cliente (Mi sitio web), siempre por el intermediario, que vuelve a comprobar sesión, ficha y dominio.
- **Usuarios de base con permisos a medida** (MariaDB y PostgreSQL): usuarios adicionales `u_<sitio>_<sufijo>` por base, con perfil (lectura, escritura, estructura, todo) o lista fina de privilegios; clave nueva (se muestra una vez) y borrar. Identificadores con `re.fullmatch` y comillas, privilegios de listas cerradas (`deploy/sitios/lib/bases_privilegios.py`, `bases_usuarios.py`). Al borrar una base o el sitio se borran antes sus usuarios.
- **Acceso remoto a bases por IP con TLS**: cuentas remotas con `REQUIRE SSL` (MariaDB) y líneas `hostssl … scram-sha-256` comprobadas con `pg_hba_file_rules` (PostgreSQL 16+); el cortafuegos del proyecto abre el 3306/5432 solo para esas IP (`/etc/maquita-cortafuegos/bases.d/`). Nunca `/0`; desde el portal como mucho `/16` (IPv4) o `/48` (IPv6); más amplia solo con la confirmación del superadministrador con segundo factor. Certificado de Let's Encrypt del servidor copiado para las bases y renovado con un gancho de certbot (`maquita-bases-tls`, sin tocar la clave ni DANE).
- **Cortafuegos de aplicaciones web por sitio** (ModSecurity v3 + OWASP CRS completo): modo apagado / solo detectar / bloquear, paranoia 1–2, exclusiones por regla (en todo el sitio o en una ruta) y visor de los últimos bloqueos (sin la consulta ni los datos de quien visita). Reglas por sitio en `/etc/maquita-sitios/waf/`, perfiles de aplicación en `/etc/nginx/sitios-waf/perfil-*.conf` (las excepciones de WordPress, Joomla y el catálogo siguen igual), registro por sitio con logrotate; copia previa y `nginx -t` con vuelta atrás.
- **Claves SSH por cuenta SFTP** (principal y adicionales): ed25519, ECDSA o RSA ≥ 3072, comprobadas con `ssh-keygen -l`, con `restrict`, en `/etc/ssh/claves-sitios/<usuario>` (de root, fuera del encierro); la de la cuenta principal solo vale con el acceso FTP/SFTP activado.
- **Fichas de API** del portal (`mqd_…`) y del panel general (`mqa_…`): alcance (lectura y áreas; falla cerrado), caducidad de 1 a 365 días, se muestran una vez, se guardan con hash, se revocan y quedan auditadas; se crean solo desde una sesión con un código nuevo del segundo factor y nunca dan acceso a la cuenta, a los administradores ni a otras fichas. El intermediario del portal vuelve a comprobar el alcance de cada orden.
- Órdenes nuevas de `maquita-sitios` (`bases-usuarios`, `base-usuario-*`, `waf`, `waf-*`, `ssh-*`) en `lib/ordenes_desarrollo.py`, validadas en `maquita-sudo` (`_validar_sitios_desarrollo`).
- Ajustes `71-bases-waf-claves-sitios.sh` (ayudante, perfiles y vhosts con las reglas de cada sitio, sshd con `AuthorizedKeysFile` y tabla `pd_fichas_api`) y `72-bases-acceso-remoto-tls.sh` (MariaDB y PostgreSQL con TLS en la red; solo con el cortafuegos del proyecto activo; reinicia los dos motores una vez), con `--simular` y respaldo.
- Pruebas: `backend/tests/test_sitios_bases_usuarios.py`, `test_sitios_waf_claves.py`, `test_sitios_portal_v111.py`, `test_maquita_sudo_desarrollo.py`, `test_panel_fichas_alcance.py`, y en el portal `test_sitios_v111.py` y `test_fichas_api.py`.
- **Alias de dominio desde el portal** (pestaña «Dominios» de cada sitio): hasta 10, solo dentro de los dominios
  asignados al cliente; los reservados dan 403 y los que ya usa otro sitio, 409 sin decir de cuál. Con HTTPS, el
  certificado se amplía. `maquita-sudo` admite ahora listas de alias de más de 300 caracteres (antes, 10 alias
  largos se rechazaban también en el panel general).
- **Despliegue desde git de los sitios PHP**, en el portal (pestaña «Git») y en el panel general («Archivos y
  datos» → «Git»): repositorio por ssh o https, rama, carpeta que se publica, carpeta que sirve la web y archivos
  que nunca se tocan; clave de despliegue ed25519 por sitio (se muestra la pública); botón «Desplegar» en segundo
  plano (unidad `sitio-git-<usuario>`); gancho con secreto para desplegar con cada push (GitHub, Gitea, Forgejo,
  Gogs y GitLab), comprobado en root por el intermediario del portal; `git clone` y `rsync --checksum
  --delay-updates --delete-delay --safe-links` con el usuario del sitio, sin ganchos de git y solo contra
  servidores con dirección pública; copia del sitio antes del primer despliegue; registro de los últimos 10
  despliegues y las 3 últimas versiones guardadas para volver atrás (`deploy/sitios/lib/git_sitio.py`,
  `git_despliegue.py`, `ordenes_v111.py`).
- **Aplicaciones Node.js, Python y estáticas desde el portal** (pestaña «Node.js y Python»), las mismas del panel
  general con sus límites (768 MB, 1,5 núcleos, 256 tareas): sin puerto público, con git solo desde Internet y
  contando para el disco del dominio; de las variables de entorno solo los nombres van a la auditoría.
- **CPU y memoria por sitio** (panel y portal, pestaña «CPU y memoria»): el temporizador `sitios-recursos` mide
  cada 5 minutos la unidad de systemd de la aplicación (grupo de control) y el resto de los procesos del usuario del
  sitio (pool de PHP-FPM, tareas) en `/proc`, con memoria PSS; 24 horas por sitio y gráfico SVG sin bibliotecas
  (`deploy/sitios/lib/recursos.py`).
- **Información del servidor en el portal**: versiones de PHP, rutas, IP compartida, servidores de nombres de los
  dominios del cliente, cuotas, puertos de FTP y SFTP y servidores IMAP y SMTP, sin datos de otros dominios.
- **DNS dinámico**: fichas por nombre dentro de la zona de un dominio asignado (hasta 20), cada una con su usuario
  y su contraseña (hash SHA-256 de una ficha al azar de 144 bits), y `https://<servidor>/nic/update` compatible
  con dyndns2 (ddclient, inadyn, routers), con autenticación básica y como mucho 10 actualizaciones cada 10
  minutos por ficha. Cambia el registro A o AAAA por `maquita-dns`, sin tocar `deploy/dns`.
- Órdenes nuevas del intermediario (`ordenes_dominios.py`, `ordenes_propias.py`, `ordenes_git.py`,
  `ordenes_servidor.py`, `ordenes_ddns.py`, juntas en `v111.py`) y dos sin sesión con su propia prueba
  (`publico.py`); rutas del portal en `app/sitios/` y `app/publico.py`. Pruebas en
  `backend/tests/test_sitios_git.py`, `test_sitios_recursos.py`, `test_sitios_portal_v111.py`,
  `test_maquita_sudo_sitios_v111.py` y `panel-dominio/backend/tests/test_sitios_v111.py`.

### Cambiado
- `_process_scheduled_emails` sale de `main.py` a `app/mail/programados.py` (sin cambios de comportamiento).
- `SECURITY.md`: tabla de versiones con soporte al día y enlace a la política de soporte.

### Corregido
- **El índice de texto completo no se usaba** (ajuste 52): en Dovecot 2.4 el motor se activa con un bloque `fts flatcurve { }`, aunque esté vacío; sin él los módulos se cargan pero `doveadm` responde «fts not enabled for user's namespace» y cada búsqueda recorre los mensajes. `60-busqueda.conf` lo incluye y el ajuste 52 lo reinstala al actualizar. Comprobado con Dovecot 2.4.1 de Debian 13: indexar, buscar texto de un DOCX y de un PDF adjuntos, rechazo de una bomba ZIP y de un ZIP de seis niveles, `fts rescan` y reindexación encolada.
- El decodificador termina la lista de formatos con una línea vacía, como espera Dovecot («parser script didn't send empty EOF line»).
- El webmail no daba nunca una cuenta por indexada: leía `/var/lib/fts-indexar/hechos.txt` y la indexación nocturna escribe `/var/lib/maquita-busqueda/hechas.txt`; ahora lee los dos, así que las cuentas indexadas buscan en el texto de todo el buzón sin acotar a tres meses.
- eDiscovery: las palabras clave van dentro de `doveadm search` (con el índice, también en los adjuntos) en vez de filtrarse después con una vista previa del cuerpo, que perdía lo que no estaba al principio; y las órdenes `doveadm` pasan por `maquita-sudo`, el único programa que sudoers concede a `www-data` (las llamadas directas a `sudo doveadm` se rechazaban).
Arquitectura para gran escala (v1.11.0 provisional): el webmail puede correr en 2+ réplicas detrás de un balanceador para organizaciones de 300 a 5000 buzones. **La instalación de una sola máquina no cambia**: todo lo nuevo se activa con variables del `.env`. Guía en `docs/GRAN-ESCALA.md`.
- El lector de `/var/log/mail.log` corría en cada worker y cada línea entraba varias veces en `mail_trace` (4 con la configuración de serie). Ahora lo lleva un solo worker por máquina.
- El detector de fraude, la descarga de listas de amenazas y el restaurador de pospuestos corrían una vez por worker (consultas y descargas repetidas, alertas duplicadas en carrera). Ahora una vez por intervalo en todo el servidor o clúster.
- El progreso de «Sincronizar mi bandeja» del asistente vivía en la memoria de un worker: la pantalla podía ver «nada en curso» y lanzar otra sincronización a la vez. Ahora se comparte por Redis.
- Bloqueos consultivos de DDL de sesión que podían quedarse tomados (uno se pedía con `pool.execute()` en conexiones distintas): ahora son de transacción.
- Al apagar el webmail no se cancelaban las tareas de recordatorios ni de listas de amenazas.
- `maquita-sitios listar` ya no toma por un sitio el estado del servidor (`bases-remoto.json`) que vive junto a los metadatos de los sitios.
- El panel general crea la tabla de fichas de API con un cerrojo: varios workers que arrancaban a la vez chocaban y el panel no levantaba.
- Los vales de soporte y de entrada por consola usan el nombre completo del servidor si no hay `MAIL_HOST` ni dirección configurada.
- El panel ejecuta `maquita-actualizar` y `maquita-respaldos` por el intermediario cuando no corre como root.

### Al actualizar
El actualizador aplica las migraciones y los ajustes 63, 64 y 66 a 72 por sí solo. Para tenerlo en cuenta:
- El ajuste `66-entrada-oidc-y-soporte.sh` instala las órdenes de consola y, si hace falta, las tablas nuevas del panel y del portal de dominio. Detalle en `docs/ENTRADA-OIDC-Y-SOPORTE.md`.
- Quien parcheaba `zona.py` a mano para tener secundarios debe aplicar el ajuste `67-dns-transferencias.sh` antes de crear o borrar una zona: pasa a la configuración lo que hoy declara `/etc/bind/maquita-zonas.conf` (si usa claves TSIG o listas con nombre, no toca nada y pide hacerlo con `maquita-dns servidor`).
- Migración nueva `migrations/2026-10-21-tableros-seguridad.sql` y ajuste `64-tableros-de-seguridad.sh`, que activa el recolector de los tableros (`maquita-seguridad-recolector.timer`). El actualizador hace las dos cosas solo. El panel necesita `maxminddb` (ya en `requirements.txt`). Wazuh es opcional y no cambia nada mientras no se instale.
- Enrutamiento de correo: aplique las migraciones (`migrations/2026-10-21-enrutamiento-correo.sql`) y después el ajuste `68-enrutamiento-de-correo.sh` (`sudo bash deploy/ajustes/aplicar-ajustes.sh --aplicar`). Sin el ajuste, la tarjeta se guarda pero Postfix no la lee (el panel lo avisa).
- Los ajustes `69-cpu-y-memoria-de-los-sitios.sh` (temporizador `sitios-recursos`) y `70-git-y-dns-dinamico.sh` (git, rsync y ssh-keygen; carpetas de secretos; rutas públicas `/git-despliegue/` y `/nic/update` en el nginx del correo, con respaldo y vuelta atrás) se aplican con `deploy/ajustes/aplicar-ajustes.sh --aplicar` (el actualizador lo hace solo). Guía: [docs/PORTAL-V1.11.md](docs/PORTAL-V1.11.md).
- El ajuste `72-bases-acceso-remoto-tls.sh` reinicia MariaDB y PostgreSQL una vez (unos segundos sin bases, también para el correo); solo actúa si el cortafuegos del proyecto está activo. El correo que llegue en esos segundos queda en cola y se entrega solo.

## [1.10.0] - 2026-10-21

Hospedaje completo: funciones web, cuentas FTP adicionales, archivos y datos por sitio, en el panel general y en el portal del cliente. ActiveSync 16.1 (borradores del teléfono en el servidor) y libreta de la organización en los teléfonos. Probado de punta a punta en un servidor con portal y sitios (`prueba_aislamiento.py` y `prueba_mi_sitio.py`, con el bloque de la v1.10) y con teléfonos Android reales.

**Seguridad — PHP2Shell** (CVE-2026-109618 y CVE-2026-109619, ejecución remota de código en PHP, 9.2): el ajuste `62-php-al-dia.sh` instala las versiones corregidas de los paquetes PHP del servidor (8.4.27, 8.5.12…) y el 61 reconstruye Z-Push con PHP 8.3.36. Actualice cuanto antes.

**Al actualizar:** la compresión gzip (y brotli si nginx tiene el módulo) queda activada de serie en todos los sitios web; se puede desactivar por sitio en «Web → Optimización». El ajuste 61 reconstruye la imagen de Z-Push: los teléfonos se reconectan solos en segundos.

### Añadido
- **ActiveSync 16.1** (`deploy/z-push/`): Z-Push se construye con un commit fijo de su rama develop; los borradores del teléfono (Samsung Email, Gmail, app nativa de iOS) se guardan en el servidor y se ven en el webmail, como en Zimbra. Outlook para móviles sigue dejándolos en el teléfono. Parche propio: un contacto creado en el teléfono sin nombre llega con su correo como nombre (Radicale lo rechazaba). Ajuste `61-activesync-16.sh`, que vuelve a la imagen anterior si la nueva falla.
- **Libreta de la organización en ActiveSync** (`deploy/z-push/directorio/`): al escribir un destinatario en el teléfono o en Outlook aparecen los buzones activos del propio dominio (solo nombre y correo). Antes Z-Push buscaba una colección «GAL» de CardDAV que Radicale no tiene y respondía 403. Ajuste `60-libreta-de-la-organizacion.sh` para los servidores ya instalados.
- **Ventana «Web» en Sitios web**, con una pestaña por función. Cada cambio se genera como include de nginx del sitio (`/etc/maquita-sitios/nginx-web/<dominio>/`) por un mecanismo común (`deploy/sitios/lib/nginx_web.py`): copia previa, `nginx -t` y vuelta atrás automática si nginx lo rechaza. Todo sale del meta del sitio, así que `maquita-sitios regenerar` conserva los ajustes.
- **Redirecciones** 301/302 de una ruta (con o sin lo que hay debajo) o de todo el dominio (conservando la ruta), sin bucles y sin tocar la renovación del certificado.
- **Carpetas con contraseña** (autenticación básica): usuarios por carpeta, contraseña generada (se muestra una vez) o elegida; cifrado bcrypt (`apache2-utils`) o apr1, en `claves-carpetas/` del sitio, fuera de la carpeta pública. Los `.php` de la carpeta siguen pasando por PHP.
- **Páginas de error propias** (403, 404, 500, 502, 503) con un `.html` de la carpeta pública.
- **Protección contra hotlinking**: extensiones, dominios permitidos y buscadores.
- **Bloqueo de IP por sitio** (IPv4/IPv6 y redes, validadas con `ipaddress`).
- **Optimización para ADSL rural y satélite**: gzip de serie (y brotli si nginx tiene el módulo), caché del navegador para estáticos (30 días de serie) y caché de página `fastcgi_cache` activable para sitios PHP, con purga manual; nunca con sesión iniciada, en `/wp-admin`, el carrito, las búsquedas ni los POST.
- **Varias cuentas FTP/SFTP por sitio**, cada una encerrada en una subcarpeta (montaje bind sin seguir enlaces simbólicos, mismo UID que el sitio, raíz del encierro en `/srv/sitios-ftp/`); se vuelven a montar al arrancar (`sitios-ftp-montar.service`).
- Órdenes nuevas de `maquita-sitios` (`web`, `web-*`, `ftp-cuentas`, `ftp-cuenta-*`) validadas una a una en `maquita-sudo` (`validar_sitios_web`); pruebas en `backend/tests/test_sitios_funciones_web.py` y `test_maquita_sudo_sitios_web.py`.
- **Sitios web: archivos y datos** (v1.10, «Hospedaje completo»; panel general → Sitios web → «Archivos y datos»):
  - **Administrador de archivos** de la carpeta pública: listar, subir (hasta 512 MB), descargar por enlace de un solo uso, crear carpeta, renombrar o mover, copiar, borrar a una papelera del sitio (30 días, con recuperar), comprimir en .zip, descomprimir .zip/.tar.gz y permisos 644/755/600/700/640/750. Cada operación corre con el usuario del sitio, no como root (`deploy/sitios/lib/como_usuario.py`); las rutas se resuelven con realpath sin salir de la carpeta ni seguir enlaces que salgan, y la descompresión rechaza «zip slip», enlaces, bombas (1 GB y 20 000 archivos, contando los bytes reales) y archivos dañados.
  - **Errores y accesos**: últimas líneas (hasta 1000, con filtro) de `error.log` y `acceso.log` del sitio y del registro de errores de PHP de su pool, sin seguir enlaces.
  - **Visitas y ancho de banda** con GoAccess (MIT, del repositorio de Debian; el instalador de sitios lo instala): informe HTML por sitio cada noche (`sitios-datos-noche.timer`) desde los registros, también los ya rotados, entregado solo por el panel y aislado (`Content-Security-Policy: sandbox`), y resumen de visitas, páginas y bytes por día de los últimos 30 días.
  - **Disponibilidad**: comprobación HTTPS de cada sitio cada 5 minutos (`sitios-disponibilidad.timer`: código, tiempo y días que le quedan al certificado), historial de 24 h y aviso por correo al administrador de la aplicación (o a `ORG_CORREOS_AVISOS`) tras 2 fallos seguidos y al volver, con `lib-avisos.sh` de los vigilantes y como mucho 6 avisos por sitio y día.
  - **Copias del sitio que controla el cliente**: crear ahora (carpeta pública, código de la aplicación propia y un volcado SQL de cada base, en un .tar.gz), listar, descargar, restaurar (siempre con copia previa automática) y borrar; hasta 5 por sitio, en `/var/lib/maquita-sitios/copias`, aparte de los respaldos del servidor (restic).
  - Validación exacta de cada subcomando nuevo en `maquita-sudo`; la baja del sitio y `maquita-sitios regenerar` limpian estadísticas, estados de disponibilidad, copias (a la papelera) y descargas olvidadas. En los servidores ya instalados se activa al volver a ejecutar `instalar-app.sh sitios`.
- **Lo nuevo de la v1.10 también en el portal de dominio** («Mi sitio web», puerto 8444), para el administrador de cada dominio y solo en sus sitios: pestañas nuevas «Web» (redirecciones, carpetas con contraseña, páginas de error, hotlinking, IP bloqueadas, optimización y purga de la caché), «Archivos» (administrador de archivos con papelera), «Copias» y «Visitas y registros» (registros, estadísticas con el informe de GoAccess y disponibilidad), y las cuentas FTP adicionales en «FTP»; el editor de archivos de configuración pasa a llamarse «Configuración». El intermediario `maquita-sitios-portal` tiene una lista cerrada propia para estas órdenes (`ordenes_web.py`, `ordenes_datos_portal.py`), con el mismo alcance (404 lo ajeno, 403 lo reservado) y la segunda barrera de `maquita-sudo`; `disponibilidad-comprobar`, `datos-noche` y las reglas propias de nginx siguen fuera del portal, y la disponibilidad no muestra los correos de avisos generales del servidor. Subir, copiar, comprimir, descomprimir, crear y restaurar copias respetan la cuota de disco del dominio, que ahora suma también las copias del sitio. Las descargas (archivos, copias e informe) no las lee el portal: el intermediario las hace suyas y las pasa a la carpeta de subidas del portal con un nombre nuevo al azar (`entrega.py`), y el portal las entrega con un enlace de un solo uso que caduca a los 10 minutos (`descargas.py`); el informe se sirve con `Content-Security-Policy: sandbox`. Las contraseñas de carpetas y cuentas FTP se muestran una sola vez y no se auditan. Pruebas en `backend/tests/test_sitios_portal_v110.py`, `panel-dominio/backend/tests/test_sitios_v110.py` y los bloques v1.10 de `panel-dominio/pruebas/prueba_mi_sitio.py` y `prueba_aislamiento.py`. En los servidores ya instalados se activa con `deploy/sitios/portal/instalar.sh`.

### Corregido
- El actualizador no reiniciaba el portal de dominio (`maquita-panel-dominio`): tras actualizar seguía con el código anterior.

## [1.9.0] - 2026-10-21

El cliente administra su sitio web desde el portal de su dominio, sin depender del superadministrador (pedido de Andes). Probado de punta a punta en un servidor con portal y sitios (`prueba_aislamiento.py` y `prueba_mi_sitio.py`).

### Añadido
- **Instalador del portal de dominio** (`instalar-app.sh portal-dominio` → `panel-dominio/deploy/instalar.sh`): usuario, entorno, rol propio de base con clave al azar, tablas y permisos, servicio y nginx del 8444, e intermediario de sitios si los hay. Antes eran pasos a mano.
- **«Mi sitio web» en el portal de dominio** (`panel-dominio/`): cada administrador de dominio crea y administra los sitios de sus dominios y subdominios dentro de su cuota (aplicación del catálogo, entrar, contraseña nueva, revisar y actualizar, HTTPS, FTP, cron, bases con phpMyAdmin o Adminer, PHP, archivos con versiones, subir un paquete o migrar) y los registros DNS de su zona, con los del correo protegidos. La baja de un sitio se pide y la confirma el administrador general. Todo pasa por el intermediario root de los sitios; contraseñas mostradas una sola vez y nunca auditadas. Tarjeta «Mi sitio web» en el inicio.
- **Avisos de cuota del buzón** (`deploy/dovecot/avisos-cuota/`): al cruzar el 85 % el usuario recibe un correo con los pasos para liberar espacio; al 95 %, uno urgente y Tecnología una nota (`ORG_CORREOS_AVISOS`). Como mucho uno por buzón y umbral cada 7 días. Ajuste `56-avisos-de-cuota.sh` para los servidores ya instalados.
- **«Mi sitio web» en el portal de dominio: el intermediario** (`deploy/sitios/portal/`): `maquita-sitios-portal`, activado por socket y sin fiarse del portal (SO_PEERCRED, sesión revisada en la base, solo sitios de los dominios asignados, nombres del correo reservados, registros DNS del correo protegidos, subidas sin enlaces y validador de `maquita-sudo` como segunda barrera). Cuotas por dominio (`pd_cuotas_sitio`: sitios, disco y bases) que fija el superadministrador en «Administradores de dominio», donde también confirma o rechaza las bajas de sitio (`baja_sitio`). Archivos de la carpeta pública con versiones; «Bases → Entrar» abre phpMyAdmin o Adminer también en el portal. Se instala con los sitios web si el portal está; ajuste `58-sitios-en-el-portal.sh` para los servidores existentes.

### Corregido
- **Instalación en un servidor que no se llama `mail.<dominio>`** (aviso de Andes): el vhost de autodiscover seguía pidiendo `/etc/letsencrypt/live/mail.<dominio>/` y nginx no arrancaba en 443; también fallaba `nginx -t` al instalar los sitios. Ahora todo vhost cuyo certificado aún no existe arranca con el provisional (`deploy/webmail/nginx/certificado-provisional.sh`) hasta emitir el real, y `emitir-certificado.sh` usa el nombre del servidor de la instalación (`MAIL_HOST`, que se guarda en `backend/.env`).
- **`instalar.sh` no creaba `/etc/maquita-mail/organizacion.env`** (aviso de Andes): sin él, los avisos de cuota y de los vigilantes iban a direcciones de ejemplo. Ahora lo crea con el dominio, el servidor y `ORG_CORREOS_AVISOS` (nunca lo sobrescribe); ajuste `57-datos-de-la-organizacion.sh` para los servidores ya instalados.

- **Permisos de los `.env`**: `instalar.sh` dejaba `backend/.env` (clave de la base y secretos del webmail) legible por cualquier usuario del sistema, también por los de los sitios web. Ahora 640 root:www-data, y `almacen/.env` 600; ajuste `59-permisos-de-los-env.sh` para los servidores ya instalados.
- El portal de dominio guardaba los logos en `/opt/webmail` (no existe): ahora en la carpeta del repositorio.
- «Avanzado → Archivos» del panel ya no sigue enlaces simbólicos como root al guardar o leer un archivo del sitio.
- Las validaciones de `maquita-sudo`, del ayudante de sitios y del portal comparan la cadena entera: un argumento con un salto de línea al final ya no pasa.
- Las pruebas del portal de dominio corren en la integración continua.

## [1.8.3] - 2026-10-21

Mejoras que existían solo en el servidor de producción llegan a todas las instalaciones (ajustes 51 a 55).

### Añadido
- **Búsqueda de texto completo del correo** (`deploy/dovecot/busqueda/`): Dovecot con fts-flatcurve, índice al llegar cada correo, indexación nocturna del correo antiguo, compactación diaria y caché de adjuntos. Instalador nuevo y ajuste `52-busqueda-texto-completo.sh` para los servidores existentes.
- **Cuotas de buzón aplicadas por Dovecot 2.4** (`deploy/dovecot/cuotas-y-antispam.conf`): la cuota de la tabla `mailbox` llega como `quota_storage_size` del userdb (el `quota_rule` de la 2.3 se ignoraba y la cuota no se aplicaba); también al entregar (LMTP) y visible en los clientes (IMAP QUOTA).
- **Aprendizaje del antispam al mover correos**: mover a «Junk» enseña spam a Rspamd y sacar de «Junk» enseña legítimo (IMAPSieve + `rspamc`); reequilibrio mensual del Bayes con el correo conservado en la bandeja (`maquita-reentrenar-ham.timer`).
- Ajuste `51-cuotas-y-aprendizaje-antispam.sh` para los servidores ya instalados (valida con `doveconf -n` y deja todo como estaba si falla; no toca servidores con cuotas propias).

- **Vigilantes del correo** (`deploy/vigilantes/`): entrega local, servicios web y correo, milter, señales de intrusión, salud del correo, configuración del panel e informe diario; ajuste `53-vigilantes.sh`.
- **Seguridad del correo y la web** (`deploy/hardening/seguridad-correo-web/`): rechazo de remitentes con metacaracteres de shell, regla anti «../» que ya no bloquea adjuntos como `BODA..pdf`, política de referer del Almacén, escaneo ClamAV semanal y reconciliación de cuarentena; ajuste `54-seguridad-correo-web.sh`. Pruebas de humo en `deploy/pruebas-humo/`.
- Parada ordenada del webmail (cierre en 3 s, `KillMode=mixed`); ajuste `55-webmail-parada-ordenada.sh`.

### Corregido
- `protocol lmtp` declaraba `mail_plugins = sieve`, que reemplaza los módulos globales: ahora es un bloque que se suma a ellos.
- El panel de dominio apuntaba a `/opt/webmail`, que no existe: ahora usa `/opt/maquita-webmail`.
- «Aplicar en todo» de Personalización también cambia el título del webmail y de la app en iPhone.
- `maquita-dns servidor` movía el correo y el SPF a la IP de la web al cambiar solo esta: cada registro sigue a su función.

## [1.8.2] - 2026-10-20

### Añadido
- **Apps propias por organización** (`docs/APPS-PROPIAS.md`): ruta `/webmail/descargas/` en todos los servidores para publicar el APK de Android de la organización (solo `.apk` y `.json`; lo ausente da 404). Instaladores nuevos y ajuste `50-nginx-descargas-app.sh` para los existentes.
- La sección de descarga muestra el nombre de la organización (`app_name`) o el `nombre` del manifiesto; la app se reconoce también por el agente genérico `CorreoApp`.

### Corregido
- «Cerrar sesiones» mostraba la app Android como Chrome.

## [1.8.1] - 2026-10-20

Correo configurado solo en Outlook, celulares y Thunderbird para cualquier buzón de cualquier dominio del panel.

### Añadido
- **ActiveSync** (`instalar-app.sh activesync`, Z-Push en contenedor): correo, calendario y contactos en Outlook (clásico, nuevo y de celular), iPhone y Android. Lo instala el primer arranque de la plantilla.
- **Certificado del correo automático** (`maquita-certificado-correo.timer`, cada 30 min): se emite o amplía en cuanto los nombres de un dominio apuntan al servidor desde Internet.

### Corregido
- Autoconfiguración de Thunderbird/Evolution: bucle de redirecciones por HTTPS en `autoconfig.<dominio>`.
- El autodiscover anunciaba ActiveSync aunque no estuviera instalado (los clientes no caían en IMAP).
- Z-Push respondía 503 en una instalación nueva (faltaba el archivo de versión del estado).

## [1.8.0] - 2026-10-20

Panel de hospedaje propio (sección **Hospedaje** y **Protección → Cortafuegos**), actualizaciones firmadas, plantilla de VM, chat en la misma máquina y respaldos. Todo lo nuevo de hospedaje es **opcional**: en una instalación existente esas secciones responden «no instalado» hasta que se instalen con `instalar-app.sh <sección>`. Ver `UPGRADING.md`.

### Añadido (hospedaje y administración del servidor)
- **Sitios web** (`instalar-app.sh sitios`, `docs/SITIOS-WEB.md`): sitios aislados (usuario, PHP-FPM, MariaDB), WordPress y Joomla verificados, FTPS/SFTP encerrados, HTTPS; entrar a WordPress sin contraseña (vale de un solo uso), nueva contraseña de administrador, revisión y actualización; protección con ModSecurity + OWASP CRS, límites de nginx y fail2ban. Visibilidad en buscadores e IA (schema.org, robots, sitemap, `llms.txt`).
- **Catálogo de aplicaciones** (29, por categorías y con buscador, como Softaculous): WordPress (y tienda WooCommerce), Joomla, Drupal, Backdrop CMS, Concrete CMS, Grav, MediaWiki, DokuWiki, phpBB, MyBB, Elgg, Moodle, Chamilo, Omeka S, Nextcloud, Piwigo, ProjectSend, Dolibarr, EspoCRM, SuiteCRM, GLPI, osTicket, Kanboard, LimeSurvey, Mautic, OpenCart, Matomo, FreshRSS y YOURLS. Cada una es un archivo en `deploy/sitios/lib/apps/` que el panel descubre solo; se descarga de su origen oficial, se verifica (suma publicada, firma del proyecto o SHA-256 de GitHub) y se instala sin asistente; si algo falla, el sitio queda vacío y sin base. **Bases adicionales** MariaDB o PostgreSQL por sitio; **phpMyAdmin y Adminer** dentro del panel, con **entrada directa** sin volver a escribir clave (usuario temporal de 2 h solo para esa base y vale de un uso).
- **Subir paquete y migrar** («Subir paquete»): un .zip o .tar.gz propio (hasta 512 MB) y, si se quiere, la copia .sql/.sql.gz de la base; se importa con el usuario del sitio y se conecta solo (WordPress con cambio de dirección, Joomla y `.env`).
- **Subdominios y dominios alias** («Nuevo sitio» y «Dominios»): el subdominio de una zona propia se publica solo en DNS; los alias amplían el certificado.
- **Trabajos de cron** («Cron»): hasta 20 por sitio, con la sintaxis de cron, como temporizadores de systemd encerrados con el usuario del sitio, «Ejecutar ahora» y registro.
- **Versiones de PHP** («Avanzado» → PHP): instalar otras versiones (repositorio firmado de packages.sury.org) y extensiones, pasar cada sitio a la versión que pida su aplicación y más ajustes por sitio (zona horaria, errores, OPcache, sesiones, ejecución de programas).
- Al activar HTTPS o cambiar alias, las aplicaciones del catálogo actualizan la dirección que guardan; las que solo admiten un dominio redirigen los alias al principal.
- **Configuración avanzada** («Avanzado»): reglas propias de nginx, ajustes de PHP por sitio y edición de los archivos de la aplicación; antes de cada cambio se guarda la versión anterior (restaurable) y nginx/PHP la comprueban: si la rechazan, se deja la anterior. «Copiar sin contraseñas» para consultar la configuración fuera del servidor.
- **Aplicaciones propias**: estáticas, Python (WSGI/ASGI) y Node.js como servicio systemd encerrado, desplegables desde git, con variables de entorno y puerto público opcional que abre y cierra el cortafuegos. `disable_symlinks if_not_owner` en todos los sitios.
- **Zonas DNS y «Nuevo dominio» en un paso** (`instalar-app.sh dns`, `docs/DNS-Y-DOMINIOS.md`): BIND autoritativo con validación previa; el asistente crea correo, DKIM, zona, sitio «en construcción», primer buzón y postmaster@.
- **Cortafuegos** (`instalar-app.sh cortafuegos`, `docs/CORTAFUEGOS.md`): iptables desde el panel, con cambios a prueba y vuelta atrás a los 60 s; el panel no permite cerrarse el acceso a uno mismo.
- **Certificado del correo para todos los dominios** (`mail.`, `autoconfig.` y `autodiscover.` de cada uno), usado por webmail, panel, Postfix, Dovecot y FTPS.
- **Identidad de la institución** (Personalización → «Aplicar en todo», `maquita-identidad`): nombre corto, descripción, redes, íconos generados desde el logo, nombre del Drive y páginas «en construcción»; los textos que mostraban otra organización salen de la marca configurada. Si no hay logo, se genera uno provisional con las iniciales.
- **Actualizaciones desde el repositorio** (`docs/ACTUALIZACIONES.md`): `maquita-actualizar` instala solo etiquetas `vX.Y.Z` firmadas por el equipo, con respaldo, validación antes y después y **vuelta atrás automática**; pantalla «Actualizaciones» y temporizador nocturno. `publicar-version.sh` crea y verifica la etiqueta firmada.
- **Plantilla de VM y primer arranque** (`docs/PLANTILLA-VM.md`): `preparar.sh`, `sellar.sh`, asistente en la consola de Proxmox (o archivo de respuestas), pantalla «Primeros pasos» (logo e información con «Omitir por ahora») y `exportar.sh`/`importar.sh` para llevar la plantilla a otra sede.
- **Chat institucional en la misma máquina** (`instalar-app.sh chat`).
- **Respaldos** (`docs/RESPALDOS.md`): `maquita-respaldos` con restic (incremental y cifrado; local y destino externo SFTP/REST/S3/disco); pantalla «Respaldos» para respaldar, comprobar y restaurar un sitio o los correos de un buzón sin tocar lo actual; `respaldo-vm.sh` programa en Proxmox el respaldo semanal de la VM completa.

### Corregido (hospedaje y administración del servidor)
- Instalador: nginx no servía HTTPS por faltar el upstream `webmail_api`; el panel no arrancaba sin `cryptography` (ahora 50.0.1); la sesión del panel chocaba con la clave básica de nginx.
- Chat: los disparadores de no leídos, vista previa y orden solo existían en la base original; ahora los crea `migrar_chat.py` en toda instalación.
- fail2ban arranca en una instalación nueva (registros creados antes y configuración comprobada).

### Añadido
- Correo web: la búsqueda se hace **solo en la carpeta elegida** (al pulsar una carpeta el ámbito pasa a «Esta carpeta») y la lista avisa «La búsqueda se realizará únicamente en la carpeta X», con «Buscar en todas las carpetas» a un clic. Menú contextual de la lista: **«Abrir en una nueva pestaña»** (ruta `/webmail/mensaje?folder=&uid=`, muestra solo ese correo sin tocar la bandeja), **«Marcar como spam»** (antes «Marcar como no deseado») y, en Correo no deseado, «No es spam» devuelve el correo a la Bandeja de entrada.
- Rspamd: `BAYES_SPAM` pasa a pesar 4,0 (`statistics_group.conf`): el Bayes ya no manda solo a no deseado. Nuevo `deploy/tools/vigilante-falsos-positivos.sh` (cron 07:10): lo que cayó en no deseado viniendo de un remitente al que ese buzón ya escribió vuelve a la bandeja, se aprende como legítimo y se informa a TI.
- Rspamd: el instalador instala el anti-suplantación (`deploy/rspamd/maquita-antispoof.lua`) con sus **mapas** de dominios propios y términos protegidos generados desde la base del panel (`sync-rspamd-maps.sh`, cron cada 10 min), y la lista gris deja pasar sin espera a los remitentes con DMARC alineado y DKIM válido (`MAQ_REMITENTE_AUTENTICADO`).

### Cambiado
- Correo web: la política de privacidad y cookies pasa al texto oficial aprobado por Gestión de Tecnología (datos del responsable, contacto, delegado, versión y fecha salen de `branding_settings`: `org_ruc`, `org_address`, `privacy_contact_*`, `dpo_*`, `privacy_updated`, `privacy_version`; plazo de respuesta a derechos: 15 días). Los botones «Aplicación móvil» de la cinta del correo y del calendario y una nueva sección «Aplicaciones» en Ayuda abren la descarga de la app Android publicada o la guía «Configurar mi correo», en lugar de «próximamente».
- Correo web: enlace permanente a «Política de privacidad y cookies» en el menú de Ayuda y en el menú del perfil (LOPDP: la información debe estar siempre disponible, no solo en el aviso). El texto de Soporte ya no muestra un correo de ejemplo.
- Correo web, menú Archivo: «Información de la cuenta» abre una ventana con los datos reales del buzón (correo, nombre, alias, cuentas compartidas, espacio usado con barra, conteos de carpetas y accesos a Configuración); antes mostraba un correo de ejemplo fijo. Los demás elementos del menú se nombran por lo que hacen: «Sincronizar (recargar correos)», «Exportar correo seleccionado (.eml)», «Imprimir», «Configuración de la cuenta».
- Panel de administración: las acciones de Rspamd se muestran en español en el gráfico «Acciones del antispam» del Dashboard y en las tarjetas e historial de Cuarentena (Rechazado, Rechazo temporal, Marcado como spam, Asunto reescrito, Lista gris, Aceptado); el nombre técnico queda en el título emergente.

### Añadido (privacidad)
- Aviso de cookies (LOPDP, Ecuador) en el inicio de sesión y en el correo: solo cookies necesarias, sin publicidad ni terceros; botón «Entendido» (se guarda en el navegador, no en cookie). Página pública «Política de privacidad y cookies» en `/webmail/privacidad` con responsable, finalidades, tabla de cookies, conservación, derechos y seguridad; el nombre de la organización sale de la marca configurada.

### Corregido
- Asistente «Pregúntale a tu correo»: «Sincronizar mi bandeja» fallaba con un 500 silencioso porque pedía los 3000 correos en un solo `UID FETCH` (tiempo de espera de IMAP agotado). Ahora la ingesta lee por tandas (`RAG_INGEST_PAGE`, 150), tolera tandas fallidas, corre en segundo plano y la pantalla muestra el avance (leídos/indexados) y los errores en vez de callarlos.
- Modo app (cliente de escritorio): `?app=1` ya solo deja la cookie `mail_app` cuando quien abre es el propio cliente («MaquitaTeams» en el User-Agent). En un navegador normal se ignora y, si quedó una cookie de antes, se borra. Antes los enlaces del chat con `?app=1` abiertos en el navegador predeterminado dejaban ese navegador un año sin cabecera ni buscador (se veía como «Chrome oculta la barra»).
- Inicio de sesión con verificación en dos pasos: un código equivocado consumía el vale y la pantalla seguía reintentando con él, así que todos los códigos siguientes daban «Credenciales o código incorrectos» aunque fueran válidos (solo se salía repitiendo la contraseña). Ahora el vale admite 5 intentos y dura 120 s (antes 60), el servidor distingue «código incorrecto» de «vale vencido o agotado», y en este último caso la pantalla vuelve sola al paso de la contraseña.
- Rspamd: `maquita-antispoof.lua` traía una lista fija de dominios de ejemplo; una instalación que no la editara mandaba a no deseado el correo legítimo de otros dominios de la casa (+6, `MAQ_DISPNAME_SPOOF`). Ahora lee `local_domains.map`.
- Envío: con un nombre visible con tildes, `From`/`To`/`Cc` codificaban también la dirección dentro de la encoded-word (inválido según RFC 2047). Ahora solo se codifica el nombre.
- Teléfonos: **wifi compartido con la flota**. Pestaña «Wifi de las sedes» en el panel (claves cifradas), lista para los teléfonos enrolados con versión en el latido, corrección de clave desde el teléfono con replicación y redes compartidas por los propios compañeros (eventos, hoteles, aliados) sin intervención de Tecnología.
- Teléfonos: anclas por punto de acceso wifi (BSSID) y triangulación por intensidad con las redes vistas al localizar; el latido en wifi de un AP conocido ubica el equipo con el radio del AP.
- Panel → Códigos de enrolamiento: **«Ver QR»** para los códigos de control completo. Genera en el servidor el QR de aprovisionamiento Device Owner (huella del APK publicado, código de enrolamiento dentro) con los pasos para leerlo en un teléfono restaurado de fábrica.
- Teléfonos: varios IMEI por equipo (doble SIM, eSIM). Los manda la app cuando puede leerlos (control completo) o los registra la persona desde «Mi teléfono» del correo web o Tecnología desde la ficha; ambos los ven con Copiar para darlos a la operadora si roban o pierden el teléfono.
- Teléfonos: `POST /api/dispositivos/gnss` recibe lotes de mediciones GNSS crudas (formato GnssLogger) y comando `gnss_crudo` del panel, para el experimento de corrección diferencial con la red REGME (mediciones de campo).
- Panel: la ficha de telemetría muestra «Redes por las que pasó» (sede por la red, wifi, horas).
- Teléfonos: el latido acepta `wifi_ssid` y `wifi_bssid`; «Teléfono extraviado» muestra a la persona a qué wifi está conectado su teléfono (si es el de su casa, ahí lo dejó) y la flota del panel lo ve bajo «Red».
- Correo web → Configuración → «Mi teléfono» → **«Teléfono extraviado»**: la persona ve la última ubicación conocida de su teléfono institucional en lenguaje llano (cuándo, margen, «Ver en Google Maps / OpenStreetMap»), sin datos técnicos, y puede pedir «Ubicar ahora» y «Hacer sonar» (mismos comandos que el panel, con push; quedan en la auditoría como pedidos del custodio; uno por minuto). Solo se muestran posiciones que el servidor guarda según la regla de la fase 2. `GET /api/settings/mi-equipo/ubicacion`, `POST /api/settings/mi-equipo/{id}/localizar|sonar`.
- Teléfonos: **anclas de red por sede** (`disp_anclas_red`). Si el teléfono reporta desde la red interna de una sede (subredes de los MikroTik; Maquita central con las coordenadas del GPS del NTP), el servidor sabe en qué sede está sin GPS: la flota lo muestra en «Red» y, con la ubicación autorizada, se guarda una posición por ancla con el radio de la sede como margen. Alta y baja desde Telemetría → «Anclas de red por sede». Al consultar la ubicación se muestra por defecto la posición más precisa de los últimos 15 minutos.
- Panel → ficha del equipo → Ubicación: aviso claro de que la posición de un celular es **aproximada**, con el margen de error en palabras (GPS, wifi, antena o avistamiento Bluetooth), si la corroboran otros teléfonos, y enlaces «Ver en mapa» a OpenStreetMap, Google Maps y Google Earth. Runbook §3b.
- Panel → Teléfonos institucionales → pestaña **«Telemetría»**: flota con semáforo de último contacto (verde < 1 h, amarillo < 24 h, rojo), batería, almacenamiento, red, versión de la app frente a la publicada, Android, administración, Play Protect, eventos rojos de 7 días, urgentes sin acuse y alertas; ordenable, filtrable por sede y estado, exportable a CSV (queda en la auditoría). Ficha por equipo con gráficas SVG de batería y almacenamiento (24 h, 7 d, 30 d), línea de tiempo de eventos, mensajes con quién leyó y cuándo, comandos y versiones por las que pasó. El rol lector (viewer) lo ve todo sin poder actuar.
- Panel → pestaña **«Alertas»** y trabajo programado `maquita-disp-alertas.timer` (cada 15 min): sin reportar, batería baja sostenida, almacenamiento casi lleno, app atrasada, eventos de seguridad sin revisar, Play Protect apagado y mensaje urgente sin acuse. Cada alerta se avisa una sola vez por correo a Tecnología, se cierra sola y queda en `disp_alertas`; resumen diario opcional a dirección. Umbrales editables desde el panel (`disp_config.alertas`). Resumen diario por equipo (`disp_resumen_diario`) que conserva la tendencia 12 meses.
- Panel → Códigos de enrolamiento: un código puede **asignarse a una persona** (buscador de buzones). Esa persona lo ve en solo lectura en Configuración → «Mi teléfono» del correo web, la app lo recibe por `GET /api/settings/mi-equipo` (campo `codigo`) y activa con un toque; queda como custodia al enrolar. La tabla muestra a quién está asignado y desde qué equipo se usó; «Ver» lo vuelve a mostrar (auditado). Requiere `DISP_CODIGO_CLAVE` en los dos `.env`.
- Runbook para no técnicos `docs/RUNBOOK-TELEFONOS-TELEMETRIA.md` (colores, qué hacer ante cada alerta, cuándo declarar perdido, respaldo de cierre, acceso de solo lectura).
- Latido de la app: campo opcional `admin_activo` (si la app sigue siendo administradora del dispositivo).

### Cambiado
- Configuración → «Mi teléfono» del correo web pasa a **solo lectura**: ya no se generan ni anulan códigos desde ahí (decisión de dirección del 22/09/2026); `POST` y `DELETE /api/settings/mi-equipo` se retiraron. El código lo asigna Tecnología desde el panel.
- Correo web en pantallas estrechas (< 600 px): se ocultan la marca y el botón de tema de la barra superior, «Todas las carpetas» / «Esta carpeta» se abrevian a «Todas» / «Carpeta» y el buscador puede encoger, así el perfil vuelve a verse en el teléfono (W-5).

### Corregido
- Correo web sin conexión: al abrir un correo ya descargado se usa la copia local (`getCachedMessage`) si no hay red o la petición falla, en vez de «No se pudo abrir el correo» (W-7). Al final de la lista, sin conexión, se explica que se muestran los días descargados en lugar de dejar la rueda girando (W-6).

### Añadido
- Correo web: botón «Confiar en este remitente» (en No deseado, barra del mensaje y clic derecho). Sus correos llegan siempre a la Bandeja de entrada aunque el filtro los marque como spam. Es por usuario y reversible en Configuración → Reglas de correo. Implementado con un script sieve personal `confianza` que `global-before.sieve` incluye antes de mover el spam a No deseado.

### Corregido
- «No es spam» devolvía error 500 (consulta SQL con texto sin comillas): corregida. Ahora, además de devolver el correo a la Bandeja de entrada, enseña al filtro que no es spam (aprende «ham»), igual que «No deseado» le enseña que sí lo es.

### Añadido
- Correo web: clic derecho sobre un correo ofrece «Marcar como no deseado» (o «No es spam») y «Bloquear remitente», además de los botones al abrir el mensaje.
- Correo web: al abrir un mensaje aparecen botones claros para «No deseado» (o «No es spam» en esa carpeta) y «Bloquear remitente». Usan los endpoints existentes de aprendizaje del filtro y crean una regla que manda a No deseado los próximos correos del remitente.

### Corregido
- La respuesta de la política de verificación en dos pasos (`/api/auth/2fa-policy/status`) ya no se cachea (`Cache-Control: no-store`): evita que una app con una respuesta vieja en memoria siga mostrando la pantalla de configuración.

### Cambiado
- La app propia de Maquita es un cliente de confianza para la política de verificación en dos pasos: no obliga a configurarla (el correo web sí, como hasta ahora). Se distingue por el agente de usuario.

### Añadido
- Configuración → «Mi teléfono»: cada usuario genera desde el correo web un código de un solo uso para activar la sección «Mi equipo» de la app en su propio teléfono (modo limitado, queda como custodio). Solo uno activo por persona; no da acceso al correo.

### Corregido
- Teléfonos institucionales (revisión del módulo): la carpeta de respaldo rechaza «.» y «..» (evita salir del almacén); la ficha del equipo ya no bloquea el guardado por un IMEI de 14-16 dígitos que reporta el teléfono (Luhn solo si son 15 y solo si cambió); el inventario de apps no se borra si un lote no trae paquetes válidos; el cierre de respaldo tolera una política mal tecleada; los avisos push guardan referencia para no perderse.

### Añadido
- Cuenta del sistema de Android: descubrimiento de cuenta por dominio (`GET /api/cuenta/descubrir`) y CalDAV/CardDAV accesible desde fuera autenticando con las credenciales del correo (owner_only). Ver `docs/DISPOSITIVOS.md`.

### Añadido
- Teléfonos institucionales: avisos push nativos con ntfy autoalojado (sin Google). Los mensajes urgentes y los comandos llegan al instante en vez de esperar el latido; la app recibe `push {servidor, tema}` al enrolarse. Ver `docs/DISPOSITIVOS.md`.

### Añadido
- Teléfonos institucionales, fase 4: inventario de aplicaciones con reglas (lista de bloqueo, instaladores de confianza, permisos de riesgo) y aviso amable para desinstalar; en control completo, desinstalación o bloqueo a distancia. Reasignación de equipos con historial de custodia (jefe → subordinado → técnico) y respaldo de cierre. Destino del respaldo configurable por equipo (carpeta en el almacén) y usuario del teléfono.
- Teléfonos institucionales, fase 3: respaldos incrementales por contenido (SHA-256), subida reanudable por trozos, cifrado AES-256-GCM en reposo, cuota por equipo, retención de instantáneas, respaldo de cierre y restauración en otro equipo con autorización temporal y auditada. El panel solo ve totales, nunca contenido.
- Teléfonos institucionales, fase 2: ubicación periódica (solo con política firmada o equipo perdido), bajo demanda e historial con mapa; modo perdido con bloqueo, alarma y borrado remoto; avistamientos por Bluetooth desde otros teléfonos de la organización; cada consulta y comando con motivo y auditoría.
- Teléfonos institucionales, fase 1: API `/api/dispositivos/*` (enrolamiento con código, latidos, mensajes urgentes con acuse, eventos de seguridad) y pantalla «Teléfonos institucionales» en el panel (inventario, custodio, centro de costo, depreciación, códigos de enrolamiento). Ver `docs/DISPOSITIVOS.md`.

### Corregido
- La interfaz ya no se rompe («Algo salió mal») donde no existe `window.Notification` (WebView de Android, Safari de iPhone fuera de la PWA): los usos pasan por `lib/notificacionSegura.ts`. (AM-10)

### Añadido
- Vuelve el botón de descarga de la app Android, ahora apuntando a `/webmail/descargas/` real (cerrado #16): en el menú del perfil y en Configuración (sección «App para Android» con los pasos), solo con sesión iniciada y oculto dentro de la propia app. (AM-11)
- Configuración → Configurar mi correo: botón «Descargar app para Android», visible solo si el servidor publica `/webmail/descargas/maquita-mail.json`; muestra versión y tamaño. (AM-11)

### Seguridad
- Contraseñas de aplicación opcionales: la política `contrasenas_aplicacion_obligatorias` queda en `false` (decisión documentada en `docs/REVISIONES-DE-SEGURIDAD.md`); la contraseña principal vale en IMAP/SMTP desde cualquier IP. En el cortafuegos de referencia, 465/587 se aceptan desde cualquier IP permitida por país, no solo desde la LAN.

## [1.7.23] - 2026-09-17

### Seguridad
- Chat: el servidor solo acepta GIF de la galería local (PR #158); los portales por empresa quedan en los orígenes permitidos del chat (configuración).
- IA: el contexto de correos y de seguridad se entrega al modelo como datos delimitados, no como instrucciones (PR #159).
- Panel: la notificación de cambio de titular se construye con `EmailMessage` y sin caracteres de control en nombre, cargo y teléfono; el destinatario se pasa a `sendmail` como argumento. Cierra una inyección de cabeceras detectada en la revisión Qwen (ronda 3). (PR #157)
- Revisión Qwen (ronda 2): Contactos por URL solo crea con `nuevo=1` y valida/acota los parámetros; las preferencias de la persona en el navegador se borran al cerrar sesión; documentadas las decisiones sobre el milter DLP (fail-open y exentos). (PR #156)

## [1.7.22] - 2026-09-17

### Seguridad
- Revisión externa (Qwen) sobre v1.7.21: límite de 15 MB y lectura por trozos en la transcripción de audio; extensiones bloqueadas comparadas tras normalizar Unicode y quitar caracteres invisibles; IP de auditoría validada. (PR #154)
- Nuevo `docs/REVISIONES-DE-SEGURIDAD.md`: decisiones de diseño que no son hallazgos (roles globales del panel, última extensión, antimalware fail-open, borradores por sesión propia, X-Real-IP fijada por nginx, buzón virtual por usuario) y registro de hallazgos ya corregidos, para que futuras revisiones no los repitan.

## [1.7.20] - 2026-09-10

Los dos hallazgos que confirmamos de la primera auditoría externa sobre la 1.7.19. **Ninguno de
los dos se arregló como proponía el informe**, y merece la pena contar por qué.

### Seguridad

- **La llave del caché local no se olvidaba al cerrar sesión.** `olvidarLlave()` existía y no se
  llamaba desde ningún sitio, así que tras cerrar sesión la llave y los correos guardados para
  leer sin conexión seguían en el navegador: en un equipo compartido, la persona siguiente los
  hereda.

  El arreglo propuesto —llamar a `olvidarLlave()` en el cierre de sesión, sin más— habría causado
  un fallo peor que el que evita: **la cola de salida se cifra con esa misma llave**. Cerrar
  sesión con correos pendientes los habría dejado ilegibles para siempre; es el fallo del correo
  que se perdía, reintroducido por otra puerta. Ahora la llave se olvida **solo si no queda nada
  pendiente**; si lo hay, se conserva y se explica por qué. Perder un correo ya escrito es peor
  que dejar un caché cifrado en un equipo compartido.

- **Buscar dentro del texto podía usarse para agotar el servidor.** Es la operación más cara que
  existe aquí —hay que abrir y descifrar los mensajes uno a uno— y caía en el tramo genérico de
  lectura del limitador: **300 peticiones por minuto**, un número pensado para peticiones de
  milisegundos.

  Además, y esto no lo vio la auditoría: **el acotado a tres meses lo ponía solo la interfaz**. El
  servidor aceptaba la búsqueda en el cuerpo sobre el buzón entero, así que bastaba con no pasar
  por el panel.

  Dos cambios: las búsquedas en el contenido tienen ahora **su propio contador** en el limitador
  que ya existía (`RATE_LIMIT_BUSQUEDA_CONTENIDO_PER_MIN`, por omisión 6 por minuto), y **el
  servidor acota por su cuenta** al último año si nadie acotó. La interfaz sigue poniendo tres
  meses; esto es la red de debajo.

  Comprobado en la instalación viva: corta en la séptima petición del minuto, y **una búsqueda
  normal sigue respondiendo** con el límite ya disparado — la protección no deja a nadie sin
  buscar.

### Nota sobre el informe de auditoría

De los tres hallazgos entregados, dos eran correctos y uno tenía la premisa equivocada: afirmaba
que no existía limitación de tasa cuando el limitador lleva tiempo en el código. Se anota porque
explica una regla de trabajo: **un informe externo se verifica línea a línea antes de tocar
nada**. En este caso, aplicar el parche recomendado tal cual habría hecho perder correos.

## [1.7.19] - 2026-09-09

Versión de un solo cambio, publicada horas después de la 1.7.18 porque el fallo salió al preparar
el material para una auditoría externa y no tenía sentido esperar.

### Seguridad

- **Lo que se escribe en el buscador entraba sin escapar en la consulta IMAP.** Los valores se
  metían entre comillas por concatenación (`f'FROM "{text}"'`), así que una comilla del usuario
  cerraba la cadena antes de tiempo y lo que venía detrás lo leía el servidor de correo **como
  criterio de búsqueda**:

  ```
  dominio:x" ALL "     ->     FROM "@x" ALL "
  ```

  Ese `ALL` hace que la búsqueda devuelva **el buzón entero** en vez de lo que se pidió.

  **Alcance real, sin inflarlo**: no da acceso a nada ajeno. La sesión IMAP es de la propia
  persona y solo ve su buzón. Lo que hace es devolver resultados que no son los pedidos y, según
  la comilla, romper la consulta con un error de sintaxis. Un salto de línea no cuela, porque la
  consulta se parte por espacios antes de llegar ahí — pero no conviene depender de ese accidente.

  Es deuda **heredada**, no introducida en 1.7.18: el patrón ya estaba. Pero los operadores nuevos
  de esa versión (`dominio:`, `de-dominio:`, `entre:`) lo repetían, así que se cierra ahora.

  Se añade `_entrecomillar()`, que escapa la barra invertida y la comilla como manda el RFC 3501 y
  quita los caracteres de control —que en una búsqueda no pintan nada y son justo los que separan
  órdenes en el protocolo—. Aplicado en los nueve sitios donde un valor del usuario entra en la
  consulta. Cinco pruebas nuevas, incluida la de que **las búsquedas normales no cambian**.

### Nota

Quien tenga la 1.7.18 puesta debería actualizar. No hace falta migración ni ningún paso manual:
basta con traer el código y publicar.

## [1.7.18] - 2026-09-09

Los seis hallazgos que mandó el equipo replica sobre el redactor, y **buscar un correo deja de
tardar minuto y medio**. Los cinco primeros hallazgos resultaron peores de lo reportado al
reproducirlos con navegador: no se dio ninguno por bueno leyendo el código.

### Corregido

- **Un correo mal escrito salía igualmente.** Con el campo «Para» vacío sí avisaba, pero al
  escribir algo que no es una dirección no aparecía ningún aviso y **arrancaba la cuenta atrás de
  envío**: el correo se daba por enviado hacia algo que no existe. Se comprobaba solo que la lista
  de destinatarios no estuviera vacía, nunca el formato. Ahora se valida en los tres caminos de
  salida —cifrado, normal (con Cc y Cco) y programado— y el aviso **nombra la dirección que
  falla**. La comprobación es a propósito mínima —algo, arroba, dominio con punto, admitiendo
  «Nombre &lt;a@b.c&gt;»—: validar direcciones a la perfección solo lo sabe hacer el servidor de
  destino.
- **Escape se llevaba por delante lo escrito.** La ventana se cerraba, no avisaba de nada y la
  carpeta Borradores quedaba vacía **en el servidor**; en el registro no había ni una petición de
  guardado. Había dos manejadores de Escape: el del redactor guarda el borrador y avisa, pero el
  atajo global llamaba a `closeCompose` directamente y se le adelantaba. El atajo global ya no
  toca las ventanas de redacción; las minimizadas tampoco, porque su redactor ni siquiera está
  montado para poder guardar.
- **La lista de sugerencias tapaba el Asunto y se quedaba con sus clics.** Con dos letras salían
  diez sugerencias en un panel de 360 px sobre el Asunto y medio cuerpo: quien pulsaba donde veía
  el Asunto **añadía un destinatario que nadie pidió**, y en un cliente de correo eso puede acabar
  en un mensaje enviado a quien no era. Ahora la lista reserva su hueco en vez de flotar —el
  Asunto baja y se sigue pudiendo pulsar— y muestra cinco filas.
- **El cuerpo de todos los mensajes empezaba con un salto de línea sobrante.** El editor se
  inicializaba con `<p><br></p>`; ese `<br>` no es el hueco que se dibuja cuando está vacío, es un
  nodo de verdad, y el texto se escribía detrás. Confirmado leyendo del buzón un correo ya
  enviado.
- **La cabecera mostraba un nombre fijo** aunque la instalación tuviera otro configurado. El
  servidor ya sirve `app_name` en `/api/branding` y el backend lo usa en los correos automáticos;
  la barra superior lo llevaba escrito a mano. Se añade `lib/marca.ts`, que lo pide una vez y lo
  reparte, con un valor de reserva para que la cabecera nunca aparezca vacía.
- **El selector de sensibilidad mostraba códigos** (`Sensibilidad\u2026`, `P\u00fablica`) en vez
  de texto: dentro de JSX esos escapes no son escapes. Se había corregido antes, pero **el arreglo
  se quedó en una rama que nunca se fusionó** y en producción seguía viéndose.
- Dos fallos que se tragaban en silencio en los atajos de teclado: al abrir un mensaje y al actuar
  sobre varios correos a la vez. Ahora se dicen.

### Rendimiento

- **Buscar un correo pasa de 92.800 ms a 86 ms.** Medido en un buzón de 20 GB y 10.626 mensajes.
  La causa no eran los índices: el buscador metía el **cuerpo** del mensaje en toda búsqueda
  (`OR OR FROM SUBJECT BODY`), y el cuerpo obliga a abrir y descifrar los mensajes uno a uno,
  porque los buzones van cifrados. Se estaba pidiendo lo más caro sin que nadie lo pidiera.
  El texto suelto busca ahora en remitente, destinatario y asunto, que es donde está casi siempre
  lo que uno recuerda de un correo.
- **Buscar dentro del texto sigue disponible, pero se pide**, y si no se elige fecha se acota a los
  últimos tres meses. Lo que cuesta no es el cuerpo, es cuántos mensajes hay que descifrar: el
  buzón entero son 17-98 s, tres meses 4,5 s, un mes 1,4 s, una semana 0,4 s.

### Añadido

- **Búsqueda avanzada.** Operadores nuevos, todos de cabecera y por tanto instantáneos:
  `dominio:` (de o para ese dominio, 60 ms), `de-dominio:` (solo remitentes, 58 ms),
  `entre:2026-01-01,2026-03-31` (rango de una vez, 67 ms) y los atajos `hoy`, `ayer`, `semana`,
  `mes`, `trimestre`, `año`. Y un panel con todo eso en campos, para quien no quiera aprenderse
  los operadores: de, para, asunto, palabras, dominio, rango con calendario, con adjuntos, sin
  leer, marcados y tamaño mínimo.
- **Contraseñas cuyo prefijo miente sobre su contenido: detectadas, impedidas y vigiladas.** Nace
  de un aviso del equipo replica: una cuenta suya tenía guardado `{SHA512-CRYPT}` seguido de 76
  caracteres **sin un solo `$`** — la etiqueta decía crypt y el cuerpo no lo era. Dovecot, al no
  encontrar el `$` que marca el esquema, cae al más viejo que encaja con esos caracteres
  (DES-CRYPT) y lo rechaza por débil: `Weak password scheme 'DES-CRYPT' used and refused`. Login
  imposible y, para quien administra, **silencioso**: en el panel el buzón se ve normal. Esa
  persona **estuvo un mes sin poder entrar**, y el caso se encontró de casualidad mirando el
  registro. Tres piezas, porque una sola no basta:
  - `deploy/tools/verificar-hashes.py` **lo detecta**: comprueba que la forma de cada valor case
    con lo que su prefijo promete. No descifra nada, no imprime hashes y no toca la base; sale con
    código 1 si encuentra algo.
  - La migración `2026-09-09-mailbox-prefijo-coherente.sql` **impide que vuelva a entrar** uno
    malo. Es a propósito una lista negra, no blanca: solo prohíbe lo que sabemos imposible y deja
    pasar los esquemas que no conoce, porque una lista cerrada impediría dar de alta un buzón el
    día que se use un esquema nuevo. Entra como `NOT VALID` y solo valida lo ya guardado si está
    limpio: en una instalación con deuda antigua **avisa con el número exacto y no aborta el
    despliegue**.
  - El validador de despliegue **lo pregunta en cada actualización**, junto con el estado de la
    restricción y los rechazos por esquema débil de los últimos siete días. Lo pidió el equipo
    replica con una frase que lo justifica sola: «un validador que lo hubiera cantado nos habría
    ahorrado el mes que esa persona estuvo fuera».

  Lo que ninguna de las tres ve: un hash **sin prefijo**, indistinguible del de un esquema
  desconocido. Ahí solo ayuda el verificador, que sí conoce el `default_password_scheme` del
  servidor.
- Tres recorridos de navegador nuevos: destinatarios inválidos, la búsqueda con su rango de
  fechas, y sus tiempos.
- Veintisiete pruebas nuevas: trece del parser de búsqueda y catorce del verificador de
  contraseñas, en dos sitios que no tenían ninguna. La primera del verificador reproduce el caso
  reportado exactamente, porque uno que no puede fallar no vale nada.

### Notas para quien actualice

- **El rango de fechas se escribe con coma** (`entre:2026-01-01,2026-03-31`), no con dos puntos
  seguidos. Un proxy con la defensa habitual contra *path traversal* bloquea cualquier `..` en la
  URL y la búsqueda devuelve 403 sin llegar siquiera al correo. Si se añaden más operadores con
  caracteres poco corrientes, tenerlo presente.
- **El texto suelto ya no busca dentro del cuerpo.** Es el cambio con más posibilidades de
  extrañar: alguien puede buscar una palabra que estaba solo en el cuerpo y no encontrarla. La
  opción está en el panel, avisando de lo que tarda y por qué.
- **Sobre activar el índice de texto completo de Dovecot**: no es tan buena idea como parece si
  los buzones van cifrados por usuario. El indexador no tiene la clave, así que no puede indexar
  en segundo plano; con el indexado activo cada eliminar o mover un correo pasa a tardar 3-5 s; y
  el índice deja el texto de los mensajes legible en disco, que es justo lo que el cifrado evita.
  Acotar por fecha antes de entrar en el cuerpo da el mismo resultado práctico sin ninguna de esas
  tres cosas.

## [1.7.17] - 2026-09-09

Día de recorrer el producto como lo usa una persona. De ahí salieron dos cosas que llevaban
tiempo pasando desapercibidas: **un correo podía perderse sin que nadie se enterara** y **el
asunto se reescribía después de firmar**, rompiendo la firma DKIM.

### Seguridad

- **El asunto dejaba de coincidir con lo firmado.** El mensaje pasaba DOS veces por rspamd: en la
  primera, autenticado, se firmaba con DKIM y la regla de salida evitaba el reescrito; tras el
  filtro propio se reinyectaba por `127.0.0.1:10025` y, en esa segunda pasada —donde ya no consta
  como autenticado—, se le añadía `*** SPAM ***` al asunto. La firma quedaba rota **después** de
  emitirse, y con DMARC `p=reject` en uno de los dominios eso puede acabar en rechazo. La
  reinyección ya no vuelve a pasar por los milters (`no_milters`): cada mensaje se analiza una
  vez y lo que se firma es lo que sale. Lo midió el equipo replica sobre el mensaje recibido:
  tal cual la firma falla; quitando el prefijo, verifica.

### Corregido

- **Un correo podía perderse al cerrar la pestaña.** Durante los cinco segundos de «Deshacer», el
  correo vivía solo en memoria del navegador: quien cerraba en ese rato lo perdía **sin aviso**,
  y para esa persona estaba enviado. Ahora entra en la cola de salida como «retenido» y sale al
  volver a abrir el correo. Si no se puede sacar de la cola, no se envía a mano: lo entrega la
  cola una sola vez, porque mandar dos veces es peor que no mandar.
- **La tabla `security_config` no la creaba ninguna migración.** Existía solo donde alguien la
  había hecho a mano; en una instalación desde cero el milter caía al fail-safe en bucle y la
  pantalla de políticas del panel no podía funcionar. Aviso del equipo replica, que lo vio en su
  producción y en una instalación limpia.
- **Archivos decía «esta carpeta está vacía» cuando el servidor negaba el acceso** (403):
  invitaba a subir ficheros a una carpeta que esa persona no puede ni ver. Ahora dice que no hay
  acceso y a quién escribir.
- **El redactor enseñaba código**: se leía `Sensibilidad…` y `Pública` tal cual en el
  desplegable de sensibilidad. En JSX un escape dentro de una cadena se interpreta; como texto
  suelto entre etiquetas, no.
- **El diálogo de evento del calendario mostraba un instante los datos del evento anterior**:
  se reiniciaba con veintinueve `setState` en un efecto. Ahora se monta de cero.
- **Peticiones que no se cancelaban** en Contactos y en Cumplimiento: al cerrar el panel o
  cambiar de contacto, la respuesta llegaba igual y escribía en algo que ya nadie miraba.
- **Once errores capturados como `any`** en administración: si lo que llegaba no era un `Error`,
  la persona veía literalmente «Error: undefined».
- **La cuenta atrás de «Enviando en 5s…» se quedaba clavada** en 5s los cinco segundos, así que
  el correo salía sin previo aviso y no se sabía cuánto quedaba para arrepentirse.
- **«Archivos» abría un error en crudo**: la ruta llevaba barra final y ninguna del Almacén la
  atendía. Corregido en el enlace y en el servidor, que ahora atiende también la barra final para
  que un marcador guardado no dé error.
- **Un correo que ya no está lo dice**: al pulsar una fila cuyo mensaje se archivó o borró desde
  otra pantalla, el clic no producía **nada**. Ahora se explica y se refresca la lista.
- **La migración del chat dice por qué falla cuando la tabla es de otro rol**, en vez de cortar
  con «must be owner of table usuarios» sin decir de quién es ni con qué rol se entra.
- **Cuarenta textos sin tilde** a la vista, en Contactos, Calendario, Tareas, Cumplimiento,
  Cortafuegos, Firmas y el redactor.
- **Un botón sin nombre** —ni texto, ni título, ni etiqueta— pegado al de «Enviar».

### Añadido

- **En las llamadas del chat: elegir micrófono, altavoz y cámara**, con una barra que se mueve al
  hablar para probar el micro *antes* de que alguien esté esperando al otro lado. Lo elegido se
  recuerda; funciona mientras timbra y en mitad de la llamada. El altavoz solo se ofrece si el
  navegador sabe cambiarlo.
- **Aviso de cómo va la conexión**, con barras de señal por participante y un mensaje que
  **nombra de quién es el problema**, más el aviso de reconexión —que evita que alguien cuelgue
  creyendo que se cortó—. La calidad adaptativa ya funcionaba; lo que faltaba era contarla.
- **«Agregar participante»**: suma a alguien pasando la llamada a conferencia. No se mete a un
  tercero en la sala de dos, que es lo que impide colarse en una llamada ajena.
- **La cámara se enciende al abrir la llamada**, no al aceptarla: uno se ve mientras timbra y se
  entera antes si tiene los permisos bloqueados.

### Pruebas

- **Tres tandas de recorridos** en `pruebas-navegador/` (`RECORRIDOS.md` las explica):
  `exploracion/` para buscar fallos —con la frontera de lo que **no** se pulsa escrita aparte—,
  `detallada/` para comprobar lo que usa una persona, y `ciclo-correo/`, que **envía correo de
  verdad** y se comprueba contra el registro del servidor, no contra la pantalla.
- **Una prueba fallaba según la hora**: `test_revocar_exige_secreto_y_tiene_limite` exigía
  exactamente sesenta peticiones permitidas por minuto y, si la tanda cruzaba el cambio de
  minuto, pasaban sesenta y dos. Ahora se congela el reloj; verificada lanzándola en el segundo 58.
- **El ruido conocido de las pruebas de navegador, en una sola lista y con frontera fija.** Con
  el chat en otra máquina, dos peticiones de diseño hacían fallar dos de tres recorridos. Se
  apartan esas y nada más, cada una con su ruta y su motivo, y lo apartado sale por pantalla. El
  404 de arranque **solo se perdona una vez**: repetido vuelve a ser fallo.
- **`PRUEBAS_TLS_LAXA=1` cubre también el *service worker***, cuyo fetch tumbaba el recorrido de
  entrada con certificado autofirmado pese a la variable.

### Interno

- Limpieza de deuda en veinte ficheros del frontend, obligada por tocarlos: datos del formulario
  de contactos a su propio módulo, cargas cancelables, una referencia que se escribía durante el
  render, y once `catch {}` vacíos que ahora dicen qué se tragan.

## [1.7.16] - 2026-09-08

### Seguridad

- **El directorio del chat se casa por CORREO, nunca por posicion.** El guion que lo puebla
  numeraba con `row_number() ORDER BY username`: dar de alta un buzon que ordenaba primero
  desplazaba todos los identificadores y, con el `ON CONFLICT (id)`, las conversaciones y los
  mensajes de una persona quedaban atribuidos a OTRA. Lo reprodujo el equipo replica dando un
  alta. Ahora quien ya esta conserva su identificador, quien es nuevo recibe el siguiente libre
  y el guion se puede repetir sin cambiar nada (antes reventaba con un directorio ya poblado).
- **El rechazo con la base caida deja de acusar de un bloqueo inexistente.** La comprobacion de
  bloqueo devolvia «bloqueado» cuando no podia consultar; ahora avisa aparte y la persona lee
  que no se pudo comprobar, con la marca de reintentable. Rechazar se sigue haciendo igual.
- **El REST de crear conversacion ya no filtra el error de la base al cliente**: devolvia 500
  con el mensaje de psycopg2 en el JSON (nombres de tablas y de conexion). Ahora 503 con un
  texto para la persona; el detalle solo al registro.

### Corregido

- **Una instalacion desde cero nacia con el chat roto**: el codigo lee
  `chat_participants.cleared_at` y esa columna no estaba en el modelo, asi que no la creaba
  nadie; el fallo se tragaba con un `except` y dejaba la transaccion envenenada, de modo que la
  consulta siguiente respondia 500. Tres arreglos: la columna en el modelo, la migracion que
  ahora **anade columnas ademas de tablas** (solo anade; nunca borra ni cambia tipos) y el
  `except` que deshace la transaccion y avisa una vez.
- **Cerrar todas las sesiones dejaba a la persona 24 horas sin chat**, tambien las nuevas.
  Ahora se cierra lo que esta abierto en ese momento y se puede volver a entrar en el acto.
- **El contador del chat pedia cada 15 segundos a un sitio que no responde**: con el chat en su
  propia maquina, `/api/chat/conversations` daba 404 en el origen del correo, para siempre. Con
  el chat aparte, el contador se apaga y la cuenta la lleva su propia ventana.
- **El candado del contrato necesitaba una dependencia no declarada** (`websocket-client`).
- **Las pruebas de navegador escondian justo esos 404**: el filtro de «ruido conocido» apartaba
  TODO lo del chat. Ahora solo aparta el 401 de una cuenta sin identidad en el chat.
- **Las pruebas de navegador no se podian correr con certificado propio**: `PRUEBAS_TLS_LAXA=1`.

### Cambiado

- **La guia de actualizacion publicaba el frontend a medias**: mandaba construir pero no copiar,
  y nginx sirve `www/`, no `frontend/dist`. Ahora usa `deploy-webmail.sh --solo-frontend`.
- **Guia del chat**: que significa cerrar «todas» las sesiones, y como ejecutar el candado del
  contrato (dependencia y `CHAT_CORS_ORIGENES`).

## [1.7.15] - 2026-09-08

### Corregido

- **Revocar «todas las sesiones» no revocaba nada** (instalacion limpia de Andes). El cuerpo que
  documenta la guia, `{"user": ..., "sid": "*"}`, respondia 200 y dejaba la sesion viva: al no
  venir `av` se anotaba la generacion 0 y ninguna sesion es anterior a 0. Creerse protegido sin
  estarlo es lo peor que puede pasar en seguridad. Ahora `"*"` sin `av` revoca todo lo abierto;
  con `av` numerico se conserva el corte fino.
- **El chat escuchaba en todas las interfaces.** La guia prometia que el puerto no responde desde
  otra maquina y si respondia: era el unico puerto expuesto de su instalacion limpia. Ahora
  escucha solo en loopback salvo que se indique `CHAT_BIND`, y la guia explica como acotarlo
  cuando el proxy vive en otra maquina.
- **La burbuja del correo se escondia con el chat en otro origen.** Comprobaba la disponibilidad
  contra su propio origen, recibia 404 y se ocultaba con el chat vivo, dejando dos 404 por carga
  en la consola. Si el correo ya conoce el origen del chat, no sondea nada.
- **`sincronizar_usuarios.py` no servia apuntando a la base del correo**: pedia columnas que esa
  base no tiene, asi que nadie sabia como meter las cuentas en el chat. Ahora mira el esquema y
  usa `usuarios` o `mailbox` segun lo que encuentre.
- **El instalador del chat aceptaba la configuracion de ejemplo**: los marcadores pasaban el
  filtro de «minimos» y el servicio quedaba habilitado contra una base inexistente. Ahora los
  rechaza y comprueba que las dos bases responden, que las tablas del chat existen y cuanta
  gente hay en el directorio.
- **Instalador del correo**: el resumen decia «Backend /api/health: sin respuesta» cuando solo
  tardaba mas que la espera del guion; ahora reintenta. Y el vigilante del registro del correo
  deja de repetir cada cinco segundos que no encuentra `/var/log/mail.log` en sistemas sin
  rsyslog: lo dice una vez, con la solucion.

### Cambiado

- **Guias de instalacion** (correo y chat), con lo que faltaba para que una maquina nueva llegue
  a chat operativo: crear la base ademas de las tablas, poblar el directorio, el cableado del
  correo con el chat (`CHAT_SSO_SECRET`, `NOTIF_SECRET`, `embed_url`), el requisito de confianza
  TLS entre ambos (o la alternativa por loopback) y por que sin el todas las sesiones mueren a
  los 300 segundos, el cuerpo correcto de la revocacion, el cortafuegos del puerto del chat, la
  nota del preseed de Postfix, la comprobacion del paso 5 con el nombre del dominio y el registro
  del correo en sistemas sin rsyslog. La guia del chat deja de fijar una etiqueta vieja a mano.

## [1.7.14] - 2026-09-08

### Seguridad

- **N-31: `/api/ai/health` publicaba el mapa interno de la IA.** Sin sesion devolvia los
  servidores de IA con sus DIRECCIONES INTERNAS y puertos, el inventario de modelos de cada uno,
  el modelo por omision, sus roles y cuales estaban caidos. Ahora sin sesion responde solo
  `{"status": ...}`; con sesion, proveedor y modelo; el detalle completo queda para
  administradores. Encontrado revisando la superficie con el navegador: se listaron las rutas
  reales de cada servicio y se probo cada GET sin sesion.
- **N-32: los nombres de autoconfiguracion no forzaban HTTPS.** `autodiscover.<dominio>` y
  `autoconfig.<dominio>` servian sin `Strict-Transport-Security`, y por ahi viaja la direccion de
  correo de quien configura su cliente. Se anaden esa cabecera, `X-Content-Type-Options` y
  `Referrer-Policy` en los bloques que atienden esos nombres.

Revision completa de superficie (08/09/2026), leyendo la tabla de rutas de cada servicio y
probando cada GET sin sesion: correo 226 rutas GET, 143 cerradas, 12 publicas (todas de
proposito publico salvo la corregida); panel 121 GET, 90 cerradas, 2 publicas; chat 61 GET,
39 cerradas, 1 publica; Almacen 54 GET, 35 cerradas, 1 publica. Sin documentacion de API
expuesta, sin listados de directorio, sin mapas de codigo fuente y con los puertos internos
cerrados a la red.

## [1.7.13] - 2026-09-08

### Corregido

- **El chat funciona sin nomina** (aviso de Andes). Mirar una conversacion daba 500 en un
  esquema sin `trabajadores` ni `usuarios.trabajador_id`: las consultas cruzaban con nomina solo
  para una foto de respaldo. Ahora se comprueba una vez si ese cruce existe y se elige la
  consulta que el esquema admite; sin nomina se pierde esa foto y nada mas. Corregido en la
  lista de mensajes (el reportado) y en la de conversaciones, que tenia el mismo cruce.
- **El rechazo al empezar una conversacion cuenta el motivo real** (aviso de Andes). Con la base
  sin responder se contestaba «No puedes chatear con esta persona»: rechazar es correcto (fallo
  cerrado) pero el texto acusaba de un bloqueo inexistente. Ahora cada motivo tiene su mensaje,
  el que no se pudo comprobar se registra como error nuestro y se marca `reintentable`.
- **`/healthz` distingue «el proceso vive» de «puede tocar su base»** (aviso de Andes, les paso
  de verdad). Responde 503 con `base: sin_tablas` mientras falten las tablas del chat, y con
  `base: sin_conexion` si no llega a la base; 200 solo cuando esta utilizable.
- **El boton del chat deja de pedir antes de saber si hay chat** y de insistir cuando la cuenta
  no esta en el directorio del chat: tras tres vueltas con 401 se detiene, como ya hacia con el
  404. Quita las cuatro peticiones fallidas por carga que veiamos en las pruebas con navegador.

### Cambiado

- **El candado T-47 se puede correr en cualquier instalacion** (aviso de Andes): direccion,
  conversacion y cuentas salen de `HUMO_BASE`, `HUMO_DESTINO`, `HUMO_REMITENTE` y
  `HUMO_CONVERSACION`, y si falta algo lo explica en una linea.
- **Guia de instalacion del chat**: el paso 2 crea las tablas con `migrar_chat.py`, se explica
  que aplica al modo integrado y que al separado (los secretos no son iguales en los dos), como
  se silencia una conversacion y que `silencioso` solo llega cuando hay «no molestar».

### Anadido

- **Pruebas con navegador de verdad** (`pruebas-navegador/`, Playwright + Chromium): recorridos
  de persona sobre una instalacion real, con todo parametrizado por variables de entorno para
  que cualquiera las corra contra la suya. Cinco pruebas: la pantalla de entrada carga limpia,
  la bandeja trae sus carpetas, el redactor se abre y acepta un destinatario, usar el correo no
  deja peticiones con error, y el Drive acepta la sesion del correo. Encontraron dos cosas el
  primer dia: el Drive rechazando TODAS las sesiones del correo (el servicio llevaba en memoria
  un secreto anterior a la rotacion del 03/09, corregido) y cuatro peticiones 401 al chat en
  cada carga cuando el buzon no esta en el directorio del chat.

### Cambiado

- **Nombres muertos de Nextcloud, retirados** (aviso de Andes tras su barrido). El valor por
  omision de `onlyoffice_url` nombraba a Nextcloud, cuando OnlyOffice no depende de el; se
  cambia por uno neutro. Se limpian los comentarios y docstrings que aun lo nombraban en el
  panel, el cifrado y los adjuntos grandes. Los dos del redactor se quedan por ahora: la
  revision de estilo mira el fichero entero al tocarlo y esos dos componentes arrastran
  decenas de avisos previos; se corregiran cuando se toquen de verdad. Y se retiran tres utilidades para
  migrar DESDE Nextcloud (`drive-maquita/servicio/migrar_*.py`) que ya no tienen origen del que
  migrar y a las que no llama nadie. NO se toca el explorador del Almacen, que vive bajo
  `nextcloud/` por historia y es el producto, ni la tabla `nextcloud_accounts`, vacia y
  conservada por compatibilidad.

## [1.7.12] - 2026-09-08

### Corregido

- **El candado de notificaciones (T-47) daba rojo sin haber nada roto.** Fabricaba vales sin
  `sid` ni `av`, que la regla de sesion del chat exige desde F-03, asi que el socket se
  rechazaba con «sesion central no valida» y parecia incumplido el contrato de la aplicacion de
  escritorio. Ahora el vale de la prueba los lleva, como el real del correo. Ejecutado contra
  produccion: las dos conexiones (navegador y aplicacion) reciben el aviso.

### Cambiado

- **Un solo canal de aviso: `notificacion` (contrato T-47).** En 1.7.11 se anadio `aviso_chat`
  creyendo que el servidor solo avisaba dentro de la conversacion abierta. No era asi: el
  servidor ya emitia `notificacion` a la sala personal de cada destinatario en los DOS caminos
  de envio, con titulo, texto, enlace, avatar y la marca `silencioso` de «no molestar». Lo que
  fallaba era el cliente, que escuchaba `notification`, en ingles, que no existe. Se retira
  `aviso_chat` (no llego a tener clientes) y las piezas web escuchan el evento del contrato,
  el mismo que usa la aplicacion de escritorio. Ademas, ahora respetan «no molestar»: el aviso
  llega marcado y no suena.

## [1.7.11] - 2026-09-08

### Añadido

- **El servicio de chat ya se puede instalar desde el repositorio.** Hasta ahora estaba el
  código, pero no lo necesario para levantarlo en su propia máquina: iba a mano. Se añaden la
  unidad de systemd, el ejemplo de configuración con todas las variables explicadas, las dos
  formas de publicarlo en nginx (origen propio para el cliente de escritorio, y bloques para
  empotrarlo en otra aplicación, con la puerta `/chat/entrar`), un instalador guiado que se
  planta si falta configuración, y `docs/CHAT-INSTALACION.md` paso a paso con sus casos
  negativos.

### Corregido

- **N-29, se perdia el PRIMER mensaje de cada conversacion nueva.** Al escribir a alguien por
  primera vez, la interfaz crea la conversacion y envia en el acto; la comprobacion de acceso
  preguntaba al servicio, que todavia no veia esa conversacion, y el envio se rechazaba con
  «No tienes acceso a esta conversacion». Quedaba una conversacion vacia y el mensaje no
  llegaba a nadie. Ahora, si el servicio no la ve, se confirma contra la tabla de participantes,
  que es la autoridad: la regla no se relaja (quien no participa sigue sin poder escribir) y el
  primer mensaje sale.

### Corregido

- **N-28, el aviso solo llegaba a quien ya tenia la conversacion abierta.** Un mensaje nuevo se
  emitia unicamente a la sala de la conversacion, asi que sonaba entre dos ventanas con el chat
  desplegado y no sonaba nada al escribir de una seccion a otra. Ahora se emite ademas
  `aviso_chat` a la sala personal de cada participante, a la que toda ventana suya se une al
  conectarse: suena estes donde estes. Respeta a quien silencio la conversacion y a quien ya
  no participa, nunca avisa a quien escribe, y si la consulta falla el mensaje se entrega igual.

### Corregido

- **N-25, la lista de personas del chat devolvía el id equivocado y salía siempre vacía.**
  `GET /api/chat/trabajadores/activos` filtraba por `estado igual a ACTIVO` y en nómina el valor
  está escrito `Activo`: devolvía cero filas, así que en la sección de archivos no aparecía
  ningún contacto. El fallo de fondo era peor y lo tapaba ese cero: devolvía el **id de nómina**
  como si fuera el de la cuenta del chat, y no coinciden (en la comprobación, 29 de 30 personas
  tenían distinto). Con la lista llena se habría abierto la conversación de otra persona.
  Ahora el estado se compara normalizado y cada ficha de nómina se traduce a su cuenta por el
  correo (con los dominios institucionales equivalentes) en una sola consulta; quien no tiene
  cuenta no aparece, uno mismo tampoco, y la presencia se consulta con los id de cuenta.
  La parte razonable queda aislada en `interfaces/api/directorio_nomina.py`, con pruebas.

### Añadido

- **El chat se atiende desde el Drive**. La sección de archivos comparte dominio con el resto,
  así que el botón flotante abre EL MISMO chat, con la misma sesión y las mismas conversaciones.
  El botón que había solo aparecía si el chat respondía, y en el Drive nunca había sesión del
  chat, de modo que no aparecía nunca: ahora el módulo `chat-flotante.js` consigue la sesión por
  la puerta dedicada, muestra el contador de mensajes sin leer, suena al llegar uno y, con
  permiso, saca el aviso del sistema. Si la instalación no tiene chat, no se dibuja nada.

### Corregido

- **N-26, el panel no podía ejecutar nada con privilegio**. El confinamiento del panel llevaba
  `NoNewPrivileges=yes` desde que corría como root, cuando era inocuo. Al pasar el panel a
  usuario propio con `sudo` acotado (fase 2 de A-15), ese ajuste dejó fuera de servicio todo lo
  privilegiado: crear un buzón, cambiar cuotas, reiniciar servicios o mirar la cola devolvían
  «Error interno del servidor» con el mensaje `sudo: the "no new privileges" flag is set`.
  Se retira ese ajuste del panel; el resto del confinamiento queda igual, y quien acota el
  privilegio sigue siendo el envoltorio `maquita-sudo` más el sudoers.

## [1.7.10] - 2026-09-08

### Seguridad

- **N-24, la puerta dedicada del chat admite a Raíces**. Raíces entraba al chat firmando su
  cookie con la clave MAESTRA del correo: quien pudiera leer su configuración podía fabricar
  sesiones del buzón, y cada rotación de esa clave dejaba el chat inservible desde Raíces
  (ocurrió el 03/09/2026). Ahora `/sso/entrar` acepta vales de emisores declarados
  (`correo` y `raices`) con el secreto DEDICADO. La sesión abierta por un emisor que no es el
  correo no se revalida contra el correo (no existe tal sesión): se rige por su propio tope
  absoluto (`CHAT_SESION_EXTERNA_MAX_SEG`, 12 h por omisión) y por la revocación empujada, y
  exige que el vale traiga su propio `sid` para poder revocarla. Las sesiones del correo
  mantienen la regla de F-03 sin cambios.

### Añadido

- **Outlook nuevo (y Outlook para móvil)**: excepción del filtro por país para los rangos que Microsoft
  publica para el tráfico de cliente POP3/IMAP4/SMTP. El Outlook nuevo no conecta desde el equipo del
  usuario: sincroniza a través de la nube de Microsoft, cuyas direcciones quedaban descartadas por el
  filtro (solo Ecuador), de modo que ni descubría la configuración ni podía sincronizar.
  `deploy/tools/ms-outlook-rangos.sh` mantiene el conjunto `nube_microsoft` al día (semanal).

### Cambiado

- **Panel, alta de buzón**: la dirección se compone de nombre de cuenta + dominio elegido entre los del servidor
  (lista con búsqueda al escribir); no se puede crear un buzón en un dominio que el servidor no administra.

### Retirado

- **Nextcloud (N-20)**: la integración completa. Webmail: ruta `/api/nextcloud/*` y botón «Guardar en Nube»
  (los adjuntos van al Almacén); panel: ruta `/api/nextcloud/*` y la sección «Nube (Nextcloud)» de la
  configuración de OnlyOffice; chat: variables `NEXTCLOUD_*`; `NC_*` fuera de la configuración del backend.
  La tabla `nextcloud_accounts` y las columnas `nc_*` de `office_config` se conservan vacías (limpieza opcional
  en UPGRADING).

### Cambiado

- OPERACION: con un proxy TLS delante, las comprobaciones por 443 se lanzan desde fuera de la VM (apunte de Andes).

## [1.7.9] - 2026-09-07

Versión de correcciones tras las pruebas de Andes sobre 1.7.8 y dos regresiones propias: el Drive
volvía al login con toda sesión del webmail desde 1.7.1 (N-17) y Radicale tenía dos árboles de
calendarios y acceso abierto (N-19). Trae además el editor OnlyOffice con sesión y CSP (N-5), el egreso
del backend en modo `drop` (F-05), autodiscover para todos los dominios (N-16), el Drive gestionado
desde el alta de buzón, el espacio del correo en el Drive y la guía 1.7.8 reescrita «a prueba de
estudiantes». Actualización: `UPGRADING.md`, «De 1.7.8 a 1.7.9» (un secreto nuevo para el canal
panel→Almacén; Radicale con `http_x_remote_user` y migración de prefijos si se usa Z-Push).

### Cambiado

- **Egreso del backend (F-05) en modo `drop`**: la política solo juzga conexiones nuevas de
  `www-data` (`ct state established,related accept`; en modo registro, 50.000 «denegados» eran
  respuestas HTTPS de nginx a clientes de la LAN) y descarta lo que no está en la lista blanca
  interna. Sección nueva en OPERACION.

### Corregido

- **Tercer informe de Andes**: el puente de Radicale ya no recuerda en caché una contraseña principal
  aceptada antes de activar la política (solo se recuerdan las de aplicación; activar la política corta en
  el acto); `tls-intermedio.conf` publicado en el repo y el vhost de autodiscover arranca con snakeoil si
  no hay certificado; `comprobar-autodiscover.py` funciona desde cualquier directorio; guía: contraseña
  de prueba para la comprobación, `NO_CONFIGURADA` válido, `sed` literal del autodiscover, caso negativo
  de la principal por el puente.
- **Segundo informe de Andes sobre `main`** (guía de actualización 1.7.8 seguida paso a paso): la sección
  se reescribe en orden de ejecución (checkout primero); Dovecot se **reinicia** (con `doveadm reload`
  quedaba aceptando cualquier login) y se comprueba con caso negativo; la migración de D-5 dice cómo
  correrla; las herramientas van con el venv del backend; la vigilancia horaria se instala al actualizar;
  el instalador de Z-Push no pide un `include` que el glob de `maquita-apps` ya cubre; Radicale con
  `http_x_remote_user` explicado (punto 2 → N-19).
- **Panel, alta de buzón**: desaparece el interruptor «Crear cuenta Nextcloud» (activo por defecto y apuntando a
  `nube.ejemplo.com`): Nextcloud ya no se usa, el Drive es el Almacén y se activa con la sesión del correo.
- **N-19 (Radicale)**: el webmail y Z-Push escribían en árboles distintos (parte local frente a correo
  completo): ahora el prefijo es el correo completo, con migración de una vez
  (`deploy/tools/radicale-migrar-prefijo.py`). Y `auth type = none` dejaba todas las colecciones
  abiertas a cualquier proceso local: Radicale vuelve a `http_x_remote_user` solo en 127.0.0.1 y Z-Push
  entra por un vhost de nginx con `auth_request` (`GET /api/auth/dav`: contraseña de aplicación o
  principal). La config de referencia `radicale.config` y las herramientas ya no se contradicen
  (informe de Andes, punto 2).
- **N-17 (regresión de F-01, 05/09)**: el Almacén/Drive validaba la sesión del webmail buscando
  `imap_pass:<usuario>` en Redis, pero desde F-01 el correo guarda `imap_pass:<usuario>:<sid>`: toda
  sesión del webmail recibía 302 al login en `/archivos-almacen`. Ahora comprueba la clave de la sesión
  exacta con el `sid` del token (y respeta la revocación por sesión). Prueba de contrato con
  `backend/app/auth/sesiones.py`.

### Añadido

- **Espacio del correo en el Drive y «Liberar espacio» del correo** (petición de Wilson): el Drive muestra el
  espacio del buzón aparte y solo lectura (lo mide el correo, `GET /api/mail/stats`) y, para liberarlo, lleva
  al webmail (`/webmail/?vista=grandes`): `GET /api/mail/grandes` lista los mensajes más grandes de todas las
  carpetas y la persona marca y elimina lo que no necesita. Las cuotas siguen siendo independientes.
- **Panel: el Drive al crear el buzón** (hallazgo de Wilson en `/mailboxes`): cuota del Drive en GB (campo libre;
  0 = la de la organización, que pasa a 5 GB por defecto en instalaciones nuevas) y, en modo directorio
  «nómina», vínculo del buzón con una persona del directorio central cuyo correo no coincide (tabla
  `enlaces_correo`, que manda sobre la coincidencia por correo). Botón «Drive» por buzón para los ya
  creados. El panel habla con el Almacén por loopback con `ALMACEN_SECRETO_PANEL` (`api_panel.py`,
  `GET/POST /api/drive/*`); el instalador lo genera en los dos `.env`.
- **N-5**: la página del editor OnlyOffice (`/archivos-almacen/editar`) exige la sesión del webmail y sale
  con una CSP cerrada con nonce (solo su script y el Document Server; `frame-ancestors 'self'`); el editor
  público por enlace lleva la misma CSP. `almacen/servicio/editor_seguro.py`.
- **N-16 (2)**: el vhost `autodiscover-dominios` también sirve los nombres por HTTPS con el certificado
  del correo (autodiscover al backend, autoconfig al canónico); OPERACION explica el SNI de Dovecot.

### Corregido

- **Informe de Andes (v1.7.4 → v1.7.7)**: `purgar_tokens_reuniones.py` dice «nada que purgar» si la tabla no
  existe; la guía de instalación usa `emitir-certificado.sh` en el paso TLS (el `certbot -d apex` fallaba) y
  ya no lleva número de versión; el adaptador de Ollama manda `think: false` (los modelos «pensantes» como
  Qwen3 devolvían `response` vacío y 502); `probar-ia.sh` exige texto no vacío; `GET /api/ai/health` usa el
  adaptador del proveedor configurado (con Ollama u OpenAI siempre salía `degraded`); UPGRADING menciona
  `journalctl -t maquita-sudo` para sistemas sin `auth.log`.
- **Guardián**: solo revisa las líneas añadidas del cambio (el contexto del diff bloqueaba commits por
  texto que ya estaba en el fichero).

## [1.7.8] - 2026-09-07

Z-Push vuelve como componente principal (D-9 corregida), contraseñas de aplicación (D-5), firmas
normalizadas, autodiscover para todos los dominios (N-16) y vigilancia de integraciones. Requiere
migración (`2026-09-07-contrasenas-aplicacion.sql`, pgcrypto), dos `passdb` nuevas en Dovecot,
directorio de firmas y, si se usa Z-Push, contenedor, cortafuegos y Radicale: ver `UPGRADING.md`
«De 1.7.7 a 1.7.8». Tras desplegar: migrar firmas (`firmas-normalizar.py`) y activar la política
de contraseñas de aplicación cuando el personal tenga las suyas.

### Añadido

- **Autodiscover para todos los dominios de correo (N-16)**: vhost `autodiscover.*`/`autoconfig.*` en el
  puerto 80 que redirige al host canónico (el respaldo que Outlook usa cuando el TLS del dominio falla),
  `emitir-certificado.sh` con `DOMINIOS_EXTRA` para meter los nombres de los demás dominios en el
  certificado, y `deploy/tools/comprobar-autodiscover.py` (DNS por DoH, certificado, ActiveSync por
  HTTPS y redirección por HTTP, dominio por dominio).
- **Contraseñas de aplicación (D-5)**: una por cliente externo (Outlook, Thunderbird, celular, ActiveSync),
  creada en Configuración → Seguridad con la contraseña actual, mostrada una sola vez, revocable; bcrypt en
  `contrasenas_aplicacion` y verificación en Dovecot por SQL (`verificar_contrasena_aplicacion`, pgcrypto).
  Con la política `contrasenas_aplicacion_obligatorias` la principal solo vale desde el webmail y la app.
  Cambiar la principal revoca todas. `maquita-mailadm mailbox apppass` y `auth apppass-policy`. Guía
  `docs/CONTRASENAS-APLICACION.md`.
- **Firmas: normalización automática** (`backend/app/mail/firmas.py`). Hallazgo de usuario: firmas traídas
  de Zimbra con logos que se veían gigantes. Al guardar (webmail, identidades, plantillas del panel)
  y al enviar, las imágenes se descargan o decodifican, se redimensionan al ancho declarado (máximo
  600 px) y se guardan en el servidor con nombre estable; salen incrustadas (`cid:`), nunca como URL
  externa. Tabla exterior de ancho fijo con `role="presentation"`, `margin` de celdas a `padding`,
  `mailto:` revisado con aviso. Migración de una vez (`deploy/tools/firmas-normalizar.py`), pruebas
  con la firma real, guía de usuario `docs/GUIA-FIRMAS.md`.
- **Z-Push, ajustes de la puesta en producción**: `location ^~` en nginx (la regex del webmail ganaba),
  `deploy/tools/radicale-asegurar-colecciones.py` con cron horario (Z-Push devolvía 500 a quien no
  había abierto nunca el calendario del webmail), estado inicial válido, versión visible, prueba de
  carga sin seguir redirecciones, y requisitos de cortafuegos (`docker0`) y Radicale documentados.
- **Vigilancia horaria de las integraciones con clave compartida** (`deploy/hardening/vigilar-integraciones.py`,
  cron `maquita-integraciones`): sondas reales sin efectos secundarios a la pasarela de IA, a la revocación
  del chat en los dos sentidos, al Document Server de OnlyOffice y a las copias de secretos entre `.env`;
  alerta por correo al fallar y al recuperarse. Lección de N-15: «activo» no es «sano».
- `docs/LECCIONES.md` (registro vivo de lecciones: N-15 y D-9), `OPERACION.md` con la configuración de
  Outlook clásico y nuevo Outlook, la diferencia entre ambos y el diagnóstico de Z-Push; la prueba
  «cuenta en Outlook con calendario y contactos» entra en la lista de validación.
- **Autodiscover con ActiveSync**: además de IMAP/SMTP, el backend responde el esquema `mobilesync` (Outlook
  clásico como cuenta Exchange, Android, iOS) y el **JSON v2** que usa el nuevo Outlook, que no admite
  configuración manual. nginx enruta también `autodiscover.json` al backend.
- **Z-Push (ActiveSync) vuelve, como componente principal** (`DECISIONES.md` D-9 corregida: la mayoría del
  personal usará Outlook, nuevo y clásico, y celulares por ActiveSync; Outlook solo sincroniza calendario y
  contactos por ese protocolo). Dimensionado para ~300 dispositivos (`PHP_MAX_CHILDREN`) con prueba de
  carga (`deploy/z-push/prueba-carga.py`). Contenedor `php:8.3-fpm-bookworm` en etiqueta actual con `apt-get upgrade`, Z-Push
  **2.7.6** (última con soporte) fijada, backends IMAP/CalDAV/CardDAV hacia Dovecot y Radicale del
  anfitrión (un solo origen de datos: webmail, teléfono y Outlook ven lo mismo; incluye tareas), imagen
  escaneada por Trivy en el CI y reconstrucción mensual. Instalador `deploy/z-push/instalar.sh`.

## [1.7.7] - 2026-09-07

Segundo factor obligatorio para las cuentas privilegiadas del correo (`admin@`, `postmaster@`).
Sin migraciones ni corte de sesiones; `deploy-webmail.sh` (frontend + backend). Variable nueva
opcional `TOTP_OBLIGATORIO`. Pasos en `UPGRADING.md`, sección «De 1.7.6 a 1.7.7».

### Seguridad

- **[N-7] Segundo factor obligatorio para cuentas privilegiadas** (`admin@`, `postmaster@`; lista
  `TOTP_OBLIGATORIO`): hasta activar TOTP la sesión solo permite activarlo o salir y la pantalla de
  entrada lleva a la activación. `DECISIONES.md` D-10.

## [1.7.6] - 2026-09-07

Informe de Snyk sobre los Dockerfiles: Z-Push (ActiveSync) retirado, imagen del chat con base actual,
`apt-get upgrade` y sin pip en tiempo de ejecución (0 avisos en Trivy), Trivy de imágenes en el CI
bloqueando solo por avisos con corrección, `.snyk` con Python 3.13 y reglas de operación (reconstrucción
mensual; Snyk mira, no actúa). Sin migraciones ni reinicios del correo. Pasos en `UPGRADING.md`,
sección «De 1.7.5 a 1.7.6».

### Añadido

- **CI: Trivy construye y escanea cada imagen** (`security-scan.yml`, job «Trivy Imágenes») y bloquea
  solo por avisos con corrección disponible; `OPERACION.md` fija la reconstrucción mensual de imágenes.

### Seguridad

- **`chat-service/Dockerfile`**: base `python:3.13-slim` actual y `apt-get upgrade` en el build (cierra los
  avisos con corrección disponible del informe de Snyk).
- **Z-Push (ActiveSync) retirado** (`deploy/z-push/` fuera del repositorio, del instalador nativo y de la
  documentación; `DECISIONES.md` D-9): cero uso en producción, y su imagen PHP traía libssh2 ×6 y
  util-linux ×3 altos. Los teléfonos usan IMAP + CalDAV/CardDAV con autoconfiguración; el
  autodiscover de Outlook lo sirve el backend.

## [1.7.5] - 2026-09-07

Séptima revisión externa (ruta del correo entrante): sudoers sin comodines con envoltorio validado,
correo entrante como dato delimitado en la IA con salida validada, y milter que ya no falla en
silencio. Sin migraciones ni corte de sesiones; reinicio del backend, del panel y del milter, y
cambio de sudoers. Pasos en `UPGRADING.md`, sección «De 1.7.4 a 1.7.5».

### Seguridad

- **[S7-3] El milter ya no falla en silencio.** Si el análisis de un correo revienta sigue entregándose
  (D-1, fail-open) pero con cabecera `X-Maquita-Scan: failed`, ERROR `MILTER_ANALISIS_FALLIDO` y un
  contador que `vigilar-milter.sh` convierte en alerta a partir de 3 fallos por hora.
- **[S7-2] Inyección de instrucciones en la IA del correo.** Smart Reply y el resumen envuelven el correo
  entre delimitadores explícitos, la instrucción de sistema lo declara dato, y la salida se valida (solo
  el JSON esperado o prosa acotada; lo demás se rechaza con `IA_SALIDA_RECHAZADA`). `DECISIONES.md` D-8.
- **[S7-1] sudoers sin comodines: un solo envoltorio con validación propia.** `www-data` y `maquita-admin`
  solo pueden ejecutar `/usr/local/sbin/maquita-sudo`, que valida programa, subcomando y cada
  argumento (buzón con formato estricto y existente en Dovecot, ids de cola, unidades y parámetros de
  lista cerrada, IPs, rutas `.sieve`, direcciones de `sendmail`) y registra todo en syslog con
  contraseñas enmascaradas. Antes `doveadm search -u *` admitía cualquier argumento tras `-u` y el
  panel tenía 32 comodines. Sustituye a `webmail-doveadm` y `maquita-webmail`.

### Corregido

- **Instalación sin adivinar (2.ª relectura de Andes)**: el instalador preconfigura Postfix con `debconf`
  (ya no aparece el asistente azul a mitad del `apt install`); la guía lo hace también en el paso 1,
  deja claro que `backend/.env` lo escribe entero el instalador (lo opcional se añade después),
  explica cómo abrir el webmail al evaluar con `example.test` (`/etc/hosts` + certificado autofirmado)
  y marca el hook Guardián como opcional salvo para quien vaya a hacer commits.

## [1.7.4] - 2026-09-06

Cierre de Q-2 (JWT de Meet) y N-4 (informes CSP), más las correcciones del informe de Andes sobre
1.7.3 (validador, instalador y guía de instalación). Sin migraciones ni corte de sesiones; reinicio
del backend del correo y del chat, y un `location` nuevo en nginx. Pasos en `UPGRADING.md`, sección
«De 1.7.3 a 1.7.4».

### Seguridad

- **[Q-2 chat] El JWT de Meet va atado a una sala concreta, dura 60 minutos (antes `room='*'`, 8–72 h) y
  ya no se guarda en `reuniones_programadas`** (`purgar_tokens_reuniones.py` limpia los existentes).
  Que viaje en la URL es exigencia de Jitsi: `DECISIONES.md` D-7.
- **[N-4] `POST /api/csp-report` acotado.** Solo registra violaciones de CSP (los informes de red NEL que
  el navegador manda al mismo sitio se descartan), cuerpo de 16 KB, 30 informes/minuto por IP en Redis,
  cada violación distinta una vez cada 10 minutos y solo un resumen de campos conocidos; antes cualquiera
  podía inflar `security.log` sin sesión (2.400 líneas/día de puro NEL). nginx de ejemplo con zona `csp`.

### Corregido

- **Guía `INSTALL-DESDE-CERO.md`** apunta a la última etiqueta (era `v1.6.0-rc5`), separa «evaluar»
  (sin `.env`) de «producción» (`backend/.env` a mano), marca el chat como experimental y explica
  qué pasa con Tableros/BI en VMs sin `x86-64-v2`. Evaluación de instalabilidad de Andes.
- **Instalador: Tableros/BI no se habilita si la CPU no expone x86-64-v2** (VMs con `kvm64`): antes
  quedaba habilitado en bucle de arranque. Se instala, se deja deshabilitado y se explica cómo activarlo.
- **Validador: el ruido de escáneres de internet ya no cuenta como fallo de TLS/SNI** (#14): se excluyen
  los `SSL_accept error` cerrados por el cliente (`lost connection`, `Connection reset by peer`, código
  numérico). Reportado por Andes en 1.7.3. Tableros/BI se reporta como advertencia con la causa, no
  como fallo.

## [1.7.3] - 2026-09-06

Lote P2 de la cuarta revisión (correo), lote P2 de la quinta (chat), verificación de los «por
verificar» de la auditoría del 03/09 (A-13 corregido) y el deadlock de arranque del almacén.
Migración nueva (`2026-09-06-codigos-respaldo.sql`) y reinicio del backend, el almacén y el chat;
sin corte de sesiones. Quien tenga 2FA activo debe generar códigos de respaldo nuevos.
Pasos en `UPGRADING.md`, sección «De 1.7.2 a 1.7.3».

### Añadido

- **[L-01] Sesiones abiertas por dispositivo, con cierre individual.** `GET /api/auth/sesiones`
  lista las sesiones vivas de la cuenta (dispositivo, IP, fecha, tipo, la actual marcada) y
  `DELETE /api/auth/sesiones/{sid}` cierra una; Ajustes las muestra junto a «Cerrar todas».

### Seguridad

- **[A-1, refuerzo chat] El servidor valida el emoji de las reacciones** (corto, sin marcas de HTML ni
  control) por socket y por REST; el cliente ya lo escapaba al pintar.
- **[A-13] Nombres del Almacén sin marcas de HTML y explorador escapado.** El servicio rechaza `< > " ' \\`
  y caracteres de control al crear, subir o renombrar; el explorador escapa nombres, rutas y etiquetas
  también en el árbol lateral, la miga de pan, el diálogo de mover, los filtros de compartidos y el panel
  de detalles (`explorador-escape.js`, cargado antes que el resto). La entrega segura de HTML/SVG
  (descarga con `nosniff` y `sandbox`) ya estaba.
- **[L-04 chat] Limitador del socket sin Redis: tope conservador y marca.** Si Redis no está o falla,
  el límite por proceso se divide por 4 y se registra `RATE_LIMIT_SIN_REDIS` (como R-2 en el
  correo); antes el fallo era silencioso y el tope real se multiplicaba por el número de workers.
- **[L-03 chat] `get_or_create_direct` por socket pasa por la misma regla que la ruta REST**:
  misma organización (`tenant_chat.primer_bloqueado`) y sin bloqueo entre las dos personas.
- **[L-02 chat] `call_invite` y el resto de la señalización de llamadas verifican relación y
  bloqueo**: el destino tiene que compartir conversación (la indicada o alguna), ser de la misma
  organización y no haber bloqueo en ningún sentido; si no, `LLAMADA_RECHAZADA` en el registro.
- **[M-03/L-01 chat] La presencia solo la ve quien comparte conversación.** `get_presence`,
  `/estado/<id>`, `/estado/varios` y `/presence/<id>` filtran por relación; conectar, desconectar
  y cambiar de estado ya no se emiten a todos los conectados, solo a los relacionados
  (`interfaces/relacion_chat.py`, con caché de un minuto).
- **[L-04] El atajo CSS `font` sale de la lista de propiedades permitidas en `style`** (las sueltas
  `font-family`, `font-size`, `font-weight`, `font-style`, `font-variant` siguen). La etiqueta
  `<font>` con `color/size/face` se mantiene: es inerte y la usan muchos correos antiguos.
- **[H-04] Comparaciones con la contraseña maestra en tiempo constante** (`hmac.compare_digest`) en
  la sesión IMAP impersonada y en el SASL de SMTP.
- **[H-03 / F-09] Códigos de respaldo de 2FA: 128 bits, hash con sal, un solo uso atómico.** Un
  código por fila en `user_totp_backup_codes` (migración `2026-09-06-codigos-respaldo.sql`);
  los anteriores (32 bits, en claro, consumo no atómico) dejan de valer y cada persona con
  2FA genera unos nuevos desde Ajustes (`POST /api/auth/totp/backup-codes`, exige TOTP vigente).

### Corregido

- **El almacén ya no muere al arrancar por deadlocks del esquema.** Los 6 workers ejecutaban a la vez el
  DDL de arranque (`CREATE/ALTER ... IF NOT EXISTS`) y PostgreSQL detectaba deadlocks (31 en 30 días;
  systemd relanzaba el servicio). Ahora todo el DDL de arranque va bajo un bloqueo consultivo de
  sesión (`almacen/servicio/ddl_arranque.py`) y `asegurar_esquema` toma además uno de transacción.
- **El instalador genera `ALMACEN_CLAVE_SESION`** en `almacen/.env` (obligatoria desde 1.7.0 por
  R-01; sin ella el almacén no arranca al primer reinicio). Reportado por Andes al actualizar
  1.7.0 → 1.7.2. `UPGRADING.md` la documenta como variable nueva de 1.7.0.

## [1.7.2] - 2026-09-06

Correcciones de la sexta revisión (panel) y del lote P2 de la tercera revisión (almacén).
Sin corte de sesiones. Pasos del almacén (dependencia `argon2-cffi`, reinicio, `Referrer-Policy`
por mapa en nginx) en `UPGRADING.md`, sección «De 1.7.1 a la siguiente».

### Seguridad

- **[F-11] Una unidad compartida no puede quedarse sin manager.** Degradar o quitar al último manager
  (incluido uno mismo) responde 409 dentro de una transacción con las membresías bloqueadas; el
  override del master en la gestión de miembros queda explícito.
- **[F-07] Las capacidades de OnlyOffice nacidas de un enlace público mueren con el enlace.** Llevan el id
  y la versión del share y se revalidan en cada descarga y callback (existe, no venció, misma versión,
  y para guardar sigue permitiendo editar); la de descarga pública dura 30 minutos, no 7 días.
- **[F-08] Clave de los enlaces compartidos: nunca en la URL, Argon2id y límite de intentos.** La clave
  viaja en la cabecera `X-Clave-Enlace` (o el cuerpo), se guarda con Argon2id con sal (los hashes
  SHA-256 anteriores se migran al primer acierto), hay límite de 10 fallos cada 10 minutos por enlace
  e IP, y la página del enlace y las respuestas públicas llevan `Referrer-Policy: no-referrer` y
  `Cache-Control: no-store`. Nueva dependencia del almacén: `argon2-cffi`.
- **[L-03 panel] `DB_PASS` entra en la validación de arranque** (fail-fast si falta).
- **[L-02 panel] La auditoría de SafeAttach y SSO ya no falla en silencio**: si no se puede registrar,
  ERROR con marca `AUDITORIA_NO_REGISTRADA` (misma regla que el milter).
- **[M-03/L-01 panel] Último rastro de `bash -c` y `create_subprocess_shell`** (estado SSO, sincronización
  LDAP, lectura de rebotes): listas de argumentos y lectura de ficheros en Python, sin shell.
- **[M-02 panel] `fail2ban/unban` y `unban-all` validan `jail` e `ip`** (lista cerrada de caracteres y
  `ipaddress`) antes de pasarlos a `fail2ban-client`.
- **[M-01 panel] Matriz `admin` / `superadmin` aplicada.** Retención, acceso condicional, límites y
  bloqueo de envío, geo-bloqueo, sincronización LDAP, ingestión y dominios del RAG y políticas de
  seguridad exigen `superadmin` (`require_superadmin` en la ruta). Antes bastaba `admin`. `DECISIONES.md` D-6.
- **[H-02 panel] `GET /api/branding` (público, lo usa la pantalla de entrada) devuelve solo nombre, lema,
  contacto, colores y ficheros de marca**; el resto de claves de `branding_settings` ya no sale. Mismo
  recorte en el `/api/branding` del correo.

### Corregido

- **[F-06] La tabla `cuotas_reservas` también se crea desde `app_webmail`** (la aplicación que corre en
  producción) y bajo `pg_advisory_xact_lock`, para que el DDL concurrente de varios workers no
  provoque deadlocks en el arranque del almacén.
- Documentación: `docs/PANEL-RUTAS-ROLES.md` (246 rutas → rol), `DECISIONES.md` D-6 (matriz
  admin/superadmin), ejemplo de nginx del almacén con `Referrer-Policy` por mapa.

## [1.7.1] - 2026-09-06

Lote tras la pasada fría sobre 1.7.0 y el informe de actualización de Correo Andes. Sin corte de sesiones.

### Seguridad

- **[F-02] SAML: aserción validada de verdad.** Toda lectura (Status, Assertion, NameID) sale del XML
  que devolvió el verificador de firma, nunca del árbol original (XML Signature Wrapping); se exige
  exactamente una Assertion; `InResponseTo` se consume de un solo uso (GETDEL); se validan `Destination`,
  `Recipient`, `AudienceRestriction`, `NotBefore`/`NotOnOrAfter` con tolerancia de reloj y el `ID` de la
  Assertion es de un solo uso (SET NX). `signxml` y `lxml` fijados (R-11). Pruebas negativas con un IdP
  de laboratorio para cada condición, incluido el wrapping. SAML sigue inactivo hasta probarlo con el IdP
  real. Cierra A-10.
- **[R-03] Importación de contactos y correos con límite en la aplicación y sin cargar el archivo en
  memoria.** `import_contacts_max_mb` (10) e `import_emails_max_mb` (200); el upload va a disco en
  trozos y MBOX se analiza desde el archivo. nginx (`client_max_body_size`) queda como segunda capa.
- **[F-06] La cuota del Drive se aplica al admitir archivos.** Antes solo se calculaba y se mostraba: se
  podía superar subiendo varios archivos. Ahora, antes de escribir, se reserva atómicamente el tamaño
  declarado (bloqueo de la fila de uso), hay un umbral global de espacio libre (`ALMACEN_MINIMO_LIBRE_BYTES`,
  5 GB) y, sin `Content-Length` fiable, se contabiliza durante el streaming y se aborta al superar la cuota
  (413) o el espacio (507). Pruebas en `almacen/tests/test_cuota_admision.py`.
- **[F-05] Webhooks sin SSRF por DNS.** La validación resolvía el nombre una vez y la entrega volvía a
  resolverlo (rebinding hacia 127.0.0.1 o la red interna). Ahora se resuelven TODAS las A/AAAA con
  `getaddrinfo`, se rechaza si cualquiera es privada/loopback/enlace local, y la entrega conecta a la
  IP validada con `Host` y SNI del nombre, sin seguir redirecciones; en producción solo `https://`.
  Política de egreso del sistema para el proceso en `deploy/webmail/nftables/egreso-backend.nft`.

## [1.7.0] - 2026-09-06

Cierra la P0 y la P1 de la tercera, cuarta y quinta revisión externa (ASVS). **Corte único al
desplegar**: todo el mundo vuelve a iniciar sesión una vez. Cómo actualizar desde 1.6.1: `UPGRADING.md`.

### Añadido

- **«Cerrar todas las sesiones»** en Ajustes → Contraseña (L-01, versión mínima): cierra webmail, app
  y chat en todos los dispositivos. El listado por dispositivo queda para después.

### Seguridad

- **[M-07 chat] Ningún registro lleva el contenido de los mensajes.** Los `print()` con el payload
  completo (mensajes, eventos de llamada, `join`) pasan a `logger.debug` con id, remitente, sala y
  tamaño. Prueba de regresión que falla si vuelve a aparecer un campo de contenido en un registro.
  Amplía F-10.
- **[M-06 chat] `MAX_CONTENT_LENGTH` de 16 GB a 100 MB**, configurable con `CHAT_MAX_CONTENT_MB`.
- **[M-05 chat] Fuera el secreto de Keycloak escrito en el código.** `KEYCLOAK_CLIENT_SECRET` sin valor
  por defecto; `KEYCLOAK_ENABLED` pasa a `false` salvo que se pida, y habilitarlo sin secreto aborta el
  arranque. **El valor anterior está publicado: hay que rotarlo en Keycloak.**
- **[M-04 chat] Solo los invitados entran a una conferencia.** `conference_invite` guarda la lista de
  invitados (y exige que quien invita sea participante de la conversación, si la hay);
  `conference_join` la comprueba. Conecta con A-5 (grabaciones).
- **[M-05] El atributo `style` de los correos pasa por una lista blanca de CSS.** `background-image:
  url(...)` y similares (balizas de lectura, fuga de IP), `expression()`, `@import`, `behavior` y
  `position: fixed` se descartan declaración a declaración; el resto del estilo se conserva para no
  romper los correos HTML. Pruebas en `backend/tests/test_sanitize_style.py`.
- **[H-01] Sin contraseña «bootstrap» conocida.** Desaparece la constante del código. Cada buzón nuevo
  (o reset del admin) recibe una contraseña aleatoria de un solo uso y queda con
  `must_change_password` en `auth_estado`; mientras esté activa, el servidor solo permite cambiar la
  contraseña o cerrar sesión (403 en lo demás). El instalador genera la clave inicial del buzón demo.
  Absorbe R-02. Migración `2026-09-06-cambio-obligatorio.sql`.
- **[H-02] Llave de cifrado de credenciales dedicada y versionada.** Antes se derivaba de `SECRET_KEY`.
  Ahora `CREDENTIAL_ENCRYPTION_KEY` (obligatoria, Fernet) cifra la credencial IMAP cacheada, las cuentas
  de Nextcloud y **el secreto TOTP, que estaba en claro** (L-03); `CREDENTIAL_ENCRYPTION_KEY_ANTERIOR`
  permite rotar. `deploy/tools/recifrar-credenciales.py` migra lo guardado; un secreto TOTP sin cifrar
  ya no valida (fallo cerrado). Entra con el corte de sesiones de 1.7.0 (`UPGRADING.md`).
- **[R-01] El almacén ya no arranca con una clave de sesión por defecto.** `ALMACEN_CLAVE_SESION`
  es obligatoria (≥ 16 caracteres, sin valor de ejemplo), como los secretos del backend. La unidad
  de systemd documenta cuándo hace falta un segundo `--bind` en la IP de red y que ese puerto va
  limitado por cortafuegos a la VM que lo usa.
- **[R-04] SafeAttach falla cerrado si un motor obligatorio no responde.** Con ClamAV caído el
  adjunto salía `clean` (confirmado con EICAR). Ahora un motor obligatorio (`clamav`; más por
  `SAFEATTACH_MOTORES_OBLIGATORIOS`) que lanza error, no está o agota el tiempo deja el adjunto
  como `suspicious`, lo anota en `errors` y el milter lo manda a cuarentena mirando también
  `errors`, no solo `result`. Pruebas en `backend/tests/test_safeattach_fallo_cerrado.py`.
- **[M-01] Login en dos pasos sin fuga.** La respuesta `requires_2fa` confirmaba que la contraseña era
  válida. Ahora, para una cuenta con 2FA, el primer paso devuelve siempre la misma forma (un vale
  opaco de un solo uso, 60 s) acierte o no la contraseña; el segundo paso `POST /api/auth/login/2fa`
  canjea vale + código y responde igual ante vale inválido o código incorrecto. La decisión de fondo
  (el 2FA no cubre IMAP/SMTP directo) queda en `DECISIONES.md` D-5.

- **[H-01/M-01 chat] Todo evento con `conversation_id` o `message_id` exige ser participante.**
  `send_message` (legado, aún lo usa el cliente), `edit_message`, `delete_message`, `mark_read`,
  `mark_read_batch`, `delivered`, `add_reaction`, `remove_reaction`, `typing_start` y
  `get_messages` no lo comprobaban (solo `send`, `join_conversation` y `sync_chat`). En
  reacciones, borrado y entrega la sala de emisión sale del mensaje en la base, no del payload.
  Hallazgo de la quinta revisión externa.
- **[F-03] El chat obedece a la revocación central.** El vale de entrada lleva `sid` y `av`
  del correo; el correo empuja cada revocación a `POST /api/chat/sesion/revocar` (secreto de
  servicios, límite de peticiones) y el chat anota la generación en su Redis, desconecta los
  Socket.IO afectados y rechaza la sesión en el `before_request` y al conectar. Cada sesión
  revalida contra el correo (`GET /api/auth/sesion-servicio`) como máximo cada 5 minutos, con
  fallo cerrado. Riesgo residual y marca `REVOCACION_CHAT_FALLIDA` en `DECISIONES.md` D-4.
  Nuevas variables del chat: `CHAT_SESION_CENTRAL` (0 = pasivo durante la actualización),
  `CORREO_URL_API` (opcional; si falta usa `CORREO_URL_CALENDARIO`), y del correo:
  `CHAT_INTERNAL_URL` (opcional; si falta, el origen de `embed_url`). Pruebas en
  `chat-service/tests/test_revocacion.py`, con su propio job de CI.

- **[F-01] Ciclo de vida de sesión con `sid` y `auth_version`.** La sesión ya no «vive» en una
  clave por usuario: cada navegador tiene su `sid`, la credencial IMAP se cifra por sesión y el
  access JWT lleva `sid`, `av`, `kind` y `abs_exp`. Cerrar sesión cierra solo la propia; «cerrar
  todas» (nuevo `POST /api/auth/logout-all`), cambiar la contraseña, el reset o la clave puesta
  por el admin, desactivar o eliminar el buzón y la contención AIR suben la generación y revocan
  todos los refresh: un re-login no revive nada, y el WebSocket cierra con 4401 lo revocado.
  **Corte único al desplegar**: todo el mundo vuelve a iniciar sesión una vez. Diseño en
  `docs/DISENO-SESIONES.md`; migración `migrations/2026-09-06-sesiones-sid-av.sql`.
- **[F-04] La impersonación muere a la hora, se renueve lo que se renueve.** El refresh conserva
  `session_kind` y `absolute_expires_at` y nunca emite más allá de ese límite; sin prórroga por
  actividad. Comparte código con F-01 (mismo `refresh`); sus pruebas están en
  `backend/tests/test_lifecycle_sesion.py`.

## [1.6.1] - 2026-09-06

Correcciones tras la instalación desde cero de Correo Andes y la segunda revisión ASVS externa
(cinco hallazgos reales; uno ya cubierto, uno rebajado).

### Seguridad

- **[R-1] La credencial IMAP cacheada que no descifra ya no se usa en claro.** Cuatro sitios
  aceptaban el valor de `imap_pass:*` tal cual si el descifrado fallaba (correo programado,
  `get_user_password`, sondeo del websocket) y las invitaciones de reuniones ni siquiera
  descifraban. Ahora se registra ERROR con marca `CREDENCIAL_NO_DESCIFRA`, se invalida la sesión
  y el usuario vuelve a entrar; el correo programado vuelve a `pending`. Nuevo
  `deploy/tools/purgar-imap-pass-legacy.py` (purga de una vez, con conteo antes y después).
- **[R-2] El límite de peticiones falla cerrado sin Redis.** Antes un fallo de Redis dejaba pasar
  todo. Ahora se limita con un contador en memoria por proceso a la cuarta parte del límite
  normal y se registra ERROR con marca `RATE_LIMIT_SIN_REDIS`.
- **[R-3]** El origen se compara con el dominio de la cookie por host exacto o sufijo con punto,
  no por subcadena.
- **[R-4]** `/api/health/detailed` solo para administradores y sin banners ni mensajes internos.
- **[R-5]** El registro de seguridad recibe método, ruta y mensaje acotado; el traceback completo
  va al registro técnico sin datos de la petición.
- Documentado en código que `X-Real-IP` solo es fiable detrás del proxy del proyecto.

### Corregido

Los siete hallazgos de la instalación desde cero hecha por Correo Andes sobre `v1.6.0-rc5`:

- **Instalador desatendido de verdad.** Con `DOMAIN` por variable o sin terminal ya no se queda
  esperando un «¿Correcto?» que nadie va a contestar; y si se detiene antes del primer paso, el
  mensaje dice que no se instaló nada, en vez de mandar a buscar un error que no existe.
- **El panel nacía en bucle de reinicio.** Su `.env` recibía `JWT_SECRET` pero no
  `ADMIN_JWT_SECRET` (el secreto compartido con el correo) ni los valores prestados que necesitan
  los subprocesos que lanza. Ahora se escriben los dos y los `WEBMAIL_*` imprescindibles.
- **Instalador y validador se contradecían**: el validador exigía fail2ban, el puerto 465 y el
  milter activo, y el instalador no montaba ninguno de los tres. Ahora instala fail2ban con una
  configuración versionada (backend systemd, obligatorio en Debian 13), añade `smtps` (465) a
  Postfix y arranca el milter. Una instalación limpia termina con 0 fallos sin retoques.
- **El despliegue no ensucia el árbol**: `frontend/.env.production` va en `.gitignore`, y los
  iconos propios de la PWA se dejan en `branding/local/` (no versionado), que el despliegue copia
  sobre `dist/`.
- **La marca llega a todo**: el título de la pestaña sale de `app_name` (antes componía
  `org_name + " Mail"` y al cambiar de cuenta volvía al nombre por defecto escrito en código), y el
  despliegue inyecta `name`/`short_name`/`description` en `manifest.json`, que es con lo que el
  celular instala la app. Las guías dicen que tras cambiar la marca hay que reiniciar el backend y
  reconstruir el frontend.
- El resumen final del instalador daba un usuario demo que no existía (`demo@<tu-dominio>`); el
  buzón es `demo@ejemplo.local`, de un dominio de prueba que no recibe correo de fuera, y así lo
  dice ahora. `deploy-webmail.sh` toma la URL final de la configuración, no de un dominio escrito
  en el código. `PON-TU-MARCA.md` explica cómo instalar Pillow en Debian 13 (PEP 668).

## [1.6.0] - 2026-09-06

Cierra la remediación de seguridad de la auditoría del 2026-09-03: fusiona
`remediacion-seguridad-2026-09` en `main` con el CI en verde **sin bypasses**, tras la validación
externa sobre la rama y la instalación desde cero hecha por el equipo de Correo Andes en su propio
centro de datos (sus 7 hallazgos entran como correcciones sobre `main`). Incluye lo publicado en
las candidatas rc4 y rc5.

### Seguridad

- **TLS de nginx con el perfil intermedio de Mozilla.** La configuración versionada del webmail
  traía `HIGH:!aNULL:!MD5` (admitía CBC y suites sin secreto hacia adelante) y la plantilla de
  autoconfig no fijaba cifrados; el panel usaba una tercera lista. Ahora las tres comparten la misma
  lista (solo AEAD con PFS, TLS 1.2/1.3, orden a elección del cliente). Verificado con testssl.sh.
  Era el único de los ocho hallazgos de la auditoría original que faltaba por tocar.
- **`transcribe.py` deja de desactivar la verificación TLS** al hablar con el servidor de dictado.
- **Dependencias del almacén al día**: las aplicaciones BI y editor de PDF fijaban Flask, PyJWT,
  cryptography, Pillow y requests con avisos abiertos (20 High). Subidas a las versiones que los
  corrigen; el conjunto resuelve sin conflictos.
- Los MD5 de ETags de CardDAV, clave de documento de OnlyOffice e id de hilo por asunto se marcan
  como no criptográficos (`usedforsecurity=False`): son identificadores, no protegen nada.

### Cambiado

- **El CI vuelve a decir la verdad.** Al quitar las escapatorias afloró deuda vieja: `black` nunca
  había pasado (208 de 285 ficheros; ahora todo `app/` está formateado y las versiones de black e
  isort van fijadas), `isort` marcaba 151 ficheros, y los 9 ficheros del frontend que tocó la rama
  arrastraban 54 errores de eslint (`any`, bloques vacíos, código muerto, `@ts-nocheck`). Bandit
  bloquea por High; los 64 Medium (casi todos B608 de baja confianza sobre listas blancas) se
  muestran como informe con triage agendado. `trivy-action` sube a una versión sin el aviso crítico
  de cadena de suministro.

### Documentación

- `DECISIONES.md` D-3: `pickle.loads` en el canal interno del editor de PDF, registrado como deuda
  con fecha; se migra a JSON al tocar ese módulo.

### Documentación

- **Una sola guía de instalación.** `INSTALL-DESDE-CERO.md` es la canónica, al día con esta semana:
  el Guardián pre-commit como paso obligatorio, el `.env` del chat con las fuentes externas
  desactivadas por defecto, la marca desde `branding_settings`, la distinción entre lo que falla
  abierto (motores de análisis) y lo que falla cerrado (controles de acceso), y una sección de
  **qué reportar cuando algo falla**, pensada para las réplicas. `INSTALL-NATIVE.md` queda como
  detalle manual por componente e `INSTALL.md` como sustituida.
- El instalador instala el Guardián (paso 7c). El validador (`validar-despliegue.sh`) comprueba
  además los guardianes, el árbol limpio, la ausencia de datos personales y la marca; y **la
  comprobación de IA por fin se ejecuta**: estaba después del `exit` y nunca corría.


### Cambiado

- **[T4] Las fuentes externas de GIF del chat pasan a ser opt-in.** Si no había clave propia
  de GIPHY, el módulo usaba una clave «pública de pruebas» escrita en el código: cada búsqueda de
  la gente salía a un tercero sin que nadie lo hubiera decidido, y quedaba una clave de API literal
  en un repositorio público. Ahora sin `GIPHY_API_KEY` no se consulta a GIPHY, Wikimedia Commons
  exige `GIFS_EXTERNOS_COMMONS=1`, y sin fuentes el endpoint responde que la búsqueda externa está
  desactivada en vez de una lista vacía engañosa. La biblioteca de GIF propia no cambia. Con esto
  el inventario T4 (sin dependencias externas de runtime) queda completo: socket.io ya se servía
  en local y gravatar ya se resolvía en casa.

### Corregido

- **La burbuja de chat sondeaba sin parar con 404 en instalaciones sin chat.** La autodetección
  consultaba `/api/chat/conversations` cada 60 s y en cada cambio de foco, y un 404 —ruta
  inexistente, que no se arregla solo— nunca la detenía: consola llena de errores y una petición
  inútil por minuto y por persona. Además, si la configuración del chat fallaba, se asumía que el
  chat sí estaba habilitado. Ahora tres 404 seguidos detienen el sondeo hasta recargar, y ante
  error de configuración el chat se da por deshabilitado. Detectado por el equipo de Correo Andes.

### Documentación

- `PON-TU-MARCA.md`: se aclara que `manifest.json` no se toca, que la caché del service worker se
  renueva sola en cada despliegue, y de dónde salen `app_name` y `org_name`.


## [1.6.0-rc3] - 2026-09-05

Candidata para la verificación externa. Incluye la remediación de seguridad de la auditoría del
2026-09-03 y los hallazgos reportados por el equipo de Correo Andes.

### Corregido

- **El botón «Cambiar contraseña» quedaba gris sin explicar por qué.** La barra de fuerza contaba
  cuántas reglas se cumplían, sin mirar cuáles: una contraseña de 9 caracteres con mayúscula,
  minúscula, número y símbolo sumaba 4 de 5 y se anunciaba como **«Fuerte» en verde**, mientras el
  botón seguía deshabilitado porque el mínimo de 10 caracteres no se cumplía. La pantalla decía una
  cosa y el botón hacía otra, sin salida posible.

  Ahora la barra no muestra ninguna etiqueta positiva mientras falte un requisito obligatorio:
  dice «Faltan requisitos» en naranja. Y bajo el botón aparece el motivo concreto —qué regla falta,
  que hay que repetir la contraseña, que la confirmación no coincide o que falta la actual—.
  Reproducido con el caso real reportado (`860829Al@`) y con otras cinco contraseñas. Detectado por
  el equipo de Correo Andes.


- **No se podía cambiar la contraseña desde el webmail.** En Ajustes → Contraseña, el campo
  «Confirmar» marcaba «Las contraseñas no coinciden» aunque se escribiera lo mismo en los dos
  campos, y el botón quedaba deshabilitado sin salida. La comparación era correcta: los valores
  de verdad diferían. Dos causas, y ninguna se veía:
  - el gestor de contraseñas del navegador rellenaba «Confirmar» con otro valor, porque los dos
    campos declaraban `autoComplete="new-password"`;
  - un espacio invisible al principio o al final, típico del teclado del móvil o de pegar desde
    otra aplicación.

  «Confirmar» pasa a `autoComplete="off"`, gana el mismo botón de mostrar/ocultar que ya tenía
  «Nueva» —sin él no había forma de ver la diferencia— y, cuando lo único que separa a las dos
  contraseñas son espacios, el mensaje lo dice en lugar del genérico. **Los espacios no se
  recortan solos a propósito:** una contraseña puede llevarlos a posta y cambiarla por detrás
  sería peor. Detectado por el equipo de Correo Andes.

### Seguridad

- **La reverificación por IMAP del cambio de contraseña ahora va cifrada.** `verify_imap` abría
  `IMAP4` sin cifrar y enviaba la contraseña recién puesta tal cual. En esta instalación no se
  notaba, porque el IMAP es `127.0.0.1` y Dovecot admite acceso en claro desde localhost, pero en
  un despliegue con el IMAP en otra máquina la contraseña viajaría por la red sin cifrar; y si ese
  servidor exigiera TLS, el paso fallaría y el cambio se reportaría como no aplicado aunque sí se
  hubiera guardado. Ahora se usa STARTTLS siempre que el servidor lo ofrezca, y si el servidor es
  remoto y no lo ofrece **no se envía la contraseña**. Aviso del equipo de Correo Andes.

### Cambiado

- **La marca visible deja de estar escrita a mano en el código.** Los textos de marca vivían
  repartidos en literales (`"Maquita Mail"`, `"Maquita"`, `"Maquita Webmail"`), lo que obligaba a
  reparchear en cada versión a quien usa el proyecto como base. Ahora salen de `branding_settings`,
  a través de `app/branding/service.py`, y se pueden cambiar sin tocar código. Sugerido por el
  equipo de Correo Andes.

  Se distinguen **dos** valores, porque no son lo mismo:
  - `org_name` — la organización (aquí, «la organización MCCH»). Su valor por defecto
    es neutro a propósito: una réplica no debe mostrar la marca de otra organización, porque un
    aviso de seguridad a nombre ajeno parece phishing.
  - `app_name` — el producto de correo (aquí, «Maquita Mail»). Es lo que ve quien usa el sistema.
    Valor por defecto: `Maquita Mail`.

  Puntos parametrizados: emisor del segundo factor (`auth/totp.py`), cabeceras `X-Mailer` y
  `Organization` del correo saliente (`mail/clients/smtp_client.py`), pie de los recordatorios
  automáticos (`reminders_scheduler.py`), identificador de producto iCal, texto de invitación y pie
  de las invitaciones de calendario (`calendar/service.py`), y el título de los avisos del navegador
  y el prefijo del nombre de caché en `frontend/public/sw.js`, que el despliegue inyecta.

  **Cuatro textos cambian de contenido**, porque los literales anteriores eran inconsistentes entre
  sí y ahora se unifican:

  | Texto | Antes | Ahora |
  |---|---|---|
  | Cabecera `X-Mailer` | `Maquita Webmail/1.0` | `Maquita Mail/1.0` |
  | Cabecera `Organization` | `Maquita` | nombre completo de la organización |
  | Identificador iCal | `-//Maquita Webmail//Calendar//ES` | `-//Maquita Mail//Calendar//ES` |
  | Pie de invitación | `… · Fundación Maquita` | `… ·` nombre completo de la organización |

  El resto (emisor del segundo factor, pie de recordatorios, texto de invitación y título de los
  avisos) queda **exactamente igual** en la instalación de Maquita.

  Para los puntos que no tienen la base de datos a mano —el cliente SMTP, sobre todo— hay una caché
  de proceso que se rellena al arrancar. Si no se ha rellenado, se usan los valores por defecto: un
  correo nunca deja de salir por consultar la marca.

  **No se han renombrado los identificadores internos de almacenamiento**: las bases del navegador
  `maquita-mail-offline` y `maquita-cache`, y el global `MaquitaAlmacen`, siguen igual. Renombrarlos
  dejaría sin datos a quien ya los tenga guardados. Queda advertido en el propio `sw.js`.


### Seguridad (remediación de la auditoría 2026-09-03 — rama `remediacion-seguridad-2026-09`)

Entorno en pre-producción sin usuarios reales; el lanzamiento ocurre tras el pentest externo y su
re-test. Cada hallazgo lleva su código del informe y un commit propio, con prueba antes/después.

- **[C-7] Unidades compartidas del Almacén sin control de membresía:** `ruta_fisica()` exige ser
  miembro en toda ruta `/unidades/<id>/…` y rol de escritura en las operaciones que escriben; falla
  cerrado si la base de datos no responde. Compartir por enlace exige rol de escritura. Sin permiso
  responde 403 en todos los endpoints. Aplicado también al espejo `drive-maquita/`.
- **[C-6] Cuentas externas del Drive podían tomar el buzón interno:** la sesión externa lleva
  `aud`/ámbito propios que el backend del correo rechaza; `change-password` verifica siempre contra
  IMAP; `crear_e_invitar` rechaza buzones y dominios internos.
- **[C-9] Chat: borrado global de cualquier conversación:** `clear` exige ser participante activo.
- **[C-4] y [C-5] Ejecución de comandos como root desde el panel admin:** análisis de adjuntos y
  autorespondedor sin `bash -c` ni heredoc; argumentos como lista, nombres y buzones validados, script
  Sieve escapado.
- **[C-3] Integraciones de IA y transcripción publicadas sin sesión:** plantilla nginx con
  `auth_request` al backend (`deploy/hardening/nginx/integraciones-sesion.conf`); claves fuera del
  archivo de configuración.
- **[A-16] fail2ban y logrotate del webmail** alineados con el log de seguridad real
  (`deploy/hardening/fail2ban/*`, `deploy/hardening/logrotate/webmail`).
- **[B1] Secretos obligatorios validados al arranque** en backend, panel, chat y almacén (aborta
  nombrando la variable, sin imprimir valores).
- **[B2] Milter sin errores silenciosos** y cola de evidencia diferida con reconciliación por cron.

En el servidor, además (sin código): rotación de `SECRET_KEY`, `ADMIN_JWT_SECRET` y `CHAT_JWT_SECRET`
con invalidación de sesiones; `/dav/` restringido a LAN/VPN (temporal); log de cookies de nginx
eliminado; permisos de logs 640. Detalle en `REMEDIACION-2026-09.md` (servidor).

## [1.5.0] - 2026-09-03

### Añadido

- **UI de S/MIME (Ajustes del webmail):** nueva sección «Certificados S/MIME» donde cada usuario
  sube su `.p12/.pfx` (firmar/descifrar) o el `.pem/.crt` público de un contacto (cifrarle),
  lista y elimina sus certificados. El backend `/api/smime/*` ya existía; solo faltaba pantalla.
- **UI de AIR — respuesta a incidentes (admin):** nueva página «Incidentes (AIR)» que investiga
  señales de riesgo por ventana de tiempo, muestra los incidentes (severidad, motivos, resumen de
  IA) y permite **contener** (bloquear) una cuenta comprometida. Backend `/api/air/*` ya existía.

## [1.4.0] - 2026-09-03

### Corregido

- **BLOQUEANTE de instalación limpia — claves VAPID (#18):** `py-vapid` 1.9.1 pasa la **clase**
  de la curva a `ec.generate_private_key`, y `cryptography` >=42 exige la **instancia** →
  `TypeError` en `generate_keys()`; con `set -e`, el instalador **abortaba** dejando la
  instalación a medias. Ahora las claves se generan con `cryptography` directo
  (`ec.SECP256R1()` + X962/PKCS8), sin depender de `py_vapid` (la firma de envíos sí lo usa,
  vía `from_file`). `validar-despliegue.sh` ahora verifica que `/api/push/vapid-public-key`
  devuelva `enabled:true` con clave no vacía, para que un fallo del paso VAPID no pase en silencio.

### Añadido

- **Aviso de «remitente externo»:** banner discreto (informativo, **no de alarma**) en el correo
  abierto cuando el remitente es de fuera de la organización. Si es una contraparte frecuente, el
  usuario lo **marca como conocido**: se agrega a sus contactos (`user_contacts`) y el aviso deja
  de salir para esa dirección. Backend: `GET /api/mail/remitente-estado`,
  `POST /api/mail/remitente-conocido`.

## [1.3.0] - 2026-09-03

### Corregido

- **Botón «Descargar APK» falso (#16):** ofrecía `/webmail/downloads/MaquitaMail.apk`, que no
  existe en el repo, y `try_files` servía el `index.html` renombrado (el usuario instalaba "algo"
  que no es nada). Se retira el botón (queda «Instalar aplicación» = PWA real).

### Añadido

- **Notificaciones Web Push del correo (#17):** avisos nativos del navegador al llegar
  correo, incluso con la PWA/pestaña cerrada. Módulo backend `app/push` (VAPID, `/api/push`),
  disparo desde el vigilante IMAP IDLE, Service Worker (`push`/`notificationclick`) y suscripción
  del frontend al iniciar sesión. El instalador genera claves VAPID únicas por instalación; la
  clave privada VAPID queda fuera del repo.
- **Certificado con dominio pelado + autoconfig (#15):** `deploy/webmail/tls/emitir-certificado.sh`
  emite el cert con el apex y los subdominios de cliente que realmente apuntan al servidor
  (resolver público por el split-horizon), fija el linaje con `--cert-name` y publica el XML de
  autoconfiguración (Thunderbird/Evolution); evita el «certificado equivocado» cuando el cliente
  autoconfigura probando el dominio pelado. Plantillas de autoconfig + guía
  `docs/CERTIFICADO-Y-AUTOCONFIG.md`. El instalador recomienda el helper en vez del certbot que
  solo cubría `mail.`.
- **Chequeo TLS/SNI del correo en `validar-despliegue.sh` (#14, #15):** por cada nombre
  (dominio pelado + mail./imap./smtp.) prueba `openssl s_client -servername -verify_hostname` en
  465 y avisa si el cert no valida (config automática móvil); y busca en `mail.log` los errores
  fantasma de un mapa SNI mal construido (`malformed BASE64`/`lookup problem`) recordando que
  `vmail_sni` se reconstruye con `postmap -F` + **restart** postfix (reload NO basta).

- **QA «perilla -> UI» del Drive:** `almacen/deploy/verificar_perillas.py` valida que las
  funciones de configuracion (p. ej. `drive_name`) REALMENTE lean `config_kv` y no devuelvan
  siempre el default por un fallo silencioso (caza el #13). Setea un valor de prueba, comprueba
  que la funcion lo refleja y restaura. El instalador lo ejecuta en el paso del Almacen.
- **QA de assets del Drive:** `almacen/deploy/verificar_assets.py` comprueba que los assets
  estáticos referenciados por las plantillas/CSS del Drive existan de verdad (caza la familia
  #1/#6/#10). El instalador lo ejecuta en el paso del Almacén y **aborta** si falta alguno.

## [1.2.2] - 2026-09-02

### Corregido

- **Drive (#13):** la perilla del nombre del Drive no funcionaba. drive_name() usaba consultar()
  sin importarlo, el NameError lo tragaba un except silencioso y siempre devolvia el default.
  Se agrega el import y el except ahora LOGUEA la excepcion (no mas fallos escondidos).
  Verificado con la perilla seteada.

## [1.2.1] - 2026-09-02

### Cambiado

- **Branding del Drive para adoptantes (#3, #12):** la UI del Drive ya no fija «Maquita». El
  nombre visible sale de `config_kv.drive_name` (una sola perilla; default «Nube Maquita») en
  título, bienvenida, menú, avisos y hints; el **favicon y color** del Drive se toman de
  `/api/branding` (misma fuente del panel de Personalización). Nueva guía `docs/PON-TU-MARCA.md`
  (qué cubre el panel hoy y los ajustes manuales con comandos: nombre del Drive, color primario
  por SQL, íconos PWA desde el logo). Pendientes «ideales» documentados (campo de color en el
  panel; generación server-side de íconos PWA).

## [1.2.0] - 2026-09-02

### Añadido

- **Cuentas Drive externas (colaboradores/aliados):** acceso al Drive para personas con un
  correo que NO es buzón del servidor (pasantes, aliados), **sin tocar** el flujo de empleados
  (nómina). Incluye: directorio híbrido (nómina + tabla `usuarios_externos`, ids en rango
  reservado para no colisionar), **login propio** (`/acceso-externo`) que emite el mismo JWT que
  el webmail y lleva al Drive, **invitación por correo** con enlace de un solo uso + activación
  con política de contraseña, **panel de administración** (crear/listar/activar/desactivar/
  reinvitar/cuota/eliminar, solo master), **cuota real** por la tabla `cuotas`, y acceso a las
  **Aplicaciones** (BI/PDF). Preparado para **Keycloak** (columna `proveedor`, `emitir_sesion`
  reutilizable por un callback OIDC). Enlace «¿Colaborador externo?» en el login del correo.

## [1.1.7] - 2026-09-02

### Corregido

- **Drive (#11):** el botón «Instalar app de escritorio» abría `nextcloud.com/install` — enlace a
  un producto ajeno y callejón sin salida (el Almacén no habla WebDAV). Ahora muestra
  «Próximamente: la aplicación de escritorio del Drive está en preparación». Cuando se publique el
  cliente propio, irá con la URL del servidor parametrizable (mismo espíritu que `drive_url`).

## [1.1.6] - 2026-09-02

### Corregido

- **Drive — menú de usuario abierto/sin estilo (#10):** el explorador extiende un `base.html`
  mínimo que no cargaba Bootstrap, así que el dropdown del usuario (arriba a la derecha) nacía
  expandido y en crudo en toda réplica. Se empaqueta **Bootstrap 5.3.2 local** y `base.html`
  carga su CSS (antes de `extra_css`) y `bootstrap.bundle.min.js`. Los 4 iconos Font Awesome del
  menú se migran a **material-icons** (ya empaquetado).

## [1.1.5] - 2026-09-02

### Corregido

- **OnlyOffice (#9):** si el Document Server se proxeaba bajo un prefijo `/onlyoffice/`, tapaba
  el diagnóstico `/onlyoffice/estado` del Drive (la UI no sabía si la ofimática estaba
  configurada). Salvaguarda `location = /onlyoffice/estado` (match exacto → Almacén) en ambos
  snippets nginx + la guía recomienda `/office/` para el DS. El endpoint ya usaba el prefijo a
  prueba de futuro `/api/almacen/onlyoffice/estado`.

## [1.1.4] - 2026-09-02

### Cambiado

- **OnlyOffice (ofimática):** el README lo prometía dentro del instalador de un solo script,
  pero `instalar.sh` no montaba el Document Server ni avisaba (el adoptante abría un `.docx` y
  no pasaba nada). Ahora: README honesto (la ofimática se monta aparte), guía dedicada
  **`docs/ONLYOFFICE-DOCUMENT-SERVER.md`** (docker + JWT + rutas nginx + healthcheck),
  **`instalar-app.sh onlyoffice`** (levanta el DS y cablea la config con el patrón de BI/PDF), y
  el Drive avisa **«Ofimática no configurada»** (consulta `/onlyoffice/estado`) en vez de fallar
  en silencio.

## [1.1.3] - 2026-09-02

### Corregido

- **Cookies multi-dominio (SSO):** un `domain=cookie_domain` fijo rompía instancias que sirven
  varios dominios padre — el navegador rechazaba la cookie cuando el `Domain` no correspondía al
  host, dejando sin acceso a los usuarios del otro dominio. Ahora el `Domain` se deriva del host
  de la petición contra `COOKIE_PARENT_DOMAINS` (nuevo `app/auth/cookies.py`), en los 12
  `set_cookie`/`delete_cookie` de auth y OIDC. Sin la variable → host-only (retro-compatible).
  Habilita SSO webmail↔drive por subdominios en cada dominio, sin que uno pise al otro.

## [1.1.2] - 2026-09-02

Segundo lote de portabilidad reportado por el equipo externo (Drive frente a usuarios reales).

### Corregido

- **Drive — dominio propio quemado (crítico):** el botón «Archivos» abría un dominio fijo, así
  que en una réplica los usuarios aterrizaban en el login de otra organización. Ahora la URL
  del Drive sale de `branding_settings.drive_url` con **default mismo host** (`/archivos-almacen/`).
- **Drive — nginx del Almacén incompleto (grave):** no proxeaba `/almacen-static/` (CSS), `/drive`
  ni `/webmail-inicio` → Drive deforme/404 en réplicas. Se completa el snippet y se agrega la
  plantilla `nginx-almacen-dominio-dedicado.conf` (patrón recomendado: dominio dedicado).
- **Compartir:** clasificaba interno/externo con `dominio.includes('maquita')` → en réplicas todos
  salían «Externos». Ahora usa el dominio real (`USUARIO_DOMINIO` / `DOMINIOS_INTERNOS`).
- **`cookie_domain`:** estaba sobrecargado (cookie y construcción de URLs). Las URLs públicas usan
  ahora `public_base_url`; `cookie_domain` queda solo para la cookie, habilitando SSO entre
  subdominios (p. ej. `.suorg.tld`).
- **Explorador del Drive:** cargaba Google Fonts y sweetalert2 desde CDN; ahora van empaquetados
  en local (`/almacen-static/vendor`), acorde a la filosofía offline.

## [1.1.1] - 2026-09-02

Correcciones de portabilidad reportadas por un equipo externo que corre una réplica del repo.

### Corregido

- **Editor de PDF autónomo**: daba `500 TemplateNotFound: base.html` en instalación limpia.
  Se publica la interfaz completa (`interfaces/web/static/` con los estáticos del editor +
  Bootstrap) y un `base.html` autónomo; el instalador valida el render (no solo el arranque).
- El instalador ahora copia `maquita-mailadm` a `/usr/local/sbin` (el README lo documentaba).
- Aviso temprano si la CPU no expone x86-64-v2 (`sse4_2`): NumPy 2.x (Tableros/BI) no arranca
  en Proxmox con CPU `kvm64`; se indica `qm set <vmid> --cpu host`.
- Editor de PDF: puerto documentado 8790 → 8792 (coincide con el servicio y nginx);
  `AUTH_DATABASE_URI` marcado como OPCIONAL.
- Service worker: el `sed` de despliegue actualiza la versión de caché de cualquier marca,
  para que una réplica no pierda la autoactualización de la PWA.

### Cambiado

- Las pantallas de seguridad (2FA, verificación de enlace, simulacro de phishing, retención
  legal) y el prompt de IA usan el nombre de la organización desde el branding
  (`branding_settings.org_name`, `ORG_NAME`, `AI_ORG_CONTEXT`) con fallback neutro, para que
  una réplica no muestre la marca de otra organización.

### Añadido

- `instalar-app.sh <bi|pdf>`: agrega una Aplicación del Drive a un despliegue ya montado
  (idempotente; reutiliza los pasos 16-17 y la configuración existente).

## [1.1.0] - 2026-09-02

Tag: `v1.1.0`. Incorpora el **Drive Maquita (Almacén)** y sus **Aplicaciones**, el
instalador ampliado que las despliega, y correcciones de seguridad del webmail.

### Añadido

- **Almacén (Drive Maquita)**: gestor de archivos propio estilo Drive, integrado al
  webmail (unidades, compartir por enlace/carpeta, papelera, versiones, búsqueda,
  auditoría, OnlyOffice y formularios `.forma`). Sustituye a Nextcloud.
- **Aplicaciones del Drive Maquita**:
  - **Tableros/BI**: lee `.xlsx`/`.csv` del Drive y genera KPIs y gráficos (Chart.js).
  - **Editor de PDF**: app instalable (editar, OCR, firmar) integrada con el token del Drive.
- **Instalador completo ampliado** (`deploy/webmail/instalar.sh`): despliega también el
  Almacén y las Aplicaciones (pasos 15–17); validado en Debian 13 limpio.
- **`actualizar-apps.sh`**: actualiza las Aplicaciones del Drive (git pull + dependencias + reinicio).
- **Adjuntos grandes al Almacén**: los adjuntos superiores a 25 MB se suben al Drive propio
  y generan un enlace público, en lugar de un servicio externo.
- **Documentación de la suite** (`docs/SUITE-MAQUITA.md`) y sección «Cómo se compara» en el README.

### Cambiado

- README con métricas reales del proyecto y alcance público acotado (correo + Drive Maquita
  + Aplicaciones; el ERP/Raíces no forma parte del repositorio).
- Snippets de nginx de las Aplicaciones movidos al subdirectorio `maquita-apps/`.

### Corregido

- **Cambio de contraseña**: la política del frontend se alinea con la del backend
  (≥10 caracteres + carácter especial) y los mensajes de error son específicos
  (se evita un 422 genérico del esquema).
- Portabilidad del Editor de PDF (rutas por variables de entorno, creación de tablas al arranque).
- Instalador: arranque de PostgreSQL, Postfix y nginx en entornos sin auto-arranque de servicios.

### Seguridad

- Los adjuntos grandes dejan de depender de un servicio de archivos externo (soberanía de datos).

## [1.0.1] - 2026-05-13

Tag: `v1.0.1-compliance-audit`

### Añadido

- **Módulo de compliance** con flujo completo de eDiscovery (búsqueda, preservación, recolección, exportación)
- **Retenciones legales** con preservación inmutable de mensajes y gestión de custodios
- **Trazabilidad de auditoría** que registra todas las acciones de usuarios y administradores con actor, marca de tiempo, IP y contexto
- **Motor de detección de fraude** con puntuación basada en reglas y umbrales configurables
- **Firma GPG** para exportaciones de eDiscovery y paquetes de evidencia de compliance
- **Aplicación granular de RBAC** para operaciones de compliance (viewer, analyst, officer, admin)
- **Correlación de trazas de correo** que vincula mensajes a través de los logs de Postfix, Dovecot y Rspamd por message-id

### Cambiado

- Actualizada la integración con Dovecot para compatibilidad con la versión 2.4 (cambios en protocolo doveadm, rutas de socket)
- RBAC refactorizado a verificaciones de permisos granulares por endpoint
- Mensajes de error mejorados para los endpoints de la API de compliance

### Corregido

- El análisis de fechas en la búsqueda de correos ahora maneja correctamente RFC 2822, ISO 8601 y marcas de tiempo en formato epoch
- Análisis de tamaño para cuota de buzón y filtros de búsqueda (unidades KB/MB/GB)
- Errores de permisos de doveadm al ejecutar como usuario de servicio sin root
- Condición de carrera en la activación concurrente de retenciones legales para el mismo custodio

### Seguridad

- Validación de fallo rápido para `ADMIN_JWT_SECRET` al inicio (rechaza el arranque con valores débiles o predeterminados)
- Valores de secretos sanitizados en respuestas de error y en la salida de logs
- Añadido `hardening.conf` como drop-in de systemd con `NoNewPrivileges`, `ProtectSystem=strict`, `MemoryDenyWriteExecute`
- Permisos del socket doveadm restringidos únicamente al usuario de servicio de la aplicación

## [1.0.0] - 2026-04-12

### Añadido

- Interfaz de webmail completa: bandeja de entrada, redacción, respuesta, reenvío, borradores
- Vista de conversaciones encadenadas con agrupación de mensajes
- Gestión de etiquetas y carpetas con arrastrar y soltar
- Búsqueda de correo de texto completo con filtros (fecha, remitente, has:attachment)
- Módulo de calendario con soporte CalDAV mediante Radicale 3.0
- Gestión de contactos con importación/exportación de vCard
- Módulo de tareas con fechas de vencimiento y niveles de prioridad
- Panel de administración para gestión de usuarios, dominios y alias
- Integración antispam con Rspamd (visualización de puntuación de spam, aprendizaje ham/spam)
- Análisis antivirus con ClamAV en correo entrante y saliente
- Autenticación de dos factores (TOTP) con inscripción mediante código QR
- Plugin `mail_crypt` de Dovecot para cifrado en reposo
- Configuración de proxy inverso Nginx con cabeceras de seguridad
- Pipeline de CI/CD: linting, pruebas, compilación, despliegue
- Entorno de desarrollo con Docker Compose
- Sistema de migraciones de base de datos (`migrations/*.sql`)
- Documentación de API mediante OpenAPI/Swagger

## [0.9.0] - 2026-03-23

### Añadido

- Versión inicial de Maquita Webmail
- Herramientas de migración de buzones de Zimbra a Dovecot
- Interfaz de webmail básica (leer, redactar, eliminar)
- Integración IMAP con Dovecot
- Envío SMTP mediante Postfix
- Gestión de usuarios y dominios respaldada por PostgreSQL
- Autenticación basada en sesiones
- Interfaz de administración básica

[Sin publicar]: https://github.com/wilsongabriel30/webmailMaquita/compare/v1.7.9...HEAD
[1.7.9]: https://github.com/wilsongabriel30/webmailMaquita/compare/v1.7.8...v1.7.9
[1.7.8]: https://github.com/wilsongabriel30/webmailMaquita/compare/v1.7.7...v1.7.8
[1.0.1]: https://github.com/wilsongabriel30/webmailMaquita/compare/v1.0.0...v1.0.1-compliance-audit
[1.0.0]: https://github.com/wilsongabriel30/webmailMaquita/compare/v0.9.0...v1.0.0
[0.9.0]: https://github.com/wilsongabriel30/webmailMaquita/releases/tag/v0.9.0
