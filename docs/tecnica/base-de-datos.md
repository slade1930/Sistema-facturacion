# Base de Datos y Esquema
El sistema usa PostgreSQL con las tablas base y las nuevas tablas de seguridad e inventario.

## Tablas y Relaciones
1. **Configuración y contadores:** `configuracion_negocio`, `contador_serie`, `contador_orden_compra`. (Sin FK entre ellas ni con factura).
2. **Facturación:** `factura`, `linea_factura` (Relación 1 a N).
3. **Catálogo:** `categoria`, `producto` (Relación 1 a N).
4. **Pedidos B2B:** `cliente_b2b`, `pedido_b2b`, `linea_pedido_b2b`.

## Nuevas Tablas (Seguridad y Portal)
*   `cuenta`: Usuarios del sistema (admin y empresas). Contiene `nombre_usuario`, `password_hash`, `rol` (admin/empresa) y `cliente_id`,`activo`,`debe_cambiar_en` y `ultimo_acceso`..
*   `sesion`: Almacena los tokens a las secciones de acceso de los usuarios, con fecha de creación, última actividad, expiración y revocación.
*   `auditoria`: Registro las acciones de los usuarios (quién hizo qué y cuándo) y desde qué dirección IP.

## Nuevas Tablas (Inventario)
*   `inventario`: Stock actual y stock mínimo por producto.
*   `movimiento_inventario`: Historial de entradas, salidas y ajustes de stock, vinculado a facturas y cuentas.
  
## Seguimiento de anomalías y trabajos de ML

*   `ml_revision_anomalia`: Registra las revisiones humanas de las anomalías detectadas por ML, incluyendo el estado, la cuenta responsable, las observaciones y la fecha.

*   `ml_jobs`: Almacena los trabajos de aprendizaje automático, incluyendo su estado, progreso, modelos, resultados y posibles errores.
  
## Los 5 ENUM (Valores exactos extraídos del código)
*   `condicion_pago`: `contado`, `credito`
*   `estado` (de factura): `emitida`, `anulada`, `en_revision`
*   `estado` (de pedido): `pendiente`, `procesando`, `facturado`, `cancelado`
*   `cobrar_por`: `unidad`, `caja`
*   `tipo_empaque`: `caja`, `media_caja`, `unidad`
*   `sector_empresa`: `tecnologia`, `turismo`, `supermercado`, `alimentos`, `construccion`, `salud`, `educacion`, `comercio`, `otros`.
*   `rol_cuenta`: admin, empresa.
*   `tipo_movimiento_inventario`: entrada, salida, ajuste.
*   `estado_revision_anomalia`: `pendiente`, `revisada_legitima`, `escalada`

## Detalle de Campos (Principales)
*   **configuracion_negocio:** id, empresa_nombre, empresa_ruc, mostrar_ruc, empresa_direccion, empresa_correo, empresa_telefono, logo, color_principal, color_barra_factura, color_tabla, datos_bancarios, notas_predeterminadas, actualizado.
*   **contador_serie:** id, anio, ultimo_numero.
*   **contador_orden_compra:** id, anio, ultimo_numero.
*   **factura:** id, numero_serie, codigo_verificacion, fecha, cliente_nombre, cliente_ruc, mostrar_ruc, cliente_direccion, cliente_telefono, cliente_correo, sucursal, vendedor, orden_compra, condicion_pago, portes, notas, subtotal, descuento_total, base_gravada, base_exenta, itbms, total, estado, en_revision, puntaje_anomalia, motivo_anomalia, cliente_id, fecha_creacion, fecha_anulacion.
*   **linea_factura:** id, factura_id, orden, descripcion, codigo_barras, categoria, cantidad, precio_unitario, precio_unidad, descuento_pct, gravada, unidades_por_caja, cobrar_por, monto, producto_id.
*   **categoria:** id, nombre, sector, imagen, imagen_public_id.
*   **producto:** id, categoria_id, nombre, sku, codigo_barras, descripcion_corta, imagen, imagen_public_id, marca, presentacion, descuento_pct, precio_caja, precio_media_caja, permite_media_caja, precio_unidad, precio_consumidor, unidades_por_caja, aplica_itbms, estado_activo, fecha_creacion, fecha_actualizacion.
*   **cliente_b2b:** id, nombre_empresa, ruc, email_contacto, telefono, direccion, sucursal, sector, fecha_registro, activo.
*   **pedido_b2b:** id, cliente_id, estado, total_estimado, notas, factura_generada_id, clave_idempotencia, fecha_creacion, fecha_actualizacion.
*   **linea_pedido_b2b:** id, pedido_id, producto_id, tipo_empaque, cantidad, subtotal, orden.
*   **linea_pedido_b2b:** id, pedido_id, producto_id, tipo_empaque, cantidad, subtotal, orden.
*   **inventario:** producto_id, existencias, stock_minimo, actualizado_en.
*   **movimiento_inventario:** id, producto_id, fecha, tipo, cantidad, motivo, factura_id, cuenta_id.
*   **cuenta:** id, nombre_usuario, password_hash, rol, cliente_id, activo, debe_cambiar_clave, creada_en, ultimo_acceso.
*   **sesion:** id, cuenta_id, token_hash, creada_en, ultima_actividad, expira_en, revocada.
*   **auditoria:** id, fecha, cuenta_id, accion, detalle, ip.
*   **ml_revision_anomalia:** id, factura_id, estado, cuenta_id, nombre_usuario, nota, fecha.
*   **ml_jobs:** job_id, estado, modelos, pasos, progreso, etapa, detalle, resultado, error, cancelado, aviso_bloqueo, iniciado_en, actualizado_en, finalizado_en.

## Migraciones
El proyecto cuenta con **10 migraciones** registradas en `backend/alembic/versions/`:
1. `0001_inicial.py` - **Estructura inicial:** crea las tablas principales para la configuración del negocio, productos, facturas, clientes y pedidos B2B. 
2. `0002_correcciones_fidelidad_original.py` - **Correcciones de estructura:** ajusta los tipos de datos, valores predeterminados, restricciones y relaciones entre tablas.
3. `0003_anomalias_factura` - **Anomalías en facturas:** agrega el estado en_revision y los campos para registrar la puntuación y el motivo de las anomalías.
4. `0004_en_revision_factura.py`  **Revisión de facturas:** incorpora el campo booleano en_revision para indicar si una factura requiere revisión.
5. `0005_portal_empresas.py` – **Portal de empresas:** agrega cuentas, sesiones, auditoría y las tablas necesarias para gestionar el inventario.
6. `0006_catalogo_ofertas.py` – **Catálogo y ofertas:** incorpora la marca, presentación y porcentaje de descuento de los productos.
7. `0007_imagenes_cloudinary.py` - **Imágenes del catálogo:** incorpora campos para imágenes de Cloudinary.
8. `0008_sectores_recomendaciones.py` - **Sectores empresariales:** amplía los sectores empresariales disponibles.
9. `0009_revision_anomalias_ml.py` - **Revisión de anomalías:** registra la revisión de anomalías detectadas por ML.
10. `0010_trabajos_ml.py` - **Trabajos de aprendizaje automático:** registra el estado y progreso de trabajos de ML.
   
Solo el Equipo 1 crea nuevas migraciones.
