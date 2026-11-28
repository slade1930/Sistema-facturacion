# Manual de Usuario: Sistema Orquídea

Bienvenido al manual del Sistema de Facturación Orquídea. Esta guía explica cómo usar el portal para gestionar tus facturas, catálogo y pedidos.

## 1. Pantalla Principal (Inicio)
Al entrar a la aplicación (`http://localhost:8080`), verás la pantalla de bienvenida con el mensaje **"Tu facturación, en orden"**. 
*   Si es tu primera vez, el sistema dirá: *"Todavía no emitiste facturas. Cuando emitas una, aparece acá"*.
*   En la parte inferior verás accesos directos a las tareas más comunes: *Emitir una factura, Revisar las emitidas, Armar un pedido y Ver productos*.
*   En el menú superior encontrarás: **Facturación, Catálogo, Pedidos, Consultar y Negocio**.

## 2. Catálogo de Productos (Ver productos)
1. Haz clic en **"Catálogo"** en el menú superior o en la tarjeta **"Ver productos"**.
2. Verás una lista de productos con su imagen, nombre, SKU, y los precios por **Caja** y por **Unidad**.
3. Para agregar un producto a tu compra:
   *   Selecciona la presentación (ej. "Caja") en el menú desplegable.
   *   Escribe la cantidad deseada.
   *   Haz clic en el botón morado **"Añadir al carrito"**.

## 3. Armar un Pedido (Carrito)
1. A medida que añadas productos, el sistema irá sumando el total.
2. Puedes revisar tu pedido haciendo clic en **"Pedidos"** en el menú.
3. Ahí podrás confirmar la compra y generar la orden.

## 4. Emitir una Factura
1. Haz clic en el botón morado **"Emitir factura"** (arriba a la derecha) o en la tarjeta **"Emitir una factura"**.
2. Llena los datos del cliente (nombre, RUC, etc.).
3. El sistema generará automáticamente el número de serie (FAC-AAAA-0001) y calculará el ITBMS si corresponde.
4. Podrás descargar el PDF con el código QR de verificación.

## 5. Revisar Facturas Emitidas (Historial)
1. Haz clic en **"Facturación"** > **"Revisar las emitidas"** (o la tarjeta correspondiente).
2. Verás una lista de todas las facturas generadas.
3. Desde ahí podrás:
   *   Descargar el PDF.
   *   Duplicar una factura.
   *   Anular una factura (sin borrarla del sistema).

## 6. Verificar una Factura (QR)
1. Escanea el código QR que aparece en el PDF de la factura.
2. El sistema abrirá una página de verificación y te mostrará si la factura es válida, los datos del cliente y el total.

## 7. Mi Cuenta / Negocio
1. Haz clic en **"Negocio"** en el menú superior.
2. Desde ahí puedes configurar los datos de tu empresa: nombre, RUC, logo, colores de la factura y datos bancarios.
