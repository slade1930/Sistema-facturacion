"""Bloques de tecnología. El sector se toma del nombre de este archivo."""

BLOQUES = {
    # MOISES — objetivo: 4 productos.
    "MOISES": {
        "categorias": [
            {
                "nombre": "Laptops",
                "descripcion": "Equipos portátiles para trabajo creativo, desarrollo y oficina.",
            },
            {
                "nombre": "Periféricos",
                "descripcion": "Dispositivos de entrada inalámbricos y de escritorio.",
            },
            {
                "nombre": "Almacenamiento",
                "descripcion": "Unidades externas rápidas para respaldo y transferencia de datos.",
            },
        ],
        "productos": [
            {
                "categoria": "Laptops",
                "nombre": "Portátil Vista Cristal 17",
                "descripcion_corta": "Equipo portátil con panel translúcido táctil y lápiz digital para bocetos y presentaciones.",
                "marca": "VektorLab",
                "presentacion": "unidad en caja protectora",
                "precio_unidad": "1150.00",
                "unidades_por_caja": 4,
                "permite_media_caja": False,
                "precio_media_caja": None,
                "precio_caja": "4480.00",
                "descuento_pct": "0.00",
                "aplica_itbms": True,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "6.00",
            },
            {
                "categoria": "Periféricos",
                "nombre": "Teclado Compacto Táctil BT",
                "descripcion_corta": "Teclado mecánico compacto de baja latencia con conexión dual inalámbrica y cable.",
                "marca": "KronoKey",
                "presentacion": "unidad en caja individual",
                "precio_unidad": "68.00",
                "unidades_por_caja": 10,
                "permite_media_caja": True,
                "precio_media_caja": "310.00",
                "precio_caja": "590.00",
                "descuento_pct": "10.00",
                "aplica_itbms": True,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "25.00",
            },
            {
                "categoria": "Almacenamiento",
                "nombre": "SSD Portátil Nexo 1TB",
                "descripcion_corta": "Unidad de estado sólido externa USB-C de carcasa metálica disipadora para proyectos pesados.",
                "marca": "Dataloom",
                "presentacion": "unidad con cable USB-C",
                "precio_unidad": "89.90",
                "unidades_por_caja": 12,
                "permite_media_caja": False,
                "precio_media_caja": None,
                "precio_caja": "1020.00",
                "descuento_pct": "15.00",
                "aplica_itbms": True,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "18.00",
            },
            {
                "categoria": "Periféricos",
                "nombre": "Mouse Ergonómico Precisión Pro",
                "descripcion_corta": "Ratón inalámbrico de agarre contorneado con ajuste de DPI y batería recargable.",
                "marca": "KronoKey",
                "presentacion": "unidad en empaque sellado",
                "precio_unidad": "34.50",
                "unidades_por_caja": 20,
                "permite_media_caja": True,
                "precio_media_caja": "320.00",
                "precio_caja": "610.00",
                "descuento_pct": "0.00",
                "aplica_itbms": True,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "30.00",
            },
        ],
    },

    # ELIAN — objetivo: 4 productos.
    "ELIAN": {
        "categorias": [],
        "productos": [],
    },

    # IRVING — objetivo: 3 productos.
    "IRVING": {
        "categorias": [],
        "productos": [],
    },

    # ANTONY — objetivo: 3 productos.
    "ANTONY": {
        "categorias": [],
        "productos": [],
    },

    # MANUEL_VARGAS — objetivo: 3 productos.
    "MANUEL_VARGAS": {
        "categorias": [],
        "productos": [],
    },

    # ANDRES — objetivo: 3 productos.
    "ANDRES": {
        "categorias": [],
        "productos": [],
    },
}

# EJEMPLO (no cargar): copiar dentro de "productos" del bloque correspondiente.
# {
#     "categoria": "Accesorios",  # debe estar declarada en "categorias" del archivo
#     "nombre": "Cable de ejemplo de carga rápida",
#     "sku": "(se genera automáticamente; no lo escribas)",
#     "descripcion_corta": "Cable de ejemplo para mostrar el formato.",
#     "marca": "Marca de ejemplo",
#     "presentacion": "cable de 1 m",
#     "precio_unidad": "9.50",
#     "unidades_por_caja": 20,
#     "permite_media_caja": True,
#     "precio_media_caja": "90.00",
#     "precio_caja": "180.00",
#     "descuento_pct": "10.00",
#     "aplica_itbms": True,
#     "estado_activo": True,
#     "imagen": None,  # solo None o "media/..."
#     "stock_inicial": "15.00",
# }
