"""Comprobantes PDF: capa de datos, capa pura DGI y render de texto/HTML.

`construir_datos_comprobante` es la única fuente de datos del comprobante;
`generar_pdf_desde_datos` dibuja el PDF sin depender de ORM ni de settings;
`generar_pdf` une ambas capas y conserva el contrato histórico de la API.
El diseño y los cálculos siguen el patrón DGI de la carpeta de referencia,
usando exclusivamente ReportLab y la configuración actual de FastAPI.
"""

import logging
import re
import unicodedata
from datetime import date, datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from html import escape
from io import BytesIO
from pathlib import Path
from typing import Any, Mapping, Optional
from urllib.parse import quote, urlsplit, urlunsplit

from PIL import Image as ImagenPIL
from reportlab.graphics.barcode.qr import QrCodeWidget
from reportlab.graphics.shapes import Circle, Drawing, Line, Rect
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase.pdfmetrics import stringWidth
from reportlab.pdfgen import canvas
from reportlab.platypus import (
    BaseDocTemplate,
    Frame,
    Image,
    KeepTogether,
    NextPageTemplate,
    PageTemplate,
    Paragraph,
    Spacer,
    Table,
    TableStyle,
)

from app.core.config import settings
from app.services.numero_a_letras import (
    monto_a_letras_factura,
    total_en_letras as total_en_letras_dgi,
)
from app.services.totales import (
    CERO,
    TASA_ITBMS,
    calcular_monto_linea,
    calcular_totales,
)
from app.services.verificacion import (
    construir_url_verificacion,
    generar_codigo_verificacion as _generar_codigo_verificacion,
)
from app.utils.formatters import formato_fecha, formato_moneda, separar_ruc_dv
from app.utils.validators import a_decimal

logger = logging.getLogger(__name__)

CENTAVO = Decimal("0.01")
HELVETICA = "Helvetica"
HELVETICA_BOLD = "Helvetica-Bold"

ANCHO_PAGINA, ALTO_PAGINA = letter
MARGEN = 12 * mm
ANCHO_UTIL = ANCHO_PAGINA - 2 * MARGEN
ALTO_CABECERA = 16 * mm
ALTO_CABECERA_COMPACTA = 8 * mm
LADO_QR = 62
LADO_LOGO = 38
ANCHOS_ITEM = [1.0, 1.7, 7.3, 1.6, 1.8, 2.4, 2.3, 2.3, 2.3]
ANCHOS_ITEM = [ancho * ANCHO_UTIL / sum(ANCHOS_ITEM) for ancho in ANCHOS_ITEM]
COLOR_CABECERA = "#2F3B52"
COLOR_TABLA = "#324864"
COLOR_TINTA = colors.HexColor("#283240")
COLOR_SUAVE = colors.HexColor("#EDF1F6")
COLOR_BORDE = colors.HexColor("#C8D2DF")
COLOR_BLANCO = colors.white
COLOR_ROJO = colors.HexColor("#9A2B2B")
_CAMPOS_TOTALES = (
    "subtotal",
    "descuento_total",
    "base_gravada",
    "base_exenta",
    "itbms",
    "total",
)


def _campo(objeto: Any, clave: str, predeterminado: Any = None) -> Any:
    if isinstance(objeto, Mapping):
        valor = objeto.get(clave, predeterminado)
    else:
        valor = getattr(objeto, clave, predeterminado)
    return predeterminado if valor is None else valor


def _valor_enum(valor: Any) -> Any:
    return valor.value if hasattr(valor, "value") else valor


def _texto(valor: Any) -> str:
    valor = _valor_enum(valor)
    return "" if valor is None else str(valor)


def _escapar(valor: Any) -> str:
    return escape(_texto(valor))


def _redondear(valor: Decimal) -> Decimal:
    return valor.quantize(CENTAVO, rounding=ROUND_HALF_UP)


def _dinero(valor: Any) -> str:
    try:
        return formato_moneda(valor)
    except (ValueError, TypeError, InvalidOperation):
        return formato_moneda(CERO)


def _fecha_texto(valor: Any) -> str:
    if isinstance(valor, (date, datetime)):
        return formato_fecha(valor)
    return _texto(valor)


def _partir(texto: Any, ancho: float, tamano: float, fuente: str = HELVETICA) -> list[str]:
    lineas: list[str] = []
    for parrafo in _texto(texto).splitlines() or [""]:
        if not parrafo.strip():
            lineas.append("")
            continue
        actual: list[str] = []
        for palabra in parrafo.split():
            candidata = " ".join([*actual, palabra])
            if actual and stringWidth(candidata, fuente, tamano) > ancho:
                lineas.append(" ".join(actual))
                actual = [palabra]
            else:
                actual.append(palabra)
        lineas.append(" ".join(actual))
    return lineas


def _una_linea(
    texto: Any,
    ancho: float,
    tamano: float = 8,
    fuente: str = HELVETICA,
) -> str:
    resultado = _partir(texto, ancho, tamano, fuente)
    return resultado[0] if resultado else ""


def _color_hex(valor: Any, predeterminado: str = COLOR_CABECERA) -> str:
    texto = _texto(valor).strip()
    if not texto:
        return predeterminado
    texto = texto if texto.startswith("#") else f"#{texto}"
    return texto if re.fullmatch(r"#[0-9A-Fa-f]{6}", texto) else predeterminado


def _contraste(color: str) -> colors.Color:
    hexadecimal = _color_hex(color).lstrip("#")
    rojo = int(hexadecimal[0:2], 16)
    verde = int(hexadecimal[2:4], 16)
    azul = int(hexadecimal[4:6], 16)
    return COLOR_BLANCO if 0.299 * rojo + 0.587 * verde + 0.114 * azul < 160 else COLOR_TINTA


def _normalizar_archivo(valor: Any) -> str:
    texto = "".join(
        letra
        for letra in unicodedata.normalize("NFKD", _texto(valor))
        if not unicodedata.combining(letra)
    )
    texto = re.sub(r"[^A-Za-z0-9._ -]+", "_", texto)
    return re.sub(r"\s+", " ", texto).strip(" .") or "factura"


def nombre_archivo_pdf(datos: Any) -> str:
    """Nombre DGI (`SERIE_Cliente.pdf`) sin caracteres peligrosos."""
    serie = _normalizar_archivo(_campo(datos, "numero_serie", "SIN-SERIE"))
    cliente = _campo(datos, "cliente", None)
    nombre = _campo(cliente, "nombre", None) or _campo(
        datos, "cliente_nombre", "Cliente"
    )
    return f"{serie}_{_normalizar_archivo(nombre)}.pdf"


def texto_qr(datos: Any) -> str:
    """Contenido legible del QR cuando no hay URL de verificación pública."""
    codigo = _campo(datos, "codigo_verificacion", None) or _campo(datos, "cufe", "")
    partes = [
        "FACTURA",
        f"Serie: {_campo(datos, 'numero_serie', '')}",
        f"Fecha: {_fecha_texto(_campo(datos, 'fecha', ''))}",
        f"Cliente: {_campo(_campo(datos, 'cliente', {}), 'nombre', _campo(datos, 'cliente_nombre', ''))}",
        f"Total: {_dinero(_campo(datos, 'total', CERO))}",
        f"Codigo: {codigo}",
    ]
    url = _campo(datos, "url_verificacion", "")
    if url:
        partes.append(f"Verificar: {url}")
    return "\n".join(parte for parte in partes if parte)


def _base_url_publica() -> str:
    return _texto(_campo(settings, "FACTURA_VERIFICACION_BASE_URL", "")).strip()


def _url_verificacion_publica(datos: Any) -> str:
    url = _texto(_campo(datos, "url_verificacion", "")).strip()
    if url:
        return url
    codigo = _campo(datos, "codigo_verificacion", None) or _campo(datos, "cufe", "")
    return construir_url_verificacion(
        _texto(_campo(datos, "numero_serie", "")),
        _texto(codigo),
        base_url=_base_url_publica(),
    )


def _crear_qr_verificacion(datos: Any) -> Drawing:
    contenido = _url_verificacion_publica(datos)
    codigo = QrCodeWidget(contenido)
    limites = codigo.getBounds()
    ancho = limites[2] - limites[0]
    alto = limites[3] - limites[1]
    dibujo = Drawing(LADO_QR, LADO_QR)
    dibujo.add(codigo)
    dibujo.transform = [
        LADO_QR / ancho,
        0,
        0,
        LADO_QR / alto,
        -limites[0] * LADO_QR / ancho,
        -limites[1] * LADO_QR / alto,
    ]
    dibujo.__setattr__("_es_qr", True)
    return dibujo


def _rutas_logo(ruta: str) -> list[Path]:
    candidatos = [Path(ruta)]
    if not candidatos[0].is_absolute():
        candidatos.append(Path(__file__).resolve().parents[2] / ruta)
    return candidatos


def _logo_legible(ruta: Path) -> bool:
    try:
        with ImagenPIL.open(ruta) as imagen:
            imagen.verify()
        with ImagenPIL.open(ruta) as imagen:
            imagen.load()
        return True
    except Exception:
        return False


def _cargar_logo(ruta_logo: Any) -> Optional[Image]:
    if ruta_logo is None or not _texto(ruta_logo).strip():
        return None
    nombre = Path(_texto(ruta_logo)).name or "logo"
    try:
        ruta = Path(_texto(ruta_logo)).expanduser()
        if not ruta.is_absolute():
            base_backend = Path(__file__).resolve().parents[2]
            candidatos = [ruta, Path.cwd() / ruta, base_backend / ruta]
            ruta = next((c for c in candidatos if c.is_file()), candidatos[0])
        if not ruta.is_file():
            logger.warning("Logo no encontrado (%s); PDF sin logo.", nombre)
            return None
        if not _logo_legible(ruta):
            logger.warning("Logo ilegible; se omite en el PDF.")
            return None
        from reportlab.lib.utils import ImageReader

        lector = ImageReader(str(ruta))
        ancho_px, alto_px = lector.getSize()
        if ancho_px <= 0 or alto_px <= 0:
            logger.warning("Logo sin dimensiones (%s); PDF sin logo.", nombre)
            return None
        escala = min(30 * mm / ancho_px, 18 * mm / alto_px, 1.0)
        return Image(str(ruta), width=ancho_px * escala, height=alto_px * escala)
    except Exception:
        logger.warning("No se pudo cargar el logo (%s); PDF sin logo.", nombre)
        return None


def _campo_factura(factura: Any, clave: str, predeterminado: Any = None) -> Any:
    return _campo(factura, clave, predeterminado)


def _resolver_codigo_verificacion(
    factura: Any,
    numero_serie: str,
    total: Decimal,
    cliente_ruc: str,
    explicito: Optional[str],
) -> str:
    """Prioridad: parámetro explícito > campo persistido > HMAC generado."""
    if explicito:
        return _texto(explicito)
    guardado = _campo(factura, "codigo_verificacion")
    if guardado:
        return _texto(guardado)
    return _generar_codigo_verificacion(numero_serie, total, cliente_ruc or "")


def _totales_de(factura: Any, lineas: list[dict[str, Any]]) -> dict[str, Decimal]:
    guardados = {clave: _campo(factura, clave) for clave in _CAMPOS_TOTALES}
    if all(valor is not None for valor in guardados.values()):
        return {clave: Decimal(str(valor)) for clave, valor in guardados.items()}
    return calcular_totales(lineas, _campo(factura, "portes", CERO))


def construir_datos_comprobante(
    factura: Any,
    *,
    configuracion: Any = None,
    codigo_verificacion: Optional[str] = None,
    total_en_letras: Optional[str] = None,
) -> dict[str, Any]:
    """Fuente única de datos para texto, HTML y PDF con formato DGI."""
    cfg = configuracion or {}
    ruc_empresa = _texto(_campo(cfg, "empresa_ruc", ""))
    _, dv_empresa = separar_ruc_dv(ruc_empresa)
    cliente_ruc = _texto(_campo_factura(factura, "cliente_ruc", ""))
    _, dv_cliente = separar_ruc_dv(cliente_ruc)

    lineas: list[dict[str, Any]] = []
    for orden, linea in enumerate(
        _campo_factura(factura, "lineas", []) or [], start=1
    ):
        descripcion = _texto(_campo(linea, "descripcion", ""))
        cantidad = a_decimal(_campo(linea, "cantidad", CERO), "cantidad")
        precio_unitario = a_decimal(
            _campo(linea, "precio_unitario", CERO), "precio_unitario"
        )
        descuento_pct = a_decimal(
            _campo(linea, "descuento_pct", CERO), "descuento_pct"
        )
        monto_crudo = _campo(linea, "monto", None)
        monto = a_decimal(monto_crudo, "monto") if monto_crudo is not None else None
        monto_para_totales = (
            monto
            if monto is not None
            else calcular_monto_linea(
                {
                    "cantidad": cantidad,
                    "precio_unitario": precio_unitario,
                    "descuento_pct": descuento_pct,
                    "cobrar_por": _campo(linea, "cobrar_por", "unidad"),
                    "precio_unidad": _campo(linea, "precio_unidad", None),
                }
            )
        )
        gravada = bool(_campo(linea, "gravada", True))
        numero = _campo(linea, "orden", orden) or orden
        lineas.append(
            {
                "numero": numero,
                "orden": numero,
                "descripcion": descripcion,
                "codigo_barras": _texto(_campo(linea, "codigo_barras", "")),
                "categoria": _texto(_campo(linea, "categoria", "")),
                "cantidad": cantidad,
                "cantidad_fmt": formato_moneda(cantidad),
                "precio_unitario": precio_unitario,
                "precio_fmt": formato_moneda(precio_unitario),
                "descuento_pct": descuento_pct,
                "gravada": gravada,
                "monto": monto_para_totales,
                "monto_fmt": formato_moneda(monto_para_totales),
                "unidad": (
                    "caja"
                    if _texto(_valor_enum(_campo(linea, "cobrar_por", "unidad")))
                    .lower()
                    .startswith("caja")
                    else "und"
                ),
                "itbms": _redondear(monto_para_totales * TASA_ITBMS)
                if gravada
                else CERO,
            }
        )

    totales = _totales_de(factura, lineas)
    estado = _texto(_valor_enum(_campo_factura(factura, "estado", "")))
    numero_serie = _texto(_campo_factura(factura, "numero_serie", ""))
    codigo = _resolver_codigo_verificacion(
        factura,
        numero_serie,
        totales["total"],
        cliente_ruc,
        codigo_verificacion,
    )
    fecha = _campo_factura(factura, "fecha", None)
    fecha_creacion = _campo_factura(factura, "fecha_creacion", None)
    texto_total = total_en_letras or monto_a_letras_factura(totales["total"])
    portes = _campo_factura(factura, "portes", CERO)

    datos: dict[str, Any] = {
        "empresa": {
            "nombre": _texto(_campo(cfg, "empresa_nombre", "")),
            "ruc": ruc_empresa,
            "dv": dv_empresa,
            "direccion": _texto(_campo(cfg, "empresa_direccion", "")),
            "correo": _texto(_campo(cfg, "empresa_correo", "")),
            "telefono": _texto(_campo(cfg, "empresa_telefono", "")),
            "logo": _campo(cfg, "logo", ""),
            "color_cabecera": _texto(
                _campo(cfg, "color_principal", "")
                or _campo(cfg, "color_barra_factura", "")
            ),
            "color_tabla": _texto(_campo(cfg, "color_tabla", "")),
        },
        "numero_serie": numero_serie,
        "codigo_verificacion": codigo,
        "fecha": formato_fecha(fecha) if fecha is not None else "",
        "fecha_creacion": (
            formato_fecha(fecha_creacion)
            if isinstance(fecha_creacion, (date, datetime))
            else _texto(fecha_creacion)
        ),
        "cliente": {
            "nombre": _texto(_campo_factura(factura, "cliente_nombre", "")),
            "ruc": cliente_ruc,
            "dv": dv_cliente,
            "direccion": _texto(_campo_factura(factura, "cliente_direccion", "")),
            "telefono": _texto(_campo_factura(factura, "cliente_telefono", "")),
            "correo": _texto(_campo_factura(factura, "cliente_correo", "")),
            "mostrar_ruc": bool(_campo_factura(factura, "mostrar_ruc", True)),
        },
        "cliente_nombre": _texto(_campo_factura(factura, "cliente_nombre", "")),
        "cliente_ruc": cliente_ruc,
        "cliente_dv": dv_cliente,
        "cliente_direccion": _texto(_campo_factura(factura, "cliente_direccion", "")),
        "sucursal": _texto(_campo_factura(factura, "sucursal", "")),
        "vendedor": _texto(_campo_factura(factura, "vendedor", "")),
        "orden_compra": _texto(_campo_factura(factura, "orden_compra", "")),
        "condicion_pago": _texto(
            _valor_enum(_campo_factura(factura, "condicion_pago", ""))
        ),
        "notas": _texto(_campo_factura(factura, "notas", "")),
        "estado": estado,
        "lineas": lineas,
        "totales": {clave: totales[clave] for clave in _CAMPOS_TOTALES},
        "totales_fmt": {
            clave: formato_moneda(totales[clave]) for clave in _CAMPOS_TOTALES
        },
        "portes": portes,
        "portes_fmt": formato_moneda(portes),
        "total_en_letras": texto_total,
        "total_en_letras_dgi": total_en_letras_dgi(totales["total"]),
        "config": {
            "color_principal": _texto(_campo(cfg, "color_principal", "")),
            "color_barra_factura": _texto(_campo(cfg, "color_barra_factura", "")),
            "color_tabla": _texto(_campo(cfg, "color_tabla", "")),
            "mostrar_ruc": bool(_campo(cfg, "mostrar_ruc", True)),
            "url_web": _texto(_campo(cfg, "url_web", "")),
            "leyenda_autorizacion": _texto(
                _campo(cfg, "leyenda_autorizacion", "Proveedor autorizado por la DGI")
            ),
            "datos_bancarios": _texto(_campo(cfg, "datos_bancarios", "")),
            "notas_predeterminadas": _texto(_campo(cfg, "notas_predeterminadas", "")),
        },
        "moneda": "USD",
        "cufe": codigo,
        "protocolo": f"{numero_serie}-{codigo}" if numero_serie else codigo,
        "url_web": _texto(_campo(cfg, "url_web", "")),
        "datos_bancarios": _texto(_campo(cfg, "datos_bancarios", "")),
        "notas_predeterminadas": _texto(_campo(cfg, "notas_predeterminadas", "")),
        "anulada": estado.lower() == "anulada",
    }
    datos["url_verificacion"] = _url_verificacion_publica(datos)
    return datos


def _linea_normalizada(linea: Any, indice: int) -> dict[str, Any]:
    if not isinstance(linea, Mapping):
        fuente = {
            clave: _campo(linea, clave, None)
            for clave in (
                "numero",
                "orden",
                "descripcion",
                "codigo_barras",
                "categoria",
                "cantidad",
                "precio_unitario",
                "precio_unidad",
                "descuento_pct",
                "descuento_unitario",
                "unidad",
                "cobrar_por",
                "gravada",
                "monto",
                "itbms",
                "valor_item",
            )
        }
    else:
        fuente = linea

    cantidad = a_decimal(_campo(fuente, "cantidad", 1), "cantidad")
    precio = a_decimal(_campo(fuente, "precio_unitario", CERO), "precio_unitario")
    descuento_pct = a_decimal(_campo(fuente, "descuento_pct", CERO), "descuento_pct")
    monto_crudo = _campo(fuente, "monto", None)
    monto = (
        a_decimal(monto_crudo, "monto")
        if monto_crudo is not None
        else calcular_monto_linea(
            {
                "cantidad": cantidad,
                "precio_unitario": precio,
                "descuento_pct": descuento_pct,
                "cobrar_por": _campo(fuente, "cobrar_por", "unidad"),
                "precio_unidad": _campo(fuente, "precio_unidad", None),
                "gravada": _campo(fuente, "gravada", True),
            }
        )
    )
    gravada = bool(_campo(fuente, "gravada", True))
    itbms_crudo = _campo(fuente, "itbms", None)
    itbms = (
        a_decimal(itbms_crudo, "itbms")
        if itbms_crudo is not None
        else (_redondear(monto * TASA_ITBMS) if gravada else CERO)
    )
    descuento_crudo = _campo(fuente, "descuento_unitario", None)
    descuento_unitario = (
        a_decimal(descuento_crudo, "descuento_unitario")
        if descuento_crudo is not None
        else _redondear(precio * descuento_pct / Decimal("100"))
    )
    valor_crudo = _campo(fuente, "valor_item", None)
    unidad_crudo = _campo(fuente, "unidad", None)
    if unidad_crudo is None:
        cobrar = _texto(_valor_enum(_campo(fuente, "cobrar_por", "unidad"))).lower()
        unidad = "caja" if cobrar.startswith("caja") else "und"
    else:
        unidad = _texto(unidad_crudo)

    return {
        "numero": _campo(fuente, "numero", None)
        or _campo(fuente, "orden", indice),
        "descripcion": _texto(_campo(fuente, "descripcion", "")),
        "codigo_barras": _texto(_campo(fuente, "codigo_barras", "")),
        "categoria": _texto(_campo(fuente, "categoria", "")),
        "cantidad": cantidad,
        "unidad": unidad,
        "precio_unitario": precio,
        "descuento_unitario": descuento_unitario,
        "monto": monto,
        "itbms": itbms,
        "valor_item": (
            a_decimal(valor_crudo, "valor_item")
            if valor_crudo is not None
            else _redondear(monto + itbms)
        ),
        "gravada": gravada,
    }


def _cuadrar_lineas(lineas: list[dict[str, Any]], totales: dict[str, Any]) -> None:
    if not lineas:
        return
    diferencia_base = _redondear(
        totales["base_gravada"]
        + totales["base_exenta"]
        - sum((linea["monto"] for linea in lineas), CERO)
    )
    diferencia_itbms = _redondear(
        totales["itbms"] - sum((linea["itbms"] for linea in lineas), CERO)
    )
    if not diferencia_base and not diferencia_itbms:
        return
    indicadores = [
        indice for indice, linea in enumerate(lineas) if linea["gravada"]
    ] or list(range(len(lineas)))
    indice = indicadores[-1]
    linea = lineas[indice]
    linea["monto"] = _redondear(linea["monto"] + diferencia_base)
    linea["itbms"] = _redondear(linea["itbms"] + diferencia_itbms)
    linea["valor_item"] = _redondear(linea["monto"] + linea["itbms"])


def _normalizar_para_dgi(datos: Any) -> dict[str, Any]:
    datos = datos if datos is not None else {}
    empresa = _campo(datos, "empresa", None)
    if empresa is None:
        empresa = _campo(datos, "emisor", None)
    if not isinstance(empresa, Mapping):
        empresa = {
            "nombre": _campo(empresa, "nombre", None)
            or _campo(datos, "empresa_nombre", ""),
            "ruc": _campo(empresa, "ruc", None) or _campo(datos, "empresa_ruc", ""),
            "dv": _campo(empresa, "dv", ""),
            "direccion": _campo(empresa, "direccion", None)
            or _campo(datos, "empresa_direccion", ""),
            "correo": _campo(empresa, "correo", None)
            or _campo(datos, "empresa_correo", ""),
            "telefono": _campo(empresa, "telefono", None)
            or _campo(datos, "empresa_telefono", ""),
        }

    cliente = _campo(datos, "cliente", None)
    if not isinstance(cliente, Mapping):
        cliente = {
            "nombre": _campo(cliente, "nombre", None)
            or _campo(datos, "cliente_nombre", ""),
            "ruc": _campo(cliente, "ruc", None) or _campo(datos, "cliente_ruc", ""),
            "dv": _campo(cliente, "dv", None) or _campo(datos, "cliente_dv", ""),
            "direccion": _campo(cliente, "direccion", None)
            or _campo(datos, "cliente_direccion", ""),
        }

    config = _campo(datos, "config", None)
    if not isinstance(config, Mapping):
        config = {}

    totales_origen = _campo(datos, "totales", None)
    if not isinstance(totales_origen, Mapping):
        totales_origen = datos
    totales = {
        clave: a_decimal(_campo(totales_origen, clave, CERO), clave)
        for clave in _CAMPOS_TOTALES
    }
    totales["portes"] = a_decimal(
        _campo(datos, "portes", _campo(totales_origen, "portes", CERO)), "portes"
    )

    lineas = [
        _linea_normalizada(linea, indice)
        for indice, linea in enumerate(_campo(datos, "lineas", []) or [], start=1)
    ]
    _cuadrar_lineas(lineas, totales)

    ruc, dv = separar_ruc_dv(_campo(empresa, "ruc", ""))
    color_cabecera = _color_hex(
        _campo(config, "color_cabecera", None)
        or _campo(empresa, "color_cabecera", None)
        or _campo(config, "color_principal", None)
        or _campo(datos, "color_principal", None),
        COLOR_CABECERA,
    )
    color_tabla = _color_hex(
        _campo(config, "color_tabla", None)
        or _campo(empresa, "color_tabla", None)
        or _campo(config, "color_barra_factura", None),
        color_cabecera,
    )
    estado = _texto(_valor_enum(_campo(datos, "estado", "")))
    anulada_cruda = _campo(datos, "anulada", None)
    anulada = (
        bool(anulada_cruda)
        if anulada_cruda is not None
        else estado.strip().lower() == "anulada"
    )
    condicion_pago = _texto(_valor_enum(_campo(datos, "condicion_pago", "contado")))
    cliente_ruc = _texto(_campo(cliente, "ruc", ""))
    return {
        "numero_serie": _texto(
            _campo(datos, "numero_serie", None) or _campo(datos, "serie", "")
        ),
        "codigo_verificacion": _texto(
            _campo(datos, "codigo_verificacion", None) or _campo(datos, "cufe", "")
        ),
        "cufe": _texto(_campo(datos, "cufe", None) or _campo(datos, "codigo_verificacion", "")),
        "protocolo": _texto(
            _campo(datos, "protocolo", None)
            or f"{_campo(datos, 'numero_serie', '')}-{_campo(datos, 'codigo_verificacion', '')}"
        ),
        "fecha": _fecha_texto(_campo(datos, "fecha", "")),
        "fecha_vencimiento": _fecha_texto(_campo(datos, "fecha_vencimiento", "")),
        "cliente_nombre": _texto(_campo(cliente, "nombre", "")),
        "cliente_ruc": cliente_ruc,
        "cliente_dv": _texto(_campo(cliente, "dv", None) or separar_ruc_dv(cliente_ruc)[1]),
        "cliente_direccion": _texto(_campo(cliente, "direccion", "")),
        "tipo_receptor": (
            "Contribuyente" if cliente_ruc and cliente_ruc.lower() != "n/a" else "Consumidor final"
        ),
        "condicion_pago": condicion_pago.capitalize() if condicion_pago else "Contado",
        "vendedor": _texto(_campo(datos, "vendedor", "")),
        "punto_facturacion": _texto(
            _campo(datos, "punto_facturacion", None) or _campo(datos, "sucursal", "")
        ),
        "empresa_nombre": _texto(_campo(empresa, "nombre", "")),
        "empresa_ruc": ruc,
        "empresa_dv": _texto(_campo(empresa, "dv", None) or dv),
        "direccion": _texto(_campo(empresa, "direccion", "")),
        "correo": _texto(_campo(empresa, "correo", "")),
        "telefono": _texto(_campo(empresa, "telefono", "")),
        "totales": totales,
        "lineas": lineas,
        "observaciones": _texto(
            _campo(datos, "observaciones", None)
            or _campo(datos, "notas", None)
            or _campo(datos, "notas_predeterminadas", "")
        ),
        "datos_bancarios": _texto(
            _campo(datos, "datos_bancarios", None)
            or _campo(config, "datos_bancarios", "")
        ),
        "url_verificacion": _texto(_campo(datos, "url_verificacion", "")),
        "url_web": _texto(
            _campo(datos, "url_web", None) or _campo(config, "url_web", "")
        ),
        "moneda": _texto(_campo(datos, "moneda", "USD")),
        "leyenda_autorizacion": _texto(
            _campo(datos, "leyenda_autorizacion", None)
            or _campo(config, "leyenda_autorizacion", "Proveedor autorizado por la DGI")
        ),
        "titulo": _texto(_campo(datos, "titulo", "Comprobante auxiliar de facturación DGI")),
        "color_cabecera": color_cabecera,
        "color_tabla": color_tabla,
        "total_letras": _texto(
            _campo(datos, "total_en_letras", None)
            or _campo(datos, "total_letras", "")
        ),
        "total_letras_dgi": _texto(
            _campo(datos, "total_en_letras_dgi", None)
            or _campo(datos, "total_letras_dgi", "")
        ),
        "anulada": anulada,
        "logo_bytes": _campo(empresa, "logo_bytes", None) or _campo(datos, "logo_bytes", None),
    }


def _estilo(nombre: str, **propiedades: Any) -> ParagraphStyle:
    opciones: dict[str, Any] = {
        "fontName": HELVETICA,
        "fontSize": 8,
        "leading": 10,
        "textColor": COLOR_TINTA,
        "alignment": TA_LEFT,
    }
    opciones.update(propiedades)
    return ParagraphStyle(nombre, **opciones)


def _icono_empresa() -> Drawing:
    dibujo = Drawing(LADO_LOGO, LADO_LOGO)
    dibujo.add(Rect(0, 0, LADO_LOGO, LADO_LOGO, fillColor=COLOR_BLANCO, strokeColor=None))
    dibujo.add(Circle(LADO_LOGO / 2, LADO_LOGO / 2, LADO_LOGO / 2 - 2, fillColor=COLOR_CABECERA, strokeColor=None))
    dibujo.add(Line(8, 12, LADO_LOGO - 8, LADO_LOGO - 12, strokeColor=COLOR_BLANCO, strokeWidth=1.4))
    dibujo.add(Line(LADO_LOGO - 8, 12, 8, LADO_LOGO - 12, strokeColor=COLOR_BLANCO, strokeWidth=1.4))
    return dibujo


def _logo_flowable(normalizado: dict[str, Any], logo: Any = None) -> Any:
    if logo is not None:
        return logo
    contenido = normalizado.get("logo_bytes")
    if contenido:
        try:
            with ImagenPIL.open(BytesIO(contenido)) as imagen:
                imagen.load()
                ancho, alto = imagen.size
            imagen = Image(BytesIO(contenido))
            factor = min(LADO_LOGO / ancho, LADO_LOGO / alto)
            imagen.drawWidth = ancho * factor
            imagen.drawHeight = alto * factor
            return imagen
        except (OSError, ValueError, TypeError):
            logger.warning("Logo ilegible; se omite en el PDF.")
    return _icono_empresa()


class LienzoNumerado(canvas.Canvas):
    def __init__(self, *args: Any, anulada: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._paginas: list[int] = []
        self._anulada = anulada

    def showPage(self) -> None:
        self._paginas.append(self._pageNumber)
        super().showPage()

    def save(self) -> None:
        total = len(self._paginas)
        original = self._paginas[:]
        self._paginas = []
        for numero in original:
            self.saveState()
            self.setFont(HELVETICA, 7)
            self.setFillColor(COLOR_TINTA)
            self.drawString(
                MARGEN,
                MARGEN,
                _una_linea("Sistema de Facturación · Documento auxiliar DGI", ANCHO_UTIL * 0.7, 7),
            )
            self.drawRightString(
                ANCHO_PAGINA - MARGEN,
                MARGEN,
                f"Página {numero} de {total}",
            )
            if self._anulada:
                self.saveState()
                self.setFillColor(colors.Color(0.62, 0.12, 0.12, alpha=0.14))
                self.translate(ANCHO_PAGINA / 2, ALTO_PAGINA / 2)
                self.rotate(32)
                self.setFont(HELVETICA_BOLD, 52)
                self.drawCentredString(0, 0, "ANULADA")
                self.restoreState()
            self.restoreState()
            super().showPage()
        super().save()


class PlantillaComprobante(BaseDocTemplate):
    def __init__(self, *args: Any, anulada: bool = False, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self.anulada = anulada

    def afterFlowable(self, flowable: Any) -> None:
        if isinstance(flowable, Spacer) and getattr(flowable, "_dgi_salto", False):
            self.handle_nextPageTemplate("compacta")


def _cabecera(canvas_doc: Any, doc: Any) -> None:
    canvas_doc.saveState()
    canvas_doc.setFillColor(colors.HexColor(doc.color_cabecera))
    canvas_doc.rect(
        MARGEN,
        ALTO_PAGINA - MARGEN - ALTO_CABECERA,
        ANCHO_UTIL,
        ALTO_CABECERA,
        stroke=0,
        fill=1,
    )
    logo = doc.logo or _icono_empresa()
    logo.drawOn(canvas_doc, MARGEN + 2 * mm, ALTO_PAGINA - MARGEN - ALTO_CABECERA + 2 * mm)
    base_texto = MARGEN + LADO_LOGO + 5 * mm
    canvas_doc.setFillColor(COLOR_BLANCO)
    canvas_doc.setFont(HELVETICA_BOLD, 12)
    canvas_doc.drawString(
        base_texto,
        ALTO_PAGINA - MARGEN - 7 * mm,
        _una_linea(doc.empresa_nombre, ANCHO_UTIL * 0.55, 12, HELVETICA_BOLD),
    )
    canvas_doc.setFont(HELVETICA, 7)
    ruc = f"RUC: {doc.empresa_ruc}" + (f"-{doc.empresa_dv}" if doc.empresa_dv else "")
    canvas_doc.drawString(
        base_texto,
        ALTO_PAGINA - MARGEN - 11 * mm,
        _una_linea(f"{ruc} · {doc.direccion}", ANCHO_UTIL * 0.55, 7),
    )
    canvas_doc.drawRightString(
        ANCHO_PAGINA - MARGEN - 3 * mm,
        ALTO_PAGINA - MARGEN - 6 * mm,
        "COMPROBANTE AUXILIAR DE FACTURACIÓN DGI",
    )
    canvas_doc.setFont(HELVETICA_BOLD, 9)
    canvas_doc.drawRightString(
        ANCHO_PAGINA - MARGEN - 3 * mm,
        ALTO_PAGINA - MARGEN - 11 * mm,
        _texto(doc.numero_serie),
    )
    canvas_doc.setFont(HELVETICA, 7)
    canvas_doc.drawRightString(
        ANCHO_PAGINA - MARGEN - 3 * mm,
        ALTO_PAGINA - MARGEN - 14 * mm,
        doc.leyenda_autorizacion,
    )
    canvas_doc.restoreState()


def _cabecera_compacta(canvas_doc: Any, doc: Any) -> None:
    canvas_doc.saveState()
    canvas_doc.setFillColor(colors.HexColor(doc.color_cabecera))
    canvas_doc.rect(
        MARGEN,
        ALTO_PAGINA - MARGEN - ALTO_CABECERA_COMPACTA,
        ANCHO_UTIL,
        ALTO_CABECERA_COMPACTA,
        stroke=0,
        fill=1,
    )
    canvas_doc.setFillColor(COLOR_BLANCO)
    canvas_doc.setFont(HELVETICA_BOLD, 9)
    canvas_doc.drawString(
        MARGEN + 3 * mm,
        ALTO_PAGINA - MARGEN - 5 * mm,
        _una_linea(doc.empresa_nombre, ANCHO_UTIL * 0.5, 9, HELVETICA_BOLD),
    )
    canvas_doc.drawRightString(
        ANCHO_PAGINA - MARGEN - 3 * mm,
        ALTO_PAGINA - MARGEN - 5 * mm,
        f"{_texto(doc.numero_serie)} · {_texto(doc.fecha)}",
    )
    canvas_doc.restoreState()


def _bloque_encabezado() -> Spacer:
    return Spacer(1, 4 * mm)


def _bloque_receptor_y_meta(normalizado: dict[str, Any]) -> Table:
    estilo = _estilo("dgi-cuerpo", fontSize=7.5, leading=9.5)
    etiqueta = _estilo("dgi-etiqueta", fontSize=6.8, leading=8.5, textColor=COLOR_SUAVE)
    valor = _estilo("dgi-valor", fontSize=7.5, leading=9.5, fontName=HELVETICA_BOLD)
    ruc = normalizado["cliente_ruc"]
    if ruc and ruc.lower() != "n/a":
        ruc = f"{ruc}-{normalizado['cliente_dv']}" if normalizado["cliente_dv"] else ruc
    receptor = [
        Paragraph("<b>RECEPTOR</b>", _estilo("dgi-titulo", fontSize=8, textColor=COLOR_SUAVE)),
        Paragraph(f"Tipo: {_escapar(normalizado['tipo_receptor'])}", estilo),
        Paragraph(f"Nombre: {_escapar(normalizado['cliente_nombre'])}", estilo),
        Paragraph(f"RUC: {_escapar(ruc)}", valor),
        Paragraph(f"Dirección: {_escapar(normalizado['cliente_direccion'])}", estilo),
    ]
    meta = [
        Paragraph("<b>DATOS DEL COMPROBANTE</b>", _estilo("dgi-titulo2", fontSize=8, textColor=COLOR_SUAVE)),
        Paragraph(f"Folio: {_escapar(normalizado['numero_serie'])}", valor),
        Paragraph(f"Fecha: {_escapar(normalizado['fecha'])}", estilo),
        Paragraph(f"Vencimiento: {_escapar(normalizado['fecha_vencimiento']) or '—'}", estilo),
        Paragraph(f"Punto de facturación: {_escapar(normalizado['punto_facturacion']) or '—'}", estilo),
        Paragraph(f"Vendedor: {_escapar(normalizado['vendedor']) or '—'}", estilo),
        Paragraph(f"Condición de pago: {_escapar(normalizado['condicion_pago'])} / {_escapar(normalizado['moneda'])}", estilo),
        Paragraph(f"Código de verificación: {_escapar(normalizado['codigo_verificacion'])}", valor),
        Paragraph(f"Protocolo: {_escapar(normalizado['protocolo'])}", estilo),
        Paragraph(f"CUFE: {_escapar(normalizado['cufe'])}", estilo),
    ]
    tabla = Table(
        [[receptor, meta]],
        colWidths=[ANCHO_UTIL * 0.45, ANCHO_UTIL * 0.55],
        hAlign="LEFT",
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7F9FC")),
                ("BOX", (0, 0), (-1, -1), 0.5, COLOR_BORDE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tabla


def _tabla_items(normalizado: dict[str, Any]) -> Table:
    encabezado = _estilo(
        "dgi-cabecera-tabla",
        fontSize=6.8,
        leading=8,
        fontName=HELVETICA_BOLD,
        textColor=_contraste(normalizado["color_tabla"]),
        alignment=TA_CENTER,
    )
    cuerpo = _estilo("dgi-item", fontSize=6.8, leading=8.5)
    numero = _estilo("dgi-numero", fontSize=6.8, leading=8.5, alignment=TA_CENTER)
    datos = [
        [
            Paragraph("#", encabezado),
            Paragraph("CÓDIGO", encabezado),
            Paragraph("DESCRIPCIÓN", encabezado),
            Paragraph("CANT.", encabezado),
            Paragraph("UNID.", encabezado),
            Paragraph("P. UNIT.", encabezado),
            Paragraph("DESC.", encabezado),
            Paragraph("ITBMS", encabezado),
            Paragraph("VALOR", encabezado),
        ]
    ]
    for linea in normalizado["lineas"]:
        datos.append(
            [
                Paragraph(_escapar(linea["numero"]), numero),
                Paragraph(_escapar(_una_linea(linea["codigo_barras"] or linea["categoria"], 14)), cuerpo),
                Paragraph(_escapar(linea["descripcion"]), cuerpo),
                Paragraph(_escapar(linea["cantidad"]), numero),
                Paragraph(_escapar(linea["unidad"]), numero),
                Paragraph(_escapar(_dinero(linea["precio_unitario"])), cuerpo),
                Paragraph(_escapar(_dinero(linea["descuento_unitario"])), cuerpo),
                Paragraph(_escapar(_dinero(linea["itbms"])), cuerpo),
                Paragraph(_escapar(_dinero(linea["valor_item"])), cuerpo),
            ]
        )
    tabla = Table(datos, colWidths=ANCHOS_ITEM, repeatRows=1, hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(normalizado["color_tabla"])),
                ("TEXTCOLOR", (0, 0), (-1, 0), _contraste(normalizado["color_tabla"])),
                ("GRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("ALIGN", (3, 1), (-1, -1), "RIGHT"),
                ("ALIGN", (0, 0), (0, -1), "CENTER"),
                ("ALIGN", (4, 1), (4, -1), "CENTER"),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [COLOR_BLANCO, COLOR_SUAVE]),
                ("LEFTPADDING", (0, 0), (-1, -1), 2.5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2.5),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tabla


def _fila_valor_total(normalizado: dict[str, Any]) -> Table:
    total = sum((linea["valor_item"] for linea in normalizado["lineas"]), CERO)
    tabla = Table(
        [[
            Paragraph("VALOR TOTAL DEL COMPROBANTE", _estilo("dgi-total-titulo", fontName=HELVETICA_BOLD, fontSize=8, textColor=COLOR_BLANCO)),
            Paragraph(_dinero(total), _estilo("dgi-total-valor", fontName=HELVETICA_BOLD, fontSize=9, textColor=COLOR_BLANCO, alignment=TA_RIGHT)),
        ]],
        colWidths=[ANCHO_UTIL * 0.75, ANCHO_UTIL * 0.25],
        hAlign="RIGHT",
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor(normalizado["color_cabecera"])),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tabla


def _desglose_itbms(normalizado: dict[str, Any]) -> Table:
    totales = normalizado["totales"]
    gravada = totales["base_gravada"]
    exenta = totales["base_exenta"]
    itbms = totales["itbms"]
    encabezado = _estilo("dgi-itbms-cab", fontName=HELVETICA_BOLD, fontSize=7, textColor=COLOR_BLANCO)
    cuerpo = _estilo("dgi-itbms-cuerpo", fontSize=7)
    negrita = _estilo("dgi-itbms-negrita", fontName=HELVETICA_BOLD, fontSize=7)
    datos = [
        [
            Paragraph("DESGLOSE DEL ITBMS", encabezado),
            Paragraph("BASE", encabezado),
            Paragraph("TASA", encabezado),
            Paragraph("ITBMS", encabezado),
            Paragraph("TOTAL", encabezado),
        ],
        [
            Paragraph("Gravada 7%", cuerpo),
            Paragraph(_dinero(gravada), cuerpo),
            Paragraph("7%", cuerpo),
            Paragraph(_dinero(itbms), cuerpo),
            Paragraph(_dinero(gravada + itbms), cuerpo),
        ],
        [
            Paragraph("Exenta 0%", cuerpo),
            Paragraph(_dinero(exenta), cuerpo),
            Paragraph("0%", cuerpo),
            Paragraph(_dinero(CERO), cuerpo),
            Paragraph(_dinero(exenta), cuerpo),
        ],
        [
            Paragraph("TOTAL GENERAL", negrita),
            Paragraph(_dinero(gravada + exenta), negrita),
            Paragraph("", negrita),
            Paragraph(_dinero(itbms), negrita),
            Paragraph(_dinero(totales["total"]), negrita),
        ],
    ]
    anchos = [ANCHO_UTIL * 0.3, ANCHO_UTIL * 0.2, ANCHO_UTIL * 0.1, ANCHO_UTIL * 0.2, ANCHO_UTIL * 0.2]
    tabla = Table(datos, colWidths=anchos, hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(normalizado["color_cabecera"])),
                ("BACKGROUND", (0, -1), (-1, -1), COLOR_SUAVE),
                ("GRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    return tabla


def _resumen_pago(normalizado: dict[str, Any]) -> Table:
    total = normalizado["totales"]["total"]
    estilo = _estilo("dgi-pago", fontSize=7)
    negrita = _estilo("dgi-pago-negrita", fontName=HELVETICA_BOLD, fontSize=7)
    datos = [
        [
            Paragraph("RESUMEN DE PAGO", _estilo("dgi-pago-cab", fontName=HELVETICA_BOLD, fontSize=7, textColor=COLOR_BLANCO)),
            Paragraph("VALOR", _estilo("dgi-pago-cab2", fontName=HELVETICA_BOLD, fontSize=7, textColor=COLOR_BLANCO, alignment=TA_RIGHT)),
        ],
        [Paragraph("Efectivo", estilo), Paragraph(_dinero(total), estilo)],
        [Paragraph("Cheque / transferencia", estilo), Paragraph("—", estilo)],
        [Paragraph("Crédito", estilo), Paragraph(_escapar(normalizado["condicion_pago"]), estilo)],
        [Paragraph("TOTAL A PAGAR", negrita), Paragraph(_dinero(total), negrita)],
    ]
    tabla = Table(datos, colWidths=[ANCHO_UTIL * 0.6, ANCHO_UTIL * 0.4], hAlign="RIGHT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor(normalizado["color_cabecera"])),
                ("BACKGROUND", (0, -1), (-1, -1), COLOR_SUAVE),
                ("GRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return tabla


def _bloques_totales(normalizado: dict[str, Any]) -> Table:
    totales = normalizado["totales"]
    estilo = _estilo("dgi-totales", fontSize=7)
    negrita = _estilo("dgi-totales-negrita", fontName=HELVETICA_BOLD, fontSize=7.5)
    etiqueta = _estilo("dgi-totales-etiqueta", fontSize=6.5, textColor=COLOR_TINTA)
    datos = [
        [
            Paragraph("Subtotal", etiqueta),
            Paragraph("Descuento", etiqueta),
            Paragraph("Base gravada", etiqueta),
            Paragraph("Base exenta", etiqueta),
        ],
        [
            Paragraph(_dinero(totales["subtotal"]), estilo),
            Paragraph(_dinero(totales["descuento_total"]), estilo),
            Paragraph(_dinero(totales["base_gravada"]), estilo),
            Paragraph(_dinero(totales["base_exenta"]), estilo),
        ],
        [
            Paragraph("ITBMS", etiqueta),
            Paragraph("Portes", etiqueta),
            Paragraph("Total", etiqueta),
            Paragraph("Moneda", etiqueta),
        ],
        [
            Paragraph(_dinero(totales["itbms"]), estilo),
            Paragraph(_dinero(totales["portes"]), estilo),
            Paragraph(_dinero(totales["total"]), negrita),
            Paragraph(_escapar(normalizado["moneda"]), estilo),
        ],
    ]
    ancho = ANCHO_UTIL / 4
    tabla = Table(datos, colWidths=[ancho] * 4, hAlign="LEFT")
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7F9FC")),
                ("GRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("ALIGN", (0, 0), (-1, -1), "RIGHT"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 2.5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5),
            ]
        )
    )
    return tabla


def _bloque_informacion(normalizado: dict[str, Any]) -> Table:
    estilo = _estilo("dgi-info", fontSize=7)
    etiqueta = _estilo("dgi-info-etiqueta", fontSize=6.5, fontName=HELVETICA_BOLD)
    observaciones = normalizado["observaciones"] or "Sin observaciones."
    total_letras = normalizado["total_letras"]
    if normalizado["total_letras_dgi"]:
        total_letras = f"{total_letras} · {normalizado['total_letras_dgi']}"
    enlaces = []
    if normalizado["url_verificacion"]:
        enlaces.append(f"Verificación: {_una_linea(normalizado['url_verificacion'], 120)}")
    if normalizado["url_web"]:
        enlaces.append(f"Web: {_una_linea(normalizado['url_web'], 120)}")
    if not enlaces:
        enlaces.append("Conserve este comprobante para su verificación.")
    izquierda = [
        Paragraph("INFORMACIÓN ADICIONAL", etiqueta),
        Paragraph(_escapar(_una_linea(observaciones, 160)), estilo),
    ]
    centro = [
        Paragraph("TOTAL EN LETRAS", etiqueta),
        Paragraph(_escapar(_una_linea(total_letras, 160)), estilo),
    ]
    derecha = [
        Paragraph("DATOS BANCARIOS / VERIFICACIÓN", etiqueta),
        Paragraph(_escapar(_una_linea(normalizado["datos_bancarios"] or "—", 160)), estilo),
        Paragraph(_escapar(" · ".join(enlaces)), estilo),
    ]
    tabla = Table(
        [[izquierda, centro, derecha]],
        colWidths=[ANCHO_UTIL / 3] * 3,
        hAlign="LEFT",
    )
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), colors.HexColor("#F7F9FC")),
                ("BOX", (0, 0), (-1, -1), 0.5, COLOR_BORDE),
                ("INNERGRID", (0, 0), (-1, -1), 0.25, COLOR_BORDE),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 4),
                ("RIGHTPADDING", (0, 0), (-1, -1), 4),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    return tabla


def _bloque_firma() -> Table:
    tabla = Table(
        [[
            Paragraph("Recibido por:", _estilo("dgi-firma", fontSize=7)),
            Paragraph("Firma y sello:", _estilo("dgi-firma2", fontSize=7)),
            Paragraph("Autorizado por DGI", _estilo("dgi-firma3", fontSize=7, alignment=TA_RIGHT)),
        ]],
        colWidths=[ANCHO_UTIL * 0.3, ANCHO_UTIL * 0.4, ANCHO_UTIL * 0.3],
        hAlign="LEFT",
    )
    tabla.setStyle(
        TableStyle(
            [
                ("LINEBELOW", (0, 0), (1, 0), 0.4, COLOR_TINTA),
                ("TOPPADDING", (0, 0), (-1, -1), 14),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 2),
                ("LEFTPADDING", (0, 0), (-1, -1), 2),
                ("RIGHTPADDING", (0, 0), (-1, -1), 2),
            ]
        )
    )
    return tabla


def generar_pdf_desde_datos(datos: Any, *, logo: Any = None) -> bytes:
    """Dibuja el comprobante DGI desde un dict; sin ORM, settings ni QR externo."""
    normalizado = _normalizar_para_dgi(datos)
    buffer = BytesIO()
    doc = PlantillaComprobante(
        buffer,
        pagesize=letter,
        leftMargin=MARGEN,
        rightMargin=MARGEN,
        topMargin=MARGEN + ALTO_CABECERA + 3 * mm,
        bottomMargin=MARGEN + 8 * mm,
        title=normalizado["titulo"],
        author=normalizado["empresa_nombre"],
        subject=f"Factura {normalizado['numero_serie']}",
        anulada=normalizado["anulada"],
    )
    doc.logo = _logo_flowable(normalizado, logo)
    doc.color_cabecera = normalizado["color_cabecera"]
    doc.color_tabla = normalizado["color_tabla"]
    doc.empresa_nombre = normalizado["empresa_nombre"]
    doc.empresa_ruc = normalizado["empresa_ruc"]
    doc.empresa_dv = normalizado["empresa_dv"]
    doc.direccion = normalizado["direccion"]
    doc.numero_serie = normalizado["numero_serie"]
    doc.fecha = normalizado["fecha"]
    doc.leyenda_autorizacion = normalizado["leyenda_autorizacion"]
    doc.anulada = normalizado["anulada"]

    marco_normal = Frame(
        MARGEN,
        MARGEN + 8 * mm,
        ANCHO_UTIL,
        ALTO_PAGINA - 2 * MARGEN - ALTO_CABECERA - 11 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="normal",
    )
    marco_compacto = Frame(
        MARGEN,
        MARGEN + 8 * mm,
        ANCHO_UTIL,
        ALTO_PAGINA - 2 * MARGEN - ALTO_CABECERA_COMPACTA - 11 * mm,
        leftPadding=0,
        rightPadding=0,
        topPadding=0,
        bottomPadding=0,
        id="compacta",
    )
    doc.addPageTemplates(
        [
            PageTemplate(id="principal", frames=[marco_normal], onPage=_cabecera),
            PageTemplate(id="compacta", frames=[marco_compacto], onPage=_cabecera_compacta),
        ]
    )

    qr = (
        _crear_qr_verificacion(normalizado)
        if normalizado["url_verificacion"] or normalizado["codigo_verificacion"]
        else None
    )
    if qr is None and normalizado["numero_serie"]:
        qr = QrCodeWidget(texto_qr(normalizado))
        qr.drawWidth = LADO_QR
        qr.drawHeight = LADO_QR

    encabezado = _bloque_encabezado()
    salto = Spacer(1, 3 * mm)
    salto._dgi_salto = True
    historia: list[Any] = [
        encabezado,
        _bloque_receptor_y_meta(normalizado),
        salto,
        KeepTogether(
            [
                Paragraph(
                    "DETALLE DE BIENES Y SERVICIOS",
                    _estilo("dgi-seccion", fontName=HELVETICA_BOLD, fontSize=8, textColor=COLOR_TINTA),
                ),
                Spacer(1, 2 * mm),
                _tabla_items(normalizado),
            ]
        ),
        Spacer(1, 2 * mm),
        _fila_valor_total(normalizado),
        Spacer(1, 4 * mm),
        _desglose_itbms(normalizado),
        Spacer(1, 3 * mm),
        KeepTogether([_resumen_pago(normalizado), Spacer(1, 2 * mm), _bloques_totales(normalizado)]),
        Spacer(1, 4 * mm),
        _bloque_informacion(normalizado),
        Spacer(1, 3 * mm),
        _bloque_firma(),
    ]
    if qr is not None:
        historia.insert(1, qr)
        historia.insert(2, Spacer(1, 2 * mm))
    doc.build(historia)
    return buffer.getvalue()


def generar_pdf(datos: Any) -> bytes:
    """Mantiene el contrato público: acepta Factura/dict y devuelve PDF."""
    if not isinstance(datos, Mapping) or "empresa" not in datos:
        datos = construir_datos_comprobante(datos)
    logo = _cargar_logo(_campo(_campo(datos, "empresa", {}), "logo", None))
    try:
        return generar_pdf_desde_datos(datos, logo=logo)
    except Exception:
        if logo is None:
            raise
        logger.warning("No se pudo dibujar el logo; se genera el PDF sin él.")
        return generar_pdf_desde_datos(datos, logo=None)


def renderizar_texto(datos: Any) -> str:
    """Comprobante en texto plano, una línea por campo; para preview/logs."""
    if not isinstance(datos, Mapping) or "empresa" not in datos:
        datos = construir_datos_comprobante(datos)
    e = datos["empresa"]
    c = datos["cliente"]
    totales = datos["totales_fmt"]
    out = [
        "=" * 60,
        f"FACTURA {datos['numero_serie']}",
        f"Código de verificación: {datos['codigo_verificacion']}",
        f"Fecha: {datos['fecha']}    Estado: {datos['estado']}",
        "-" * 60,
        e["nombre"] or "(empresa sin configurar)",
    ]
    if e["ruc"]:
        out.append(f"RUC: {e['ruc']}")
    if e["direccion"]:
        out.append(e["direccion"])
    out += ["-" * 60, f"Cliente: {c['nombre']}"]
    if c["ruc"] and c["mostrar_ruc"]:
        out.append(f"RUC cliente: {c['ruc']}")
    if c["direccion"]:
        out.append(c["direccion"])
    out += [
        "-" * 60,
        f"{'#':>3} {'Descripción':<34} {'Cant.':>8} {'Monto':>12}",
        "-" * 60,
    ]
    for linea in datos["lineas"]:
        out.append(
            f"{linea['orden'] or 0:>3} {linea['descripcion'][:34]:<34} "
            f"{linea['cantidad_fmt']:>8} {linea['monto_fmt']:>12}"
        )
    out += [
        "-" * 60,
        f"Subtotal:            {totales['subtotal']:>12}",
        f"Descuento:           {totales['descuento_total']:>12}",
        f"Base gravada:        {totales['base_gravada']:>12}",
        f"Base exenta:         {totales['base_exenta']:>12}",
        f"ITBMS (7%):          {totales['itbms']:>12}",
        f"Portes:              {datos['portes_fmt']:>12}",
        "=" * 60,
        f"TOTAL:               {totales['total']:>12}",
        "=" * 60,
        datos["total_en_letras"],
        "=" * 60,
    ]
    if datos.get("total_en_letras_dgi"):
        out.append(datos["total_en_letras_dgi"])
    if datos.get("url_verificacion"):
        out.append(f"Verificación pública: {datos['url_verificacion']}")
    return "\n".join(out)


def renderizar_html(datos: Any) -> str:
    """HTML mínimo del comprobante, con el mismo dict que el PDF."""
    if not isinstance(datos, Mapping) or "empresa" not in datos:
        datos = construir_datos_comprobante(datos)
    e = datos["empresa"]
    c = datos["cliente"]
    t = datos["totales_fmt"]
    filas = "".join(
        "<tr>"
        f"<td>{escape(str(linea['orden'] or ''))}</td>"
        f"<td>{escape(linea['descripcion'])}</td>"
        f"<td class='num'>{escape(linea['cantidad_fmt'])}</td>"
        f"<td class='num'>{escape(linea['precio_fmt'])}</td>"
        f"<td class='num'>{escape(linea['monto_fmt'])}</td>"
        "</tr>"
        for linea in datos["lineas"]
    )
    verificacion = (
        f"<p><b>Verificación pública:</b> {escape(datos['url_verificacion'])}</p>"
        if datos.get("url_verificacion")
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="es"><head><meta charset="utf-8"><title>Factura {escape(datos['numero_serie'])}</title>
<style>
body {{ font-family: Arial, sans-serif; font-size: 12px; }}
table {{ border-collapse: collapse; width: 100%; }}
th, td {{ border: 1px solid #999; padding: 4px 6px; }}
.num {{ text-align: right; }}
.total {{ font-weight: bold; font-size: 14px; }}
</style></head><body>
<h2>{escape(e['nombre'] or 'Factura')}</h2>
<p>RUC: {escape(e['ruc'])}<br>{escape(e['direccion'] or '')}<br>{escape(e['correo'] or '')} {escape(e['telefono'] or '')}</p>
<hr>
<p><b>Factura:</b> {escape(datos['numero_serie'])} &nbsp; <b>Fecha:</b> {escape(datos['fecha'])}<br>
<b>Verificación:</b> {escape(datos['codigo_verificacion'])} &nbsp; <b>Estado:</b> {escape(datos['estado'])}<br>
<b>Cliente:</b> {escape(c['nombre'])} {escape(c['ruc'] if c['mostrar_ruc'] else '')}<br>
{escape(c['direccion'] or '')}</p>
<table>
<tr><th>#</th><th>Descripción</th><th class="num">Cantidad</th><th class="num">Precio</th><th class="num">Monto</th></tr>
{filas}
</table>
<table>
<tr><td>Subtotal</td><td class="num">{t['subtotal']}</td></tr>
<tr><td>Descuento</td><td class="num">{t['descuento_total']}</td></tr>
<tr><td>Base gravada</td><td class="num">{t['base_gravada']}</td></tr>
<tr><td>Base exenta</td><td class="num">{t['base_exenta']}</td></tr>
<tr><td>ITBMS (7%)</td><td class="num">{t['itbms']}</td></tr>
<tr><td>Portes</td><td class="num">{datos['portes_fmt']}</td></tr>
<tr class="total"><td>TOTAL</td><td class="num">{t['total']}</td></tr>
</table>
<p><b>{escape(datos['total_en_letras'])}</b></p>
{verificacion}
</body></html>"""
