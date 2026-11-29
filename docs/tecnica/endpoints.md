# Documentación de Endpoints (API)

La API está construida con FastAPI y organizada en módulos dentro de `backend/app/api/v1/endpoints/`. Todos los endpoints requieren autenticación (`requiere_auth`) excepto el de verificación pública.

## 1. Módulo de Catálogo (`/catalogo`)
Archivos ubicados en `endpoints/catalogo/`:

*   **`api.py`**: Endpoints generales del módulo.
*   **`catalogo.py`**: CRUD de Categorías, Productos y Clientes B2B. Permite listar, crear, actualizar y desactivar (borrado lógico).
*   **`carrito.py`**: Endpoint `POST /carrito/calcular` que recibe los productos, calcula subtotales con la presentación (caja/unidad) y devuelve los totales con ITBMS.
*   **`pedidos_b2b.py`**: Creación de pedidos B2B (`POST /pedidos`) y consulta de un pedido específico (`GET /pedidos/{pedido_id}`).

## 2. Módulo de Facturación (`/facturacion`)
Archivos ubicados en `endpoints/facturacion/`:

*   **`facturas.py`**: 
    *   `POST /facturas`: Crea una factura, genera el número de serie, aplica los totales (ITBMS) y el código de verificación HMAC.
    *   `GET /facturas/{factura_id}`: Consulta una factura.
    *   `POST /facturas/{factura_id}/anular`: Anula la factura (cambio de estado).
    *   `POST /facturas/{factura_id}/duplicar`: Duplica la factura con un nuevo número.
*   **`historial.py`**: `GET /historial` para listar facturas con filtros (estado, fechas, cliente) y paginación.
*   **`configuracion.py`**: `GET`, `PUT` y `POST /logo` para la configuración del negocio (colores, logo, datos bancarios).
*   **`pdf.py`**: `GET /facturas/{factura_id}/pdf` para generar y descargar el PDF de la factura.
*   **`pedidos.py`**: 
    *   `GET /pedidos`: Lista pedidos con paginación.
    *   `GET /pedidos/por-facturar`: Lista pedidos pendientes que no tienen factura.
    *   `POST /pedidos/{pedido_id}/facturar`: Convierte un pedido B2B en factura.
*   **`verificar.py`**: `GET /verificar/{numero_serie}/{codigo}` (Endpoint público) que valida el código HMAC de la factura.

## 3. Módulo de Machine Learning (`/ml` y `/admin/ml`)
*(Actualizado: Nov 2026 - Ya tiene lógica real y persistencia)*

**Endpoints de ML (Admin y Portal):**
*   **`anomalias.py`**: 
    * `POST /ml/anomalias/evaluar/{factura_id}`: Evalúa una factura con Isolation Forest y guarda el puntaje de anomalía.
*   **`asistente.py`**: `POST /ml/asistente/consultar` (Consulta en lenguaje natural para admin).
*   **`pronostico.py`**: `GET /ml/pronostico` (Predicción de ventas por mes o producto).
*   **`recomendaciones.py`**: `GET /ml/recomendaciones` (Sugiere productos basados en el carrito actual).

**Endpoints para la Interfaz de ML (`ui.py`):**
*   `GET /ml/estado`: Estado de los modelos entrenados.
*   `GET /ml/opciones`: Opciones para selectores (filtrado por rol).
*   `POST /ml/asistente/consultar-guiada`: Consulta con parámetros controlados.
*   `GET /portal/ml/pronostico`, `POST /portal/ml/asistente/consultar`, `GET /portal/ml/recomendaciones`: Versiones específicas para el Portal de Empresas.
*   `GET /admin/ml/anomalias` y `POST /admin/ml/anomalias/{factura_id}/revision`: Bandeja de revisión para el administrador.
*   `GET /admin/ml/anomalias/exportar`: Exporta las anomalías a CSV o PDF.
*   `POST /admin/ml/reentrenar` y `GET /admin/ml/reentrenar/{job_id}`: Inicia y consulta el reentrenamiento de modelos en segundo plano.

## 4. Módulo de Autenticación (`/auth`)
*   **`login.py`**: Inicio de sesión (devuelve token).
*   **`registro.py`**: Registro de nuevas cuentas (empresas).
*   **`sesion.py`**: Manejo de la sesión activa (cierre y renovación).

## 5. Módulo de Administración (`/admin`)
*   **`panel.py`** y **`resumen.py`**: Dashboard con métricas globales.
*   **`catalogo.py`** e **`inventario.py`**: Gestión de productos, categorías y stock.
*   **`empresas.py`** y **`pedidos.py`**: Gestión de clientes B2B y pedidos.
*   **`auditoria.py`**: Registro de las acciones realizadas por los usuarios.

## 6. Módulo de Portal de Empresas (`/empresa`)
Archivos ubicados en `endpoints/empresa/` (Requieren autenticación de rol "empresa"):

*   **`compras.py`**: 
    *   `POST /compras`: Procesa una compra completa. Valida el stock, genera el pedido (`pedido_b2b`), la factura (`factura`) y descuenta el inventario en una sola transacción. Utiliza una `clave_idempotencia` para evitar cobros duplicados si el usuario hace doble clic.
*   **`catalogo.py`**: `GET` para consultar los productos disponibles filtrados por el sector de la empresa.
*   **`facturas.py`**: `GET` para que la empresa vea su propio historial de facturas y descargar los PDFs.
*   **`pedidos.py`**: `GET` para consultar los pedidos que ha realizado la empresa.
*   **`panel.py`**: `GET` para obtener los datos de resumen del panel principal de la empresa.
*   **`recomendaciones.py`**: 
    *   `GET /empresas/{empresa_id}/recomendaciones`: Devuelve productos recomendados para la empresa. Usa el servicio `recomendaciones_frio.py` (si la empresa es nueva, recomienda los más populares o del sector). Permite excluir los productos que ya están en el carrito enviando `producto_ids`.
