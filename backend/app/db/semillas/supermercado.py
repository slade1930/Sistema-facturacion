"""Bloques de supermercado. El sector se toma del nombre de este archivo."""

BLOQUES = {
    # NIDIA — objetivo: 4 productos.
    "NIDIA": {
        "categorias": [],
        "productos": [],
    },

    # JOSHUA — objetivo: 4 productos.
    "JOSHUA": {
        "categorias": [],
        "productos": [],
    },

    # JAVIER — objetivo: 4 productos.
    "JAVIER": {
        "categorias": [
            {"nombre": "Aceites y grasas", "descripcion": "Aceites y grasas comestibles de producci?n nacional."},
            {"nombre": "Lácteos", "descripcion": "Leche, yogurt y derivados lácteos de Panamá."},
            {"nombre": "Huevos", "descripcion": "Huevos frescos de granjas paname?as."},
        ],
        "productos": [
            {
                "categoria": "Aceites y grasas",
                "nombre": "Aceite vegetal panameño 1 L",
                "descripcion_corta": "Aceite vegetal de cocina elaborado en Panamá, para freír y aderezar platos t?picos. Botella de 1 litro.",
                "marca": "Sol de Chiriquí",
                "presentacion": "botella de 1 L",
                "precio_unidad": "2.45",
                "unidades_por_caja": 12,
                "permite_media_caja": True,
                "precio_media_caja": "14.70",
                "precio_caja": "29.40",
                "descuento_pct": "8.00",
                "aplica_itbms": False,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "48.00",
            },
            {
                "categoria": "Lácteos",
                "nombre": "Leche entera de finca panameña 1 L",
                "descripcion_corta": "Leche entera pasteurizada de ganado criado en Panamá. Envase de 1 litro.",
                "marca": "Valle Verde",
                "presentacion": "envase de 1 L",
                "precio_unidad": "1.35",
                "unidades_por_caja": 12,
                "permite_media_caja": True,
                "precio_media_caja": "8.10",
                "precio_caja": "16.20",
                "descuento_pct": "5.00",
                "aplica_itbms": False,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "60.00",
            },
            {
                "categoria": "Huevos",
                "nombre": "Huevos frescos panameños por docena",
                "descripcion_corta": "Docena de huevos frescos de gallina producidos en Panamá, tamaño mediano.",
                "marca": "Granja del Canal",
                "presentacion": "docena de 12 unidades",
                "precio_unidad": "3.60",
                "unidades_por_caja": 15,
                "permite_media_caja": True,
                "precio_media_caja": "28.80",
                "precio_caja": "54.00",
                "descuento_pct": "10.00",
                "aplica_itbms": False,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "30.00",
            },
            {
                "categoria": "Lácteos",
                "nombre": "Yogurt natural panameño 1 L",
                "descripcion_corta": "Yogurt natural elaborado en Panamá con leche local, sin azúcar añadida. Envase de 1 litro.",
                "marca": "Istmo Fresco",
                "presentacion": "envase de 1 L",
                "precio_unidad": "2.20",
                "unidades_por_caja": 12,
                "permite_media_caja": False,
                "precio_media_caja": None,
                "precio_caja": "26.40",
                "descuento_pct": "0.00",
                "aplica_itbms": False,
                "estado_activo": True,
                "imagen": None,
                "stock_inicial": "36.00",
            },
        ],
    },

    # ZEUS — objetivo: 4 productos.
    "ZEUS": {
        "categorias": [],
        "productos": [],
    },

    # HUGO — objetivo: 4 productos.
    "HUGO": {
        "categorias": [],
        "productos": [],
    },
}

# EJEMPLO (no cargar): copiar dentro de "productos" del bloque correspondiente.
# {
#     "categoria": "Bebidas",  # debe estar declarada en "categorias" del archivo
#     "nombre": "Agua de ejemplo con gas",
#     "sku": "(se genera automáticamente; no lo escribas)",
#     "descripcion_corta": "Botella de ejemplo para mostrar el formato.",
#     "marca": "Marca de ejemplo",
#     "presentacion": "botella de 1.5 L",
#     "precio_unidad": "1.20",  # se convierte a Decimal al validar
#     "unidades_por_caja": 12,
#     "permite_media_caja": True,
#     "precio_media_caja": "6.60",
#     "precio_caja": "13.20",
#     "descuento_pct": "5.00",
#     "aplica_itbms": True,
#     "estado_activo": True,
#     "imagen": None,  # solo None o "media/..."
#     "stock_inicial": "24.00",
# }
