# Arquitectura del Sistema

El proyecto utiliza una arquitectura por capas, donde cada capa se comunica con la siguiente para mantener el código organizado.

## Capas del Sistema
1. **Pantalla (UI - NiceGUI):** Formularios y vistas para el usuario. Vive en `ui/`. Utiliza el **Sistema de Diseño "Acetato"**, una arquitectura de estilos basada en capas (`tokens.css`, `base.css`, `layout.css`, `componentes.css`, `paginas.css`) con variables CSS, fuentes locales (Bricolage Grotesque y Onest) y efectos de vidrio/transparencia.
2. **API (FastAPI): ** Recibe las peticiones HTTP y valida los tokens de sesión. (`backend/app/api/`)
3. **Esquemas (Pydantic):** Valida los datos de entrada y salida. (`backend/app/schemas/`)
4. **Servicios: ** Lógica de negocio (cálculos de ITBMS, numeración, HMAC, inventario). (`backend/app/services/`)
5. **Repositorios:** Consultas y guardado en la base de datos. (`backend/app/repositories/`)
6. **Modelos (SQLAlchemy):** Representación de las tablas. (`backend/app/models/`)
7. **Base de Datos (PostgreSQL):** Almacenamiento físico.

## ¿Cómo viaja una factura?
1. El usuario inicia sesión y recibe un token (`/auth/login`).
2. Desde la **Pantalla** se envía la petición con el token.
3. El **Endpoint** valida el token y los datos con los **Esquemas**.
4. El **Servicio** calcula totales, ITBMS, genera el número de serie y descuenta inventario.
5. El **Repositorio** guarda la factura y sus líneas en **PostgreSQL**.
