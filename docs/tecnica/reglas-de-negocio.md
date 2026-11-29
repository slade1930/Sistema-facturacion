# Reglas de Negocio

*   **Numeración por año:** Las facturas usan **FAC-AAAA-0001** y las órdenes de compra **OC-AAAA-0001**. Usa bloqueos `FOR UPDATE` para evitar duplicados concurrentes (`serie.py`).
  
*   **ITBMS del 7%:** Se aplica solo a las líneas con `aplica_itbms = true`. Se separan base gravada y exenta (`totales.py`).
  
*   **Dinero y Redondeo:** Se usa `Decimal` con `ROUND_HALF_UP`. Redondeo **solo una vez al final** (`NUMERIC(14,2)`).
  
*   **Descuentos:** El producto ahora tiene un campo `descuento_pct` (por defecto 0.00, máximo 90%) que se aplica al calcular el subtotal de la línea (`pedidos.py`).
  
*   **Código de Verificación:** 12 caracteres hexadecimales generados con HMAC-SHA256. Combina el número de serie, el total redondeado y el RUC del cliente. Requiere `FACTURA_HMAC_KEY` en el entorno (`verificacion.py`).
  
*   **Anulación:** Cambia el estado a `ANULADA` y llena `fecha_anulacion`. **No** se borra la factura. En el nuevo sistema, si la factura descontó inventario, la anulación **devuelve el stock automáticamente** (`inventario.py`).
  
*   **Duplicar:** Crea una factura nueva con número nuevo y copia los montos de las líneas **exactamente como estaban** (sin recalcular desde el precio unitario) para conservar el total original (`ciclo_vida.py`).
  
*   **Autenticación y Roles:** El sistema ahora maneja roles de `admin` y `empresa`. 
  
*   **Inventario:** Al facturar un pedido, el sistema descuenta automáticamente las unidades del stock. Si no hay stock, se controla por el campo `existencias` (`inventario.py`).
  
*   **Monto en letras:** Convierte el total a letras en español (ej. *"SON: MIL DOSCIENTOS... CON 56/100"*) usando `numero_a_letras.py`.

## Nuevas Reglas del Portal y Machine Learning (Nov 2026)

*   **Compra Transaccional:** Al confirmar una compra en el portal, el sistema genera el pedido, la factura y descuenta el inventario en una **sola transacción**. Si algo falla, nada se guarda (rollback).
*   **Idempotencia:** Las compras usan una `clave_idempotencia`. Si el usuario hace doble clic, el sistema devuelve la misma factura en lugar de crear una nueva.
*   **Arranque en Frío (ML):** Si una empresa es nueva y no tiene historial, el sistema de recomendaciones (`recomendaciones_frio.py`) sugiere productos populares o del mismo sector.
*   **Sugerencias de Anomalías:** El modelo de Isolation Forest **no decide** el estado contable de la factura. Solo la marca como `en_revision` y guarda el `puntaje_anomalia`. Un humano (admin) decide si es legítima o se escala.
*   **Reentrenamiento:** El administrador puede lanzar el reentrenamiento de los modelos en segundo plano a través del endpoint `/admin/ml/reentrenar`.
*   **Exportación de Anomalías:** La bandeja de anomalías del admin se puede exportar a CSV o PDF.
