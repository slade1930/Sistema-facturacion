# Variables de entorno

El equipo comparte una sola base en Neon y un solo buckets de imágenes en Cloudinary. Los valores reales van en `.env.local`, que está en `.gitignore`. **Nunca** los pongas en el repo, en un issue ni en el PR.

## Cómo configurarte

```bash
git pull
cp .env.example .env.local
# Pedí los valores reales al líder por un canal privado y pegalos en .env.local
alembic upgrade head
```

Con Docker, pasá el archivo a Compose:

```bash
docker compose --env-file .env.local up --build
```

Fuera de Docker, el backend lee `.env.local` desde la raíz o desde `backend/`.

## Variables

| Variable | Para qué sirve | Ejemplo falso |
|---|---|---|
| `DATABASE_URL` | URL pooler de Neon que usa la aplicación. | `postgresql+psycopg://usuario:clave@ep-ejemplo-pooler.region.aws.neon.tech/sistema_facturacion?sslmode=require` |
| `DATABASE_URL_UNPOOLED` | URL directa para Alembic. Opcional: si falta, se deriva de `DATABASE_URL` quitando `-pooler`. | `postgresql+psycopg://usuario:clave@ep-ejemplo.region.aws.neon.tech/sistema_facturacion?sslmode=require` |
| `CLOUDINARY_CLOUD_NAME` | Nombre del cloud de Cloudinary. | `tu-cloud` |
| `CLOUDINARY_API_KEY` | Clave pública de la API de Cloudinary. | `000000000000000` |
| `CLOUDINARY_API_SECRET` | Secreto de la API de Cloudinary. | `cambia_este_valor` |
| `FACTURA_HMAC_KEY` | Firma de los códigos de verificación de facturas. | `cambia_esta_clave` |
| `API_KEY` | Encabezado `X-API-Key` de la API. | `cambia_esta_clave` |
| `FACTURA_VERIFICACION_BASE_URL` | URL pública base para el QR. | `http://localhost:8000` |
| `BACKEND_URL` | URL base del backend que usa la interfaz. | `http://localhost:8000` |
| `UI_PORT` | Puerto en el que se publica la interfaz NiceGUI. | `8080` |
| `UI_STORAGE_SECRET` | Secreto propio del almacenamiento de la pestaña de la interfaz. | `cambia_este_valor` |
| `MIN_EMPRESAS` | Empresas distintas mínimas para usar un ranking agregado. | `3` |
| `K` | Peso del historial propio: pedidos / (pedidos + K). | `5` |
| `DECAIMIENTO_DIAS` | Semivida, en días, de un pedido dentro del puntaje por sector. | `90` |
| `VENTANA_DIAS` | Antigüedad máxima, en días, de los pedidos que entran al ranking. | `365` |

Las cuatro variables de recomendaciones son opcionales: si no las definís, se usan los valores por defecto que se muestran arriba. Se pueden ajustar en `.env.local` sin tocar código.

El servicio `db` de Docker sigue existiendo solo con el perfil `local-db` para pruebas aisladas. Para usarlo hace falta `docker compose --profile local-db up db` y una `DATABASE_URL` distinta; el flujo compartido ya no lo necesita.

## Variables del perfil `local-db`

Si levantás PostgreSQL solo para pruebas aisladas, Compose usa estos valores:

| Variable | Para qué sirve | Ejemplo falso |
|---|---|---|
| `POSTGRES_USER` | Usuario de PostgreSQL en el contenedor local. | `factura` |
| `POSTGRES_PASSWORD` | Contraseña del usuario local. | `factura` |
| `POSTGRES_DB` | Nombre de la base local. | `factura` |

Con ese perfil, `DATABASE_URL` usa `db` como host dentro de Compose y `localhost` cuando el backend corre fuera de Docker. En el flujo compartido se usa la URL de Neon de la tabla anterior.

## Seguridad de las claves

`FACTURA_HMAC_KEY` firma y verifica los códigos de las facturas. `API_KEY` autentica las solicitudes a la API mediante el encabezado `X-API-Key`. Cada desarrollador debe configurar sus propios valores en `.env.local`.

**Advertencias de seguridad:**

- Nunca subas la clave real al repositorio.
- No compartas claves secretas públicamente.
- El valor incluido en `.env.example` es solamente ilustrativo.
- Para un entorno real utilizá una clave larga, aleatoria y privada.
