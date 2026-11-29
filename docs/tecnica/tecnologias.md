# Tecnologías Utilizadas

El proyecto está desarrollado en **Python 3.12** y utiliza las siguientes librerías y herramientas, con las versiones exactas definidas en los archivos `requirements.txt` y `requirements-ml.txt`:

## Backend (`backend/requirements.txt`)
*   **FastAPI:** `0.165.0` (Framework principal para la API).
*   **Uvicorn:** `0.54.0` (Servidor ASGI para correr FastAPI).
*   **SQLAlchemy:** `2.1.9` (ORM para la base de datos).
*   **Alembic:** `1.20.1` (Migraciones de base de datos).
*   **psycopg:** `3.3.9` (Driver para conectar con PostgreSQL).
*   **Pydantic Settings:** `2.16.3` (Manejo de variables de entorno).
*   **Pytest:** `9.2.0` (Framework para pruebas unitarias).
*   **Reportlab:** `5.1.1` (Generación de PDFs).
*   **HTTPX:** `0.28.1` (Cliente HTTP para pruebas).
*   **python-multipart:** `0.0.33` (Manejo de formularios y archivos).

## Machine Learning (`backend/requirements-ml.txt`)
*   **scikit-learn:** `1.9.1` (Modelos de clasificación y regresión).
*   **pandas:** `3.1.1` (Análisis y manipulación de datos).
*   **numpy:** `2.5.4` (Cálculos numéricos).
*   **statsmodels:** `0.15.0` (Modelos estadísticos para pronósticos).
*   **joblib:** `1.6.0` (Carga y guardado de modelos entrenados).

## Infraestructura y Frontend
*   **PostgreSQL:** Base de datos relacional (corre vía Docker).
*   **Docker y Docker Compose:** Para levantar el entorno completo.
*   **NiceGUI:** Interfaz gráfica de usuario. Ya está implementada y cuenta con sus propias vistas (login, admin, portal, facturación).

## Sistema de Diseño y Frontend (Acetato)
*   **Fuentes Locales:** El proyecto usa las tipografías **Bricolage Grotesque** (para títulos) y **Onest** (para texto), cargadas desde archivos `.woff2` locales (sin depender de Google Fonts).
*   **Arquitectura CSS:** Los estilos están organizados en capas (CSS Cascade Layers): `tokens.css` (colores y variables), `base.css` (reset), `layout.css` (estructura de la barra y dock), `componentes.css` (botones, tarjetas, tickets) y `paginas.css` (estilos de vistas específicas).
*   **Efectos Visuales:** Uso de `backdrop-filter` para efectos de vidrio (glassmorphism), gradientes y animaciones suaves.
