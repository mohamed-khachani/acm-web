# ACM-UPM

Web de la asociación en Astro 7 y Tailwind CSS 4. API Python/FastAPI y persistencia SQLite. Sin formularios externos, analítica ni cookies. El contenido parte de las páginas descargadas en `../tool/downloaded`; las fotos y el cartel son los originales. Las fechas históricas se muestran como archivo, sin inventar próximas convocatorias.

## Desarrollo

Node 22.12+ y Python 3.11+.

```sh
npm install
python3 -m venv .venv
.venv/bin/pip install -r backend/requirements.txt
```

En dos terminales, desde la raíz:

```sh
.venv/bin/uvicorn backend.main:app --reload --host 127.0.0.1 --port 8000
```

```sh
npm run dev
```

Abre http://127.0.0.1:4321. Astro reenvía `/api` a FastAPI durante el desarrollo. El formulario por preguntas verifica primero el correo con un OTP y guarda las solicitudes en `backend/data/registrations.sqlite3`; devuelve una referencia solo después de confirmar la escritura. La recepción de una solicitud no confirma la admisión como miembro.

## Exportación CSV

La API genera automáticamente copias CSV de las inscripciones verificadas en `backend/data/csv/` (o en `CSV_DIRECTORY`). `CSV_MAX_LINES` configura el número máximo de líneas por archivo **incluyendo la cabecera**; el valor predeterminado es 1000 y el mínimo es 2. Al alcanzar el límite se crea `inscripciones-0002.csv`, y así sucesivamente. Las siete opciones elegidas se guardan en la columna `interests`, separadas por comas. Cada archivo se escribe con UTF-8 y BOM para facilitar su apertura en Excel.

SQLite sigue siendo la fuente de datos: los archivos numerados se regeneran al guardar y arrancar la API, y pueden reemplazarse o eliminarse si dejan de ser necesarios al cambiar el límite. No los edites como registro principal. El exportador normaliza saltos de línea y protege los campos que podrían interpretarse como fórmulas de hoja de cálculo. Los CSV contienen datos personales: mantén su directorio fuera del directorio público, restringe su acceso y haz copias de seguridad junto con SQLite. Si falla una exportación tras guardar, se registra el error y se reintenta en el siguiente alta o reinicio.

## Correo y OTP

Configura `SMTP_HOST`, `SMTP_PORT`, `SMTP_SECURITY` (`starttls` o `ssl`), `SMTP_FROM`, `SMTP_USER` y `SMTP_PASSWORD` en el entorno del backend. Los nombres están documentados en `backend/.env.example`. Para desarrollo puedes crear `backend/.env` (ignorado por Git) y arrancar con:

```sh
.venv/bin/uvicorn backend.main:app --reload --env-file backend/.env --host 127.0.0.1 --port 8000
```

Necesitas las credenciales de un servicio SMTP que permita enviar desde el remitente elegido. Sin configuración de correo la API devuelve un error claro y no simula un envío correcto. Para probar con un capturador de correo local puedes usar `SMTP_SECURITY=plain`, solo permitido con `SMTP_HOST=localhost` o `127.0.0.1`, y el puerto del capturador.

Los códigos son de seis cifras, caducan a los diez minutos y permiten cinco intentos. El reenvío requiere esperar un minuto y está limitado a cinco mensajes por correo y hora. Cada nuevo código invalida el anterior. La confirmación sirve durante una hora para completar el formulario y se consume al guardar. Códigos y tokens se almacenan mediante hashes; la API nunca devuelve el código ni lo escribe en logs. Los desafíos viven en SQLite y sobreviven a los reinicios. Se purgan los desafíos de más de 24 horas cuando se solicita un nuevo código.

Las pruebas interceptan el transporte de correo y usan una base de datos temporal; no envían emails reales. Verifican el flujo, caducidad, límites, reenvíos, vinculación del token al correo, consumo del token y la construcción del mensaje SMTP con TLS.

## Idioma y apariencia

El selector ES/EN traduce el contenido en la propia página y mantiene las respuestas del formulario. Las traducciones viven en `src/scripts/i18n.ts`; añade la traducción correspondiente al cambiar un texto. Idioma y tema se recuerdan en `localStorage`. El tema inicial respeta la preferencia del sistema; el botón revela el nuevo tema con una transición circular desde su posición. La terminal y los símbolos del fondo respetan `prefers-reduced-motion`.

## Validación

```sh
npm run check
npm run build
.venv/bin/python -m pytest backend/tests -q
```

## Producción

`npm run build` genera `dist/`. Sirve esos archivos con Nginx y ejecuta FastAPI como un servicio separado. El mismo dominio debe enviar `/api/` al backend. Ejemplo en `deploy/nginx.conf`. La base de datos debe estar en un volumen persistente con permisos restringidos; configura `DATABASE_PATH` con una ruta absoluta. No incluyas la base de datos ni sus copias en Git o dentro de `dist`.

Configura `ALLOWED_ORIGINS` con el origen HTTPS real (sin barra final). Las variables del backend se pasan por el entorno del servicio: los archivos `.env.example` solo son ejemplos, no se cargan automáticamente. Si la API usa otro dominio, establece `PUBLIC_API_URL` antes de compilar Astro y añade el dominio del frontend a `ALLOWED_ORIGINS`.

Activa TLS en el proxy, limita peticiones y tamaño del cuerpo. Para un solo proceso Uvicorn, el límite de diez intentos por IP cada diez minutos vive en memoria; se reinicia al reiniciar el proceso. Si escalas a varios procesos, usa un limitador compartido en el proxy. Confía las cabeceras de proxy únicamente a la IP del proxy real (`--forwarded-allow-ips`).

No hay endpoint público para listar solicitudes. El equipo autorizado puede consultar SQLite en el servidor:

```sh
sqlite3 /ruta/privada/registrations.sqlite3 'SELECT reference, first_name, last_name, email, studies, interests, created_at FROM inscriptions;'
```

Haz copias de seguridad cifradas del volumen y aplica una política de retención. Para eliminar una solicitud usa una consulta parametrizada desde una herramienta local de administración. El alta se almacena como solicitud pendiente; la gestión posterior de miembros queda fuera de esta mini API.

## Contenido y publicación

Grupos: `src/data/groups.ts`. Opciones del formulario: `src/data/interests.ts` y `ALLOWED_INTERESTS` en `backend/main.py`. Enlaces externos, correo de contacto y texto de las redes: `src/data/links.ts`. Para cambiar la ubicación de Google Maps, edita `mapQuery` en ese archivo; se actualizan tanto el mapa incrustado como el enlace para abrirlo. El mapa apunta a la ETSI Informáticos en Montegancedo; si se necesita indicar otra entrada o punto concreto, sustituye la consulta por su dirección o nombre. La política CSP del servidor debe permitir el marco de Google Maps; `deploy/nginx.conf` contiene un ejemplo. Páginas: `src/pages`. Estilos: `src/styles/global.css` y `src/styles/enhancements.css`. No se da por vigente la coordinación antigua de los SIGs. Antes de publicar, la asociación debe verificar sus enlaces, los grupos activos y completar o validar la información del responsable y la conservación en la página de privacidad conforme a su funcionamiento real. No se ha desplegado ningún servicio ni habilitado la recogida pública de datos.

El directorio de la junta se configura en `src/data/board.ts`. Cada ficha admite `role`, `name`, `photo`, `linkedin`, `github`, `email` y `website`; los enlaces vacíos no aparecen. Para añadir una foto local, guárdala en `src/assets/`, impórtala al comienzo de ese archivo (por ejemplo, `import foto from '../assets/junta/presidencia.jpg'`) y usa `photo: foto.src`. Los cargos están sin asignar hasta que la asociación indique los nombres y autorice sus fotos y enlaces.
