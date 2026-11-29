# Errores comunes

Se reúne errores y situaciones que pueden presentarse durante la instalación, configuración, ejecución y mantenimiento del Sistema de Facturación.

Se incluyen sus posibles causas y recomendaciones para solucionarlos, tomando como referencia la configuración del proyecto y los problemas reportados durante su desarrollo.

## 1. Docker y Docker Compose

### 1.1. Docker no está iniciado

Al ejecutar un comando de Docker puede aparecer un error indicando que no es posible conectarse al motor de Docker. Docker Desktop no está iniciado o el motor de Docker todavía no está disponible.

1. Abrir Docker Desktop.
2. Esperar a que el motor termine de iniciarse.
3. Comprobar la conexión mediante:

```bash
docker info
```

Si el comando muestra información del servidor, Docker está disponible.

### 1.2. Puerto ocupado

Al iniciar los servicios puede aparecer un error indicando que no es posible publicar un puerto porque ya está siendo utilizado. Otro proceso está utilizando uno de los puertos configurados por el proyecto, como `8000` para el backend o `8080` para la interfaz.

Identificar qué proceso está utilizando el puerto y detenerlo si corresponde. En Windows PowerShell se puede consultar mediante:

```powershell
netstat -ano | findstr :8000
```

Para comprobar el puerto de la interfaz:

```powershell
netstat -ano | findstr :8080
```

Si el puerto está ocupado, se debe detener el proceso correspondiente o revisar la configuración de puertos de Docker Compose.

### 1.3. Los contenedores no inician correctamente

Al ejecutar Docker Compose, alguno de los servicios puede detenerse o mostrar un error durante su inicio.

- Variables de entorno faltantes o incorrectas.
- Problemas de conexión con la base de datos.
- Errores durante la ejecución de las migraciones.
- Problemas al construir las imágenes.

Consultar el estado de los contenedores:

```bash
docker compose ps
```

Revisar los registros de todos los servicios:

```bash
docker compose --env-file .env.local logs
```

Para revisar únicamente el backend:

```bash
docker compose --env-file .env.local logs backend
```

Para revisar la interfaz:

```bash
docker compose --env-file .env.local logs ui
```

Se debe identificar el primer error que aparece en los registros antes de intentar reiniciar los servicios.

## 2. Variables de entorno y servicios externos

### 2.1. No se encuentra el archivo `.env.local`

Al iniciar los servicios, Docker Compose puede mostrar advertencias por variables que no están definidas. El archivo `.env.local` no existe en la raíz del proyecto o no contiene las variables necesarias.

1. Comprobar que el archivo `.env.local` se encuentre en la raíz del proyecto.
2. Si no existe, utilizar `.env.example` como referencia para crearlo.
3. Completar las variables con los valores correspondientes al entorno.
4. Volver a ejecutar los servicios.

El archivo `.env.local` contiene información privada y no debe subirse al repositorio.

### 2.2. Variables de entorno obligatorias sin configurar

Si faltan variables necesarias para el funcionamiento del backend, pueden producirse errores durante el inicio o la ejecución de la aplicación.

Entre las variables que deben revisarse se encuentran:

- `DATABASE_URL`
- `DATABASE_URL_UNPOOLED`
- `API_KEY`
- `FACTURA_HMAC_KEY`
- `CLOUDINARY_CLOUD_NAME`
- `CLOUDINARY_API_KEY`
- `CLOUDINARY_API_SECRET`
- `UI_STORAGE_SECRET`

Revisar el archivo `.env.local` y comprobar que las variables requeridas tengan valores válidos.

Para conocer la descripción y finalidad de cada variable, se recomienda consultar [Variables de entorno](variables-de-entorno.md).

### 2.3. Error de conexión con Neon

El backend puede presentar errores al intentar conectarse a PostgreSQL mediante Neon.

- `DATABASE_URL` contiene una dirección incorrecta.
- Las credenciales de acceso no son válidas.
- La base de datos no está disponible.
- Existe un problema de conectividad de red.
  
1. Revisar que `DATABASE_URL` tenga la dirección de conexión correcta.
2. Comprobar las credenciales.
3. Verificar que la base de datos esté disponible.
4. Consultar los registros del backend para identificar el error de conexión.

No se debe sustituir la dirección de la base de datos de trabajo por una base de pruebas sin comprobar primero el entorno al que se está conectando.

### 2.4. Error al cargar imágenes de Cloudinary

Las imágenes de categorías y productos pueden no cargarse correctamente cuando el backend no puede comunicarse con Cloudinary.

- Las credenciales de Cloudinary son incorrectas.
- Faltan variables de entorno.
- Existe un problema de conexión con el servicio externo.
- 
Comprobar que las siguientes variables estén correctamente configuradas:

```text
CLOUDINARY_CLOUD_NAME
CLOUDINARY_API_KEY
CLOUDINARY_API_SECRET
```

Después de corregir los valores, reiniciar los servicios correspondientes y revisar los registros del backend.

## 3. Pruebas automatizadas

### 3.1. Pytest no estaba incluido en las dependencias

Durante una etapa del desarrollo no era posible ejecutar las pruebas porque pytest no estaba incluido en `backend/requirements.txt`.
Para solucionarlo, se agregó la siguiente dependencia en el commit `d85e02c`:

```text
pytest==9.2.0
```

### 3.2. Bloqueo de archivos `.pyd` 

Al ejecutar las pruebas, se encontraron bloqueos de archivos `.pyd` durante la importación de SQLAlchemy y Pydantic.
Se reportó dos alternativas para continuar:

- Ejecutar las pruebas dentro del contenedor Docker
- Configurar en la terminal (sólo si aparecen bloqueos `.pyd`):

```bash
# Windows PowerShell:
$env:SQLALCHEMY_NO_CEXTENSIONS="1"

# Linux/macOS:
export SQLALCHEMY_NO_CEXTENSIONS=1
```

### 3.3. Advertencias LF y CRLF en Windows

Al ejecutar `git add` pueden aparecer advertencias sobre la conversión de finales de línea de LF a CRLF.
Estos mensajes durante la preparación de archivos para Git. Son advertencias informativas y no afectaron el código ni las pruebas.

## 4. Base de datos 

### 4.1. Pruebas omitidas por falta de DATABASE_URL

Al ejecutar pytest sin configurar `DATABASE_URL`, las pruebas que necesitan conectarse a PostgreSQL se omiten cuando tienen configurada esa condición.
Por ejemplo, la prueba `test_conexion_postgres` utiliza `skipif` para comprobar si existe la variable. Para ejecutarla, se debe configurar `DATABASE_URL` con una dirección válida y asegurarse de que PostgreSQL esté disponible.

## 5. Git e integración de cambios

### 5.1. Error al ejecutar comandos Git fuera del repositorio

Al ejecutar comandos Git desde una carpeta que no pertenece al repositorio aparece el mensaje:

```text
fatal: not a git repository
```

Se encontró esta situación al trabajar desde una ubicación incorrecta. Para evitarla, se debe situar en la raíz del repositorio antes de ejecutar los comandos.

### 5.2. Conflicto de merge al integrar cambios de desarrollo

Al integrar los cambios de la rama `desarrollo` en la rama `postgres`, se presentaron conflictos en cinco archivos.
Se resolvió los conflictos y validó la integración. Posteriormente, el Pull Request dejó de mostrar el mensaje «No se puede fusionar automáticamente».

### 5.3. TypeError después de integrar cambios en `numero_a_letras.py`

Después de integrar una nueva versión de `numero_a_letras.py`, dos pruebas fallaron porque seguían enviando el parámetro `prefijo` a `monto_a_letras_factura()`.
La nueva implementación establecía el prefijo `"SON:"` directamente y ya no aceptaba ese parámetro. Se actualizó las dos pruebas en el commit `026afb1`. El resultado pasó de 130 aprobadas y 2 fallidas a 132 aprobadas, 1 omitida y ningún fallo.

### 5.4. Conflictos en archivos de infraestructura

Al integrar cambios de la rama `desarrollo`, pueden aparecer conflictos en archivos de infraestructura que impidan completar la integración automáticamente. Se recomienda revisar los archivos afectados, resolver las diferencias y comprobar que la configuración resultante sea coherente con el proyecto.

## 6. Otras situaciones que pueden presentarse

También se mencionaron las siguientes situaciones durante el desarrollo. Se incluyen como referencias, aunque no se dispone de información suficiente para confirmar una solución específica aplicada en cada caso.

### 6.1. Variable FACTURA_HMAC_KEY no configurada

El servicio de verificación necesita `FACTURA_HMAC_KEY` para generar y validar los códigos HMAC de las facturas. Si la variable no está configurada, el servicio genera un `RuntimeError` y no continúa con la operación. Se debe comprobar que esté definida en el entorno donde se ejecuta el backend.

### 6.2. Versión de Python diferente a la requerida

Durante el desarrollo se utilizó Python 3.12.10 para ejecutar pruebas. Una versión diferente de Python puede generar incompatibilidades con algunas dependencias. Comprobar la versión de Python configurada en el entorno de ejecución y contrastarla con la versión establecida en los archivos de configuración del proyecto.

### 6.3. Inconsistencias en el código de verificación HMAC

Durante el desarrollo fue necesario establecer los campos y el orden utilizados para generar y validar los códigos de las facturas.
Para evitar inconsistencias, ambos procesos deben utilizar la misma secuencia:

```text
numero_serie | total_normalizado | cliente_ruc
```

El total debe normalizarse a dos decimales y el código debe respetar el formato establecido por el servicio.
