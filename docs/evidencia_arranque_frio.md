# Evidencia de arranque en frío contra Neon

Fecha: 2026-11-28. Base compartida del proyecto (`sistemaFacturacion`). No se incluyen tokens, contraseñas ni valores reales de `.env.local`: todo se ejecutó con el cargador de entorno local y las credenciales quedaron fuera del repositorio.

## 1. Migración

```bash
cd backend
python -m alembic upgrade head
python -m alembic current
```

Salida real:

```text
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
INFO  [alembic.runtime.migration] Running upgrade 20261128_0007 -> 20261128_0008, ampliar el catálogo de sectores para recomendaciones de arranque en frío
INFO  [alembic.runtime.migration] Context impl PostgresqlImpl.
INFO  [alembic.runtime.migration] Will assume transactional DDL.
20261128_0008 (head)
```

Catálogo del enum después de la migración:

```text
enum: tecnologia, turismo, supermercado, alimentos, construccion, salud, educacion, comercio, otros
empresas con sector: [('tecnologia', 1), ('turismo', 1)]
```

## 2. Semilla demo

Simulación:

```bash
python -m app.cli.seed_demo_recomendaciones --simular
```

```text
Empresas demo creadas: 12 (reutilizadas: 0).
Pedidos demo creados: 12 (ya estaban: 0).
  supermercado: 4 pedidos.
  tecnologia: 4 pedidos.
  turismo: 4 pedidos.
  Omitido: alimentos: se necesitan al menos 2 productos activos con stock.
  Omitido: construccion: se necesitan al menos 2 productos activos con stock.
  Omitido: salud: se necesitan al menos 2 productos activos con stock.
  Omitido: educacion: se necesitan al menos 2 productos activos con stock.
  Omitido: comercio: se necesitan al menos 2 productos activos con stock.
```

Ejecución real:

```bash
python -m app.cli.seed_demo_recomendaciones
```

```text
Empresas demo creadas: 12 (reutilizadas: 0).
Pedidos demo creados: 12 (ya estaban: 0).
  supermercado: 4 pedidos.
  tecnologia: 4 pedidos.
  turismo: 4 pedidos.
  Omitido: alimentos: se necesitan al menos 2 productos activos con stock.
  Omitido: construccion: se necesitan al menos 2 productos activos con stock.
  Omitido: salud: se necesitan al menos 2 productos activos con stock.
  Omitido: educacion: se necesitan al menos 2 productos activos con stock.
  Omitido: comercio: se necesitan al menos 2 productos activos con stock.
```

Segunda ejecución (idempotencia):

```text
Empresas demo creadas: 0 (reutilizadas: 12).
Pedidos demo creados: 0 (ya estaban: 12).
  supermercado: 0 pedidos.
  tecnologia: 0 pedidos.
  turismo: 0 pedidos.
  Omitido: alimentos: se necesitan al menos 2 productos activos con stock.
  Omitido: construccion: se necesitan al menos 2 productos activos con stock.
  Omitido: salud: se necesitan al menos 2 productos activos con stock.
  Omitido: educacion: se necesitan al menos 2 productos activos con stock.
  Omitido: comercio: se necesitan al menos 2 productos activos con stock.
```

## 3. Endpoint contra Neon

Se usó una sesión de administrador creada solo para la prueba (token de 30 minutos, nunca impreso) y dos empresas demo nuevas sin pedidos propios. La petición fue:

```text
GET /api/v1/empresas/{id}/recomendaciones?n=5
X-API-Key: <solo nombre de variable en el repo>
Authorization: Bearer <token temporal, no impreso>
```

Salida real, reducida a los campos que consume el portal:

```json
{
  "caso_1_sector_con_historial": {
    "sector": "tecnologia",
    "status": 200,
    "titulo": "Recomendado para empezar",
    "es_arranque": true,
    "pedidos": 0,
    "recomendaciones": [
      {
        "producto_id": 161,
        "nombre": "Portátil Vista Cristal 17",
        "razon": "Lo piden 5 de 6 empresas de tecnología",
        "origen": "sector"
      },
      {
        "producto_id": 162,
        "nombre": "Teclado Compacto Táctil BT",
        "razon": "Lo piden 5 de 6 empresas de tecnología",
        "origen": "sector"
      },
      {
        "producto_id": 163,
        "nombre": "SSD Portátil Nexo 1TB",
        "razon": "Lo piden 5 de 6 empresas de tecnología",
        "origen": "sector"
      },
      {
        "producto_id": 125,
        "nombre": "Arroz blanco panameño 1 kg",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      },
      {
        "producto_id": 126,
        "nombre": "Frijoles rojos panameños 1 lb",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      }
    ]
  },
  "caso_2_sector_sin_historial": {
    "sector": "salud",
    "status": 200,
    "titulo": "Recomendado para empezar",
    "es_arranque": true,
    "pedidos": 0,
    "recomendaciones": [
      {
        "producto_id": 161,
        "nombre": "Portátil Vista Cristal 17",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      },
      {
        "producto_id": 162,
        "nombre": "Teclado Compacto Táctil BT",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      },
      {
        "producto_id": 163,
        "nombre": "SSD Portátil Nexo 1TB",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      },
      {
        "producto_id": 125,
        "nombre": "Arroz blanco panameño 1 kg",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      },
      {
        "producto_id": 126,
        "nombre": "Frijoles rojos panameños 1 lb",
        "razon": "Muy pedido en la plataforma",
        "origen": "global"
      }
    ]
  }
}
```

Lo que demuestra esta salida:

- La empresa sin pedidos recibe `es_arranque: true` y el título «Recomendado para empezar».
- Las tres primeras tarjetas salen del agregado de su sector y la razón menciona solo conteos de empresas.
- El sector sin historial (`salud`) cae al respaldo global sin mezclar sectores.
- Cada tarjeta trae `producto_id`, nombre, imagen, precio, razón y origen; el portal la reutiliza para añadir al pedido.
