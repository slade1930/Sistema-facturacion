# Docker y Docker Compose

El proyecto utiliza Docker Compose para facilitar el despliegue y la ejecución de los servicios necesarios para el funcionamiento del Sistema de Facturación.
La configuración se encuentra en el archivo `docker-compose.yml`, ubicado en la raíz del proyecto. Para ejecutar los servicios se utiliza el archivo `.env.local`, que contiene las variables de entorno necesarias.

## 1. Servicios del sistema

El proyecto cuenta con dos servicios principales y un servicio opcional de base de datos local.

### 1.1. Servicio db

Este servicio utiliza PostgreSQL 16 mediante la imagen `postgres:16-alpine`. 
Se encuentra dentro del perfil `local-db`, por lo que no se inicia al ejecutar normalmente los servicios del proyecto.

Sus funcionalidades principales son:

- Permite disponer de una instancia local de PostgreSQL para pruebas puntuales.
- Configura el usuario, la contraseña y el nombre de la base de datos mediante variables de entorno.
- Utiliza un volumen `postgres_data` para conservar la información.
- Incluye un healthcheck que comprueba si PostgreSQL está preparado para aceptar conexiones.

**Importante:** El backend utiliza la base de datos configurada mediante `DATABASE_URL`. El servicio PostgreSQL local es opcional y no forma parte de la conexión habitual del backend.

### 1.2. Servicio backend

Este servicio contiene la API desarrollada con FastAPI.

Sus principales características son:

- Construye su imagen utilizando el Dockerfile de la carpeta `backend`.
- Expone el puerto `8000` para permitir el acceso a la API.
- Se conecta a la base de datos mediante las variables `DATABASE_URL` y `DATABASE_URL_UNPOOLED`.
- Ejecuta las migraciones de la base de datos mediante `alembic upgrade head`.
- Inicia la aplicación utilizando Uvicorn.
- Exponer el puerto 8000 para permitir el acceso al backend.
- Recibe variables de entorno como `API_KEY`, `FACTURA_HMAC_KEY` y las credenciales de Cloudinary.
- Utiliza un volumen para acceder a los modelos de aprendizaje automático almacenados en `backend/ml_models`.

### 1.3. Servicio ui

Este servicio contiene la interfaz de usuario del sistema.

Sus principales características son:

- Construye su imagen utilizando el Dockerfile de la carpeta `ui`.
- Depende del servicio `backend`, por lo que Docker Compose espera a que este haya iniciado.
- Utiliza la variable `BACKEND_URL` para comunicarse con la API mediante el nombre del servicio `backend`.
- Recibe la variable `API_KEY` y `UI_STORAGE_SECRET`.
- Expone el puerto 8080 para permitir el acceso a la interfaz.
- Utiliza un volumen para conservar los archivos multimedia almacenados en `/app/media`.

## 2. Volúmenes de Docker

Docker Compose utiliza los siguientes volúmenes y montajes para conservar o acceder a los datos.

### 2.1. Volumen postgres_data

Está asociado al directorio de almacenamiento de PostgreSQL:

`/var/lib/postgresql/data`

Permite conservar la información de la base de datos aunque se detengan o eliminen los contenedores.

### 2.2. Volumen de modelos

El backend utiliza la siguiente configuración:

`./backend/ml_models:/app/ml_models`

Permite acceder desde el contenedor a los modelos almacenados en la carpeta backend/ml_models del proyecto.

### 2.3. Volumen ui_media

Está asociado al directorio de almacenamiento de archivos multimedia de la interfaz:

`/app/media`

Permite conservar los archivos multimedia aunque se detengan o eliminen los contenedores.

## 3. Comandos principales

Los siguientes comandos deben ejecutarse desde la carpeta raíz del proyecto, donde se encuentra `docker-compose.yml`.

### Iniciar los servicios

```bash
docker compose --env-file .env.local up
```

### Construir las imágenes e iniciar los servicios

```bash
docker compose --env-file .env.local up --build
```

### Iniciar los servicios en segundo plano

```bash
docker compose --env-file .env.local up -d
```

### Consultar los contenedores activos

```bash
docker compose ps
```

### Consultar los registros de todos los servicios

```bash
docker compose --env-file .env.local logs
```

### Seguir los registros en tiempo real

```bash
docker compose --env-file .env.local logs -f
```

### Consultar los registros del backend

```bash
docker compose --env-file .env.local logs -f backend
```

### Consultar los registros de la interfaz

```bash
docker compose --env-file .env.local logs -f ui
```

### Detener los servicios

```bash
docker compose --env-file .env.local down
```

Este comando detiene y elimina los contenedores y la red del proyecto, pero conserva el volumen de datos.

## 4. Uso de PostgreSQL local

El servicio `db` puede iniciarse de manera independiente cuando se necesite una instancia local de PostgreSQL.

Para iniciarlo se utiliza:

```bash
docker compose --env-file .env.local --profile local-db up -d db
```

Para consultar su estado:

```bash
docker compose --env-file .env.local --profile local-db ps
```

Para detenerlo:

```bash
docker compose --env-file .env.local --profile local-db stop db
```

Este servicio es opcional y no sustituye la configuración de conexión a la base de datos utilizada por el backend.


## 5. Eliminación de los datos locales

Para detener los servicios y eliminar también los volúmenes asociados, se utiliza:

```bash
docker compose --env-file .env.local down -v
```

**Advertencia:** Este comando elimina el volumenes `postgres_data` y`ui_media`, por lo que se perderán los datos de PostgreSQL y los archivos multimedia almacenados en la UI.

Debe utilizarse únicamente cuando se desee reiniciar la base de datos desde cero y se tenga claro que se perderá la información almacenada.

## Puntos clave a considerar:

- Docker Desktop debe estar iniciado antes de ejecutar los comandos.
- Los valores predeterminados de las variables de entorno son ejemplos para desarrollo.
- Se recomienda configurar las variables correspondientes en el archivo `.env` de la raíz.
- La variable API_KEY debe estar definida en el archivo .env de la raíz, ya que es necesaria para iniciar el backend.
- La variable FACTURA_HMAC_KEY se utiliza para configurar la clave de seguridad relacionada con la firma de facturas.
- Dentro de Docker, el backend utiliza el nombre del servicio db para conectarse a PostgreSQL.
- La carpeta backend/ml_models se monta dentro del contenedor para permitir el acceso a los modelos de aprendizaje automático.
- La variable FACTURA_VERIFICACION_BASE_URL permite configurar la URL base pública utilizada para la verificación de facturas.
- La interfaz utiliza BACKEND_URL para comunicarse con el backend y API_KEY para la autenticación.
- El servicio PostgreSQL local solo se inicia cuando se utiliza el perfil `local-db`.
