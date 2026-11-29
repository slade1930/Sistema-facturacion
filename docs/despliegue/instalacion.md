# Guía de instalación del sistema de facturación

Se describen los requisitos y pasos necesarios para instalar y ejecutar el Sistema de Facturación, desarrollado con FastAPI y PostgreSQL.

El proyecto utiliza Docker Compose para iniciar los servicios del backend, y la interfaz de usuario. La aplicación se conecta a una base de datos PostgreSQL alojada en Neon y utiliza Cloudinary para almacenar las imágenes del catálogo.

## 1. Requisitos previos

Antes de iniciar la instalación, se deben tener disponibles las siguientes herramientas:

- **Git:** para obtener y clonar el repositorio del proyecto.
- **Docker Desktop:** para ejecutar los contenedores.
- **Docker Compose:** para administrar los servicios del proyecto. Está incluido en las versiones actuales de Docker Desktop.
- **Python 3.12.x:** versión requerida para el desarrollo local del backend directamente en el entorno local, sin utilizar contenedores. No es necesario instalarlo para ejecutar el proyecto mediante Docker.

No es necesario instalar Python localmente para ejecutar el sistema mediante Docker, ya que las dependencias se instalan dentro de los contenedores. Las imágenes del proyecto utilizan Python 3.12.

## 2. Obtener el proyecto

Para obtener el proyecto, se debe clonar el repositorio desde GitHub:

```bash
git clone https://github.com/slade1930/Sistema-facturacion.git
```

Luego, ingresar a la carpeta del proyecto:

```bash
cd Sistema-facturacion
```

Finalmente, cambiar a la rama correspondiente al desarrollo del proyecto:

```bash
git checkout desarrollo
git pull
```

Nota: La rama puede cambiar según las instrucciones del equipo de desarrollo.

## 3. Configurar las variables de entorno

El proyecto utiliza variables de entorno para configurar la conexión con la base de datos,  los servicios externos y las claves necesarios para el funcionamiento del sistema.

Para configurar el entorno local:

```bash
cp .env.example .env.local
```

Completar `.env.local` con los valores reales proporcionados para el proyecto.

Entre los valores necesarios se encuentran:

- `DATABASE_URL`: conexión pooler de la base de datos Neon.
- `CLOUDINARY_CLOUD_NAME`, `CLOUDINARY_API_KEY` y `CLOUDINARY_API_SECRET`: credenciales de Cloudinary.
- `FACTURA_HMAC_KEY`: clave para firmar los códigos de verificación de facturas.
- `API_KEY`: clave para acceder a las operaciones protegidas de la API.
- `UI_STORAGE_SECRET`: secreto utilizado por la interfaz para el almacenamiento de la pestaña.
- `FACTURA_VERIFICACION_BASE_URL`: URL base utilizada para generar los enlaces de verificación.

También se puede configurar DATABASE_URL_UNPOOLED, que es opcional y permite utilizar una conexión directa para las migraciones de Alembic.

**Importante:** El archivo `.env.local` debe mantenerse fuera del repositorio. No se deben publicar claves secretas, contraseñas ni valores reales de configuración.

Para conocer el detalle de las variables disponibles, consultar [variables de entorno](docs/despliegue/variables-de-entorno.md)

## 4. Ejecutar el sistema

Antes de iniciar los servicios, comprobar que Docker Compose esté ejecutándose, luego usar el siguiente comando desde la carpeta raíz del proyecto:

```bash
docker compose --env-file .env.local up --build
```
Este comando utiliza `.env.local`, construye las imágenes necesarias e inicia los servicios definidos en `docker-compose.yml`.

El proyecto cuenta con dos servicios principales:

- **backend:** ejecuta la API desarrollada con FastAPI y expone el puerto `8000`.
- **ui:** ejecuta la interfaz desarrollada con NiceGUI y expone el puerto `8080`.
- **db:** servicio PostgreSQL local opcional, disponible mediante el perfil local-db.

La aplicación utiliza Neon como base de datos compartida. Por lo tanto, el servicio db local no se inicia en el procedimiento habitual.

Durante el inicio, el backend ejecuta automáticamente las migraciones pendientes mediante:

```bash
alembic upgrade head
```

Esto aplica las migraciones pendientes de la base de datos antes de iniciar la API con Uvicorn.

La primera ejecución puede tardar unos minutos mientras Docker descarga las imágenes e instala las dependencias.

Para ejecutar los servicios en segundo plano, se puede utilizar:

```bash
docker compose --env-file .env.local ps
```

## 5. Comprobar que el sistema funciona

Una vez iniciado el sistema, se puede acceder a las siguientes direcciones:

- **Interfaz del sistema:** `http://localhost:8080`
- **Inicio de sesión:**  `http://localhost:8080/login`
- **Registro de empresas:** `http://localhost:8080/registro`
- **Estado del backend:** `http://localhost:8000/health`
- **Documentación de la API:** `http://localhost:8000/docs`

El endpoint `/health` permite verificar el estado del servicio y `/docs` permite consultar la documentación interactiva de la API.

Cuando funciona, devuelve:

```json
{"status":"ok"}
```
También se puede consultar el estado de los contenedores desde la terminal:

```bash
docker compose --env-file .env.local ps
```

Si los servicios aparecen correctamente iniciados, se puede acceder a la interfaz del sistema.

## 6. Crear el administrador

Para crear una cuenta de administrador, ejecutar el siguiente comando desde la carpeta raíz del proyecto:

```bash
docker compose --env-file .env.local exec backend python -m app.cli.crear_admin --usuario nombre-elegido
```

Reemplazar `nombre-elegido` por el nombre de usuario que se desea asignar.

La herramienta solicitará la contraseña de forma interactiva si `ADMIN_PASSWORD` no está definida en el entorno del proceso. La contraseña debe cumplir la política de seguridad establecida por el sistema.

Una vez creada la cuenta:

1. Abrir `http://localhost:8080/login`.
2. Iniciar sesión con el usuario y la contraseña configurados.
3. Completar el cambio de contraseña solicitado en el primer acceso.

## 7. Cargar el catálogo inicial

El proyecto dispone de una herramienta para cargar los datos iniciales del catálogo por sector.

La carga se realiza desde el contenedor del backend y permite seleccionar un sector completo o un bloque específico.

Los sectores disponibles para esta herramienta son:

- `supermercado`
- `turismo`
- `tecnologia`

Antes de realizar la carga, se recomienda ejecutar una simulación para validar los datos sin guardarlos en la base de datos.

Por ejemplo, para simular la carga del sector de tecnología:

```bash
docker compose --env-file .env.local exec backend python -m app.cli.cargar_catalogo --sector tecnologia --simular
```

Si la validación no presenta errores, ejecutar la carga real:

```bash
docker compose --env-file .env.local exec backend python -m app.cli.cargar_catalogo --sector tecnologia
```

Para cargar otro sector, reemplazar `tecnologia` por `supermercado` o `turismo`, según corresponda.

Se recomienda consultar el [README de semillas](backend/app/db/semillas/README.md) para conocer las instrucciones y los datos disponibles para cada sector.

## 8. Detener el sistema

Para detener los servicios del sistema sin eliminar los datos almacenados en la base de datos, ejecutar desde la carpeta raíz del proyecto:

```bash
docker compose --env-file .env.local down
```

Este comando detiene y elimina los contenedores y la red creados por Docker Compose, pero conserva los datos almacenados en los volúmenes.

**Importante:** No utilizar `docker compose down -v` si se desea conservar la información de la base de datos, ya que este comando elimina también los volúmenes asociados.
