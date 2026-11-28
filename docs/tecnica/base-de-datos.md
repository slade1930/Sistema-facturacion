# Base de Datos y Esquema
El sistema usa PostgreSQL con las tablas base y las nuevas tablas de seguridad e inventario.

## Tablas y Relaciones
1. **Configuración y contadores:** `configuracion_negocio`, `contador_serie`, `contador_orden_compra`. (Sin FK entre ellas ni con factura).
2. **Facturación:** `factura`, `linea_factura` (Relación 1 a N).
3. **Catálogo:** `categoria`, `producto` (Relación 1 a N).
4. **Pedidos B2B:** `cliente_b2b`, `pedido_b2b`, `linea_pedido_b2b`.

## Nuevas Tablas (Seguridad y Portal)
*   `cuenta`: Usuarios del sistema (admin y empresas). Contiene `nombre_usuario`, `password_hash`, `rol` (admin/empresa) y `cliente_id`.
*   `sesion`: Tokens de acceso de los usuarios, con fecha de expiración y revocación.
*   `auditoria`: Registro de acciones de los usuarios (quién hizo qué y cuándo).

## Nuevas Tablas (Inventario)
*   `inventario`: Stock actual y stock mínimo por producto.
*   `movimiento_inventario`: Historial de entradas, salidas y ajustes de stock, vinculado a facturas y cuentas.
*   
## Los 5 ENUM (Valores exactos extraídos del código)
*   `condicion_pago`: `contado`, `credito`
*   `estado` (de factura): `emitida`, `anulada`, `en_revision`
*   `estado` (de pedido): `pendiente`, `procesando`, `facturado`, `cancelado`
*   `cobrar_por`: `unidad`, `caja`
*   `tipo_empaque`: `caja`, `media_caja`, `unidad`

## Detalle de Campos (Principales)
*   **configuracion_negocio:** id, empresa_nombre, empresa_ruc, mostrar_ruc, empresa_direccion, empresa_correo, empresa_telefono, logo, color_principal, color_barra_factura, color_tabla, datos_bancarios, notas_predeterminadas, actualizado.
*   **contador_serie:** id, anio, ultimo_numero.
*   **contador_orden_compra:** id, anio, ultimo_numero.
*   **factura:** id, numero_serie, codigo_verificacion, fecha, cliente_nombre, cliente_ruc, mostrar_ruc, cliente_direccion, cliente_telefono, cliente_correo, sucursal, vendedor, orden_compra, condicion_pago, portes, notas, subtotal, descuento_total, base_gravada, base_exenta, itbms, total, estado, en_revision, puntaje_anomalia, motivo_anomalia, fecha_creacion, fecha_anulacion.
*   **linea_factura:** id, factura_id, orden, descripcion, codigo_barras, categoria, cantidad, precio_unitario, precio_unidad, descuento_pct, gravada, unidades_por_caja, cobrar_por, monto, producto_id.
*   **categoria:** id, nombre.
*   **producto:** id, categoria_id, nombre, sku, codigo_barras, descripcion_corta, imagen, precio_caja, precio_media_caja, permite_media_caja, precio_unidad, precio_consumidor, unidades_por_caja, aplica_itbms, estado_activo, fecha_creacion, fecha_actualizacion.
*   **cliente_b2b:** id, nombre_empresa, ruc, email_contacto, telefono, direccion, fecha_registro, activo.
*   **pedido_b2b:** id, cliente_id, estado, total_estimado, notas, factura_generada_id, fecha_creacion, fecha_actualizacion.
*   **linea_pedido_b2b:** id, pedido_id, producto_id, tipo_empaque, cantidad, subtotal, orden.

## Migraciones
El proyecto cuenta con **6 migraciones** registradas en `backend/alembic/versions/`:
1. `0001_inicial.py` - **Estructura inicial:** crea las tablas principales para la configuración del negocio, productos, facturas, clientes y pedidos B2B. 
2. `0002_correcciones_fidelidad_original.py` - **Correcciones de estructura:** ajusta los tipos de datos, valores predeterminados, restricciones y relaciones entre tablas.
3. `0003_anomalias_factura` - **Anomalías en facturas:** agrega el estado en_revision y los campos para registrar la puntuación y el motivo de las anomalías.
4. `0004_en_revision_factura.py`  **Revisión de facturas:** incorpora el campo booleano en_revision para indicar si una factura requiere revisión.
5. `0005_portal_empresas.py` – **Portal de empresas:** agrega cuentas, sesiones, auditoría y las tablas necesarias para gestionar el inventario.
6. `0006_catalogo_ofertas.py` – **Catálogo y ofertas:** incorpora la marca, presentación y porcentaje de descuento de los productos.
   
Solo el Equipo 1 crea nuevas migraciones.
