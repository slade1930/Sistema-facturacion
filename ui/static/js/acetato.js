/*
 * Acetato: centraliza el movimiento de la interfaz.
 * Se carga después de GSAP. Si GSAP no está disponible se degrada a WAAPI/CSS.
 * No realiza peticiones externas ni interviene en la lógica del carrito.
 */
(function () {
  'use strict';

  var raiz = document.documentElement;
  var gsap = window.gsap && typeof window.gsap.to === 'function' ? window.gsap : null;
  var observadorKpis = null;
  var ultimoBotonCarpeta = null;

  function qs(selector, contexto) {
    try {
      return (contexto || document).querySelector(selector) || null;
    } catch (error) {
      return null;
    }
  }

  function qsa(selector, contexto) {
    try {
      return Array.prototype.slice.call((contexto || document).querySelectorAll(selector));
    } catch (error) {
      return [];
    }
  }

  function escuchar(objeto, tipo, manejador, opciones) {
    if (objeto && typeof objeto.addEventListener === 'function') {
      objeto.addEventListener(tipo, manejador, opciones);
    }
  }

  function hayReduccion() {
    try {
      return !!(window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches);
    } catch (error) {
      return false;
    }
  }

  function esRaton(evento) {
    if (!evento) return false;
    if (evento.pointerType && evento.pointerType !== 'mouse') return false;
    try {
      if (window.matchMedia && window.matchMedia('(pointer: coarse)').matches) return false;
    } catch (error) {
      /* sin detección de puntero: se confía en el tipo de evento */
    }
    return true;
  }

  function visible(elemento) {
    if (!elemento || elemento.hidden) return false;
    try {
      var rect = elemento.getBoundingClientRect();
      return rect.width > 0 || rect.height > 0 ||
        !!(elemento.getClientRects && elemento.getClientRects().length);
    } catch (error) {
      return false;
    }
  }

  function leerClave(clave) {
    try {
      return window.sessionStorage.getItem(clave);
    } catch (error) {
      return null;
    }
  }

  function escribirClave(clave, valor) {
    try {
      window.sessionStorage.setItem(clave, valor);
    } catch (error) {
      /* almacenamiento bloqueado: la interfaz sigue funcionando */
    }
  }

  function transformaActual(elemento) {
    try {
      var valor = window.getComputedStyle(elemento).transform;
      return valor && valor !== 'none' ? valor : '';
    } catch (error) {
      return '';
    }
  }

  function baseTransform(elemento) {
    if (typeof elemento.dataset.acetatoBase === 'undefined') {
      elemento.dataset.acetatoBase = transformaActual(elemento);
    }
    return elemento.dataset.acetatoBase;
  }

  /* 1. Entrada por sesión, con la clase legacy para compatibilidad. */
  function entradaPorSesion() {
    raiz.classList.add('orq-entrada');
    if (leerClave('acetato_entrada') !== null) return;

    escribirClave('acetato_entrada', '1');
    escribirClave('orq_entrada', '1');
    if (hayReduccion()) return;

    var elementos = qsa('.acetato-barra, .acetato-pestana, .acetato-titulo');
    if (!elementos.length) return;

    if (gsap) {
      try {
        gsap.fromTo(elementos, { opacity: 0, y: 12 }, { opacity: 1, y: 0, duration: 0.5 });
        return;
      } catch (error) {
        /* se intenta la alternativa local */
      }
    }

    elementos.forEach(function (elemento) {
      if (typeof elemento.animate !== 'function') return;
      try {
        var animacion = elemento.animate(
          [{ opacity: 0, transform: 'translateY(12px)' }, { opacity: 1, transform: 'translateY(0)' }],
          { duration: 500, easing: 'ease-out', fill: 'both' }
        );
        var fijar = function () {
          elemento.style.opacity = '1';
          elemento.style.transform = '';
          try {
            animacion.cancel();
          } catch (error) {
            /* nada que cancelar */
          }
        };
        if (animacion.finished && typeof animacion.finished.then === 'function') {
          animacion.finished.then(fijar, fijar);
        } else if (typeof animacion.onfinish !== 'undefined') {
          animacion.onfinish = fijar;
        } else {
          fijar();
        }
      } catch (error) {
        elemento.style.opacity = '1';
      }
    });
  }

  /* 2. Contador del carrito: solo lectura y pintado, nunca suma productos. */
  function cantidadDe(valor) {
    if (valor && typeof valor === 'object' && 'cantidad' in valor) return valor.cantidad;
    return valor;
  }

  function actualizarContador(cantidad, guardar) {
    var numero = Number(cantidadDe(cantidad));
    if (!isFinite(numero) || numero <= 0) numero = 0;
    else numero = Math.floor(numero);

    var texto = numero > 0 ? String(numero) : '';
    qsa('.orq-contador-carrito, .acetato-contador, [data-orq-contador]').forEach(function (elemento) {
      elemento.textContent = texto;
      if (numero > 0) elemento.removeAttribute('data-vacio');
      else elemento.setAttribute('data-vacio', '1');
    });

    if (guardar !== false) escribirClave('orq_carrito_count', String(numero));
    return numero;
  }

  /* 3. KPIs que cuentan al entrar en viewport, con formato es-ES. */
  function numeroDe(texto) {
    var limpio = String(texto === null || typeof texto === 'undefined' ? '' : texto)
      .replace(/[^\d.,-]/g, '');
    if (!limpio) return NaN;

    var punto = limpio.lastIndexOf('.');
    var coma = limpio.lastIndexOf(',');
    if (punto > -1 && coma > -1) {
      var decimal = punto > coma ? '.' : ',';
      var miles = decimal === '.' ? ',' : '.';
      limpio = limpio.split(miles).join('').replace(decimal, '.');
    } else if (coma > -1) {
      limpio = limpio.replace(/,/g, '.');
    } else if (punto > -1 && limpio.split('.').length > 2) {
      limpio = limpio.split('.').join('');
    }
    return Number(limpio);
  }

  function decimalesDe(texto) {
    var coincidencia = String(texto).match(/[.,](\d+)$/);
    return coincidencia ? coincidencia[1].length : 0;
  }

  function formatearEntero(valor) {
    try {
      return new Intl.NumberFormat('es-ES', { maximumFractionDigits: 0 }).format(valor);
    } catch (error) {
      return String(Math.round(valor)).replace(/\B(?=(\d{3})+(?!\d))/g, '.');
    }
  }

  function formatearDecimal(valor, decimales) {
    var cantidad = Math.max(1, decimales || 1);
    try {
      return new Intl.NumberFormat('es-ES', {
        minimumFractionDigits: cantidad,
        maximumFractionDigits: Math.max(cantidad, 6)
      }).format(valor);
    } catch (error) {
      return valor.toFixed(cantidad).replace('.', ',');
    }
  }

  function formatearDinero(valor) {
    try {
      return 'B/. ' + new Intl.NumberFormat('es-ES', {
        minimumFractionDigits: 2,
        maximumFractionDigits: 2
      }).format(valor);
    } catch (error) {
      return 'B/. ' + valor.toFixed(2).replace('.', ',');
    }
  }

  function configuracionKpi(elemento) {
    var bruto = elemento.getAttribute('data-valor');
    if (bruto !== null && bruto !== '') {
      var objetivo = numeroDe(bruto);
      if (!isFinite(objetivo)) return null;
      var formato = String(elemento.getAttribute('data-formato') || 'entero').toLowerCase();
      var decimales = decimalesDe(bruto);
      var formatear;

      if (formato === 'dinero') {
        formatear = function (valor) { return formatearDinero(valor); };
      } else if (formato === 'plano') {
        formatear = function (valor) { return valor.toFixed(decimales); };
      } else if (formato === 'decimal') {
        formatear = function (valor) { return formatearDecimal(valor, decimales); };
      } else {
        formatear = function (valor) { return formatearEntero(valor); };
      }
      return { objetivo: objetivo, formatear: formatear, final: formatear(objetivo) };
    }

    /* Compatibilidad con .orq-total: se conservan prefijo, sufijo y separador. */
    var texto = elemento.textContent.trim();
    var partes = texto.match(/^([^0-9-]*)(-?[0-9][0-9.,]*)(.*)$/);
    if (!partes) return null;
    var objetivoLegacy = numeroDe(partes[2]);
    if (!isFinite(objetivoLegacy)) return null;
    var separador = partes[2].indexOf('.') > -1 ? '.' : (partes[2].indexOf(',') > -1 ? ',' : '');
    var cantidad = separador ? partes[2].split(separador).pop().length : 0;

    return {
      objetivo: objetivoLegacy,
      formatear: function (valor) {
        var numero = separador ? valor.toFixed(cantidad).replace('.', separador) : String(Math.round(valor));
        return partes[1] + numero + partes[3];
      },
      final: texto
    };
  }

  function contarKpi(elemento) {
    if (!elemento || elemento.dataset.acetatoContado === '1' || elemento.dataset.orqContado === '1') return;
    elemento.dataset.acetatoContado = '1';
    elemento.dataset.orqContado = '1';

    var config = configuracionKpi(elemento);
    if (!config) return;
    if (hayReduccion()) {
      elemento.textContent = config.final;
      return;
    }
    if (typeof window.requestAnimationFrame !== 'function') {
      elemento.textContent = config.final;
      return;
    }

    var inicio = null;
    var duracion = 650;
    function paso(ahora) {
      if (inicio === null) inicio = ahora;
      var progreso = Math.min(1, (ahora - inicio) / duracion);
      if (progreso >= 1) {
        elemento.textContent = config.final;
        return;
      }
      var suavizado = 1 - Math.pow(1 - progreso, 3);
      elemento.textContent = config.formatear(config.objetivo * suavizado);
      window.requestAnimationFrame(paso);
    }
    window.requestAnimationFrame(paso);
  }

  function configurarKpis() {
    var elementos = qsa('[data-acetato-kpi], .orq-total');
    if (!hayReduccion() && typeof window.IntersectionObserver === 'function') {
      try {
        observadorKpis = new window.IntersectionObserver(function (entradas, observador) {
          entradas.forEach(function (entrada) {
            if (!entrada.isIntersecting) return;
            contarKpi(entrada.target);
            observador.unobserve(entrada.target);
          });
        }, { threshold: 0.1 });
        elementos.forEach(function (elemento) { observadorKpis.observe(elemento); });
        return;
      } catch (error) {
        observadorKpis = null;
      }
    }
    elementos.forEach(contarKpi);
  }

  /* 4. Faja deslizante del dock y de las pestañas. */
  function opcionActiva(contenedor) {
    var activa = qs('.--activa, [aria-current="page"]', contenedor);
    if (activa && activa !== qs('.acetato-faja', contenedor)) return activa;

    var candidatos = qsa('a, button, [role="tab"], [data-acetato-opcion], span, div', contenedor);
    for (var i = 0; i < candidatos.length; i += 1) {
      var candidato = candidatos[i];
      if (candidato.classList.contains('--activa') || candidato.getAttribute('aria-current') === 'page') {
        return candidato;
      }
    }
    return null;
  }

  function moverFaja(contenedor) {
    var faja = qs('.acetato-faja', contenedor);
    var activa = opcionActiva(contenedor);
    if (!faja || !activa || !visible(activa)) return;

    var rectFaja = faja.getBoundingClientRect();
    var rectActiva = activa.getBoundingClientRect();
    var dx = rectActiva.left - rectFaja.left;
    var dy = rectActiva.top - rectFaja.top;
    if (Math.abs(dx) < 0.5 && Math.abs(dy) < 0.5) return;

    var base = transformaActual(faja);
    var destino = 'translate(' + dx + 'px, ' + dy + 'px)' + (base ? ' ' + base : '');

    if (hayReduccion()) {
      faja.style.transform = destino;
      return;
    }
    if (gsap) {
      try {
        gsap.killTweensOf(faja);
        gsap.to(faja, { x: '+=' + dx, y: '+=' + dy, duration: 0.42 });
        return;
      } catch (error) {
        /* se intenta la alternativa local */
      }
    }
    if (typeof faja.animate === 'function') {
      try {
        var animacion = faja.animate(
          [{ transform: base || 'none' }, { transform: destino }],
          { duration: 420, easing: 'cubic-bezier(.2,.8,.2,1)', fill: 'both' }
        );
        var terminar = function () {
          faja.style.transform = destino;
          try {
            animacion.cancel();
          } catch (error) {
            /* nada que cancelar */
          }
        };
        if (animacion.finished && typeof animacion.finished.then === 'function') {
          animacion.finished.then(terminar, terminar);
        } else if (typeof animacion.onfinish !== 'undefined') {
          animacion.onfinish = terminar;
        } else {
          terminar();
        }
        return;
      } catch (error) {
        /* se aplica la posición sin transición */
      }
    }
    faja.style.transform = destino;
  }

  function actualizarFajas() {
    qsa('.acetato-dock, .acetato-pestanas').forEach(moverFaja);
  }

  var colaFajas = false;
  function alRedimensionar() {
    if (colaFajas) return;
    colaFajas = true;
    var aplicar = function () {
      colaFajas = false;
      actualizarFajas();
    };
    if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(aplicar);
    else aplicar();
  }

  /* 5. Inclinación 3D solo con ratón. */
  function aplicarInclinacion(elemento, evento, angulo) {
    var rect = elemento.getBoundingClientRect();
    if (!rect.width || !rect.height) return;
    var x = (evento.clientX - rect.left) / rect.width - 0.5;
    var y = (evento.clientY - rect.top) / rect.height - 0.5;
    var rotationY = Math.max(-1, Math.min(1, x)) * angulo;
    var rotationX = -Math.max(-1, Math.min(1, y)) * angulo;

    if (gsap) {
      try {
        gsap.killTweensOf(elemento);
        gsap.to(elemento, { rotationX: rotationX, rotationY: rotationY, duration: 0.22 });
        return;
      } catch (error) {
        /* se intenta la alternativa local */
      }
    }
    elemento.style.transformPerspective = '900px';
    elemento.style.transform = 'rotateX(' + rotationX.toFixed(2) + 'deg) rotateY(' +
      rotationY.toFixed(2) + 'deg) ' + baseTransform(elemento);
  }

  function quitarInclinacion(elemento) {
    if (gsap) {
      try {
        gsap.killTweensOf(elemento);
        gsap.to(elemento, { rotationX: 0, rotationY: 0, duration: 0.32 });
        return;
      } catch (error) {
        /* se intenta la alternativa local */
      }
    }
    elemento.style.transform = baseTransform(elemento);
  }

  function configurarInclinacion() {
    if (hayReduccion()) return;
    qsa('.acetato-tarjeta-acceso, .acetato-ficha').forEach(function (elemento) {
      escuchar(elemento, 'pointermove', function (evento) {
        if (esRaton(evento) && !hayReduccion()) aplicarInclinacion(elemento, evento, 8);
      });
      escuchar(elemento, 'pointerleave', function (evento) {
        if (esRaton(evento) || !evento.pointerType) quitarInclinacion(elemento);
      });
      escuchar(elemento, 'mousemove', function (evento) {
        if (window.PointerEvent || hayReduccion()) return;
        aplicarInclinacion(elemento, evento, 8);
      });
      escuchar(elemento, 'mouseleave', function () {
        if (window.PointerEvent) return;
        quitarInclinacion(elemento);
      });
    });
  }

  /* 6. Vuelo visual al contador; el producto ya fue añadido por el servidor. */
  function destinoCarrito() {
    var destinos = qsa('[data-orq-contador], .acetato-contador');
    for (var i = 0; i < destinos.length; i += 1) {
      if (visible(destinos[i])) return destinos[i];
    }
    return null;
  }

  function volarAlCarrito(origenBoton) {
    if (hayReduccion()) return;
    var destino = destinoCarrito();
    if (!destino || !origenBoton) return;

    var origen = origenBoton.getBoundingClientRect();
    var llegada = destino.getBoundingClientRect();
    if (!origen.width && !origen.height) return;

    var circulo = document.createElement('div');
    circulo.className = 'acetato-vuelo';
    circulo.setAttribute('aria-hidden', 'true');
    circulo.style.position = 'fixed';
    circulo.style.left = (origen.left + origen.width / 2) + 'px';
    circulo.style.top = (origen.top + origen.height / 2) + 'px';
    circulo.style.width = '14px';
    circulo.style.height = '14px';
    circulo.style.borderRadius = '50%';
    circulo.style.background = 'currentColor';
    circulo.style.pointerEvents = 'none';
    circulo.style.zIndex = '9999';
    circulo.style.transform = 'translate(-50%, -50%)';
    document.body.appendChild(circulo);

    var dx = (llegada.left + llegada.width / 2) - (origen.left + origen.width / 2);
    var dy = (llegada.top + llegada.height / 2) - (origen.top + origen.height / 2);
    var limpiar = function () {
      if (circulo.parentNode) circulo.parentNode.removeChild(circulo);
    };

    if (gsap) {
      try {
        gsap.fromTo(
          circulo,
          { x: 0, y: 0, scale: 1, opacity: 1 },
          { x: dx, y: dy, scale: 0.4, opacity: 0, duration: 0.65, onComplete: limpiar }
        );
        return;
      } catch (error) {
        /* se intenta la alternativa local */
      }
    }
    if (typeof circulo.animate === 'function') {
      try {
        var animacion = circulo.animate([
          { transform: 'translate(-50%, -50%) scale(1)', opacity: 1 },
          {
            transform: 'translate(-50%, -50%) translate(' + dx + 'px, ' + dy + 'px) scale(0.4)',
            opacity: 0
          }
        ], { duration: 650, easing: 'ease-in', fill: 'forwards' });
        if (animacion.finished && typeof animacion.finished.then === 'function') {
          animacion.finished.then(limpiar, limpiar);
        } else if (typeof animacion.onfinish !== 'undefined') {
          animacion.onfinish = limpiar;
        } else {
          limpiar();
        }
        return;
      } catch (error) {
        /* se retira el círculo */
      }
    }
    limpiar();
  }

  function configurarVuelo() {
    escuchar(document, 'click', function (evento) {
      var destino = evento.target;
      if (!destino || typeof destino.closest !== 'function') return;
      var boton = destino.closest('[data-acetato-volar]');
      if (boton) volarAlCarrito(boton);
    });
  }

  /* 7. Carpeta de ofertas. */
  function contenedorCarpeta(boton) {
    var nodo = boton;
    while (nodo && nodo !== document) {
      if (nodo.classList && nodo.classList.contains('acetato-carpeta')) return nodo;
      nodo = nodo.parentElement;
    }
    return null;
  }

  function configurarCarpetas() {
    qsa('[data-acetato-carpeta]').forEach(function (boton) {
      var contenedor = contenedorCarpeta(boton);
      if (!boton.hasAttribute('aria-expanded')) boton.setAttribute('aria-expanded', 'false');

      escuchar(boton, 'click', function () {
        var abierto = contenedor
          ? contenedor.classList.contains('acetato-carpeta-abierta')
          : boton.getAttribute('aria-expanded') === 'true';
        if (contenedor) contenedor.classList.toggle('acetato-carpeta-abierta', !abierto);
        boton.setAttribute('aria-expanded', abierto ? 'false' : 'true');
        ultimoBotonCarpeta = boton;
      });

      escuchar(boton, 'keydown', function (evento) {
        if (evento.key === 'Enter' || evento.key === ' ' || evento.key === 'Spacebar') {
          evento.preventDefault();
          boton.click();
        }
      });

      if (contenedor) {
        escuchar(contenedor, 'pointermove', function (evento) {
          if (hayReduccion() || !esRaton(evento)) return;
          aplicarInclinacion(contenedor, evento, 4);
        });
        escuchar(contenedor, 'pointerleave', function (evento) {
          if (esRaton(evento) || !evento.pointerType) quitarInclinacion(contenedor);
        });
      }
    });
  }

  function cerrarCarpetasAbiertas() {
    var abiertas = qsa('.acetato-carpeta.acetato-carpeta-abierta');
    if (!abiertas.length) return false;

    var activo = document.activeElement;
    var objetivo = null;
    abiertas.forEach(function (carpeta) {
      if (activo && carpeta.contains(activo)) {
        objetivo = qs('[data-acetato-carpeta]', carpeta);
      }
      var boton = qs('[data-acetato-carpeta]', carpeta);
      if (boton) boton.setAttribute('aria-expanded', 'false');
      carpeta.classList.remove('acetato-carpeta-abierta');
    });
    if (!objetivo && ultimoBotonCarpeta && document.contains(ultimoBotonCarpeta)) {
      objetivo = ultimoBotonCarpeta;
    }
    ultimoBotonCarpeta = null;
    if (objetivo && typeof objetivo.focus === 'function') objetivo.focus();
    return true;
  }

  /* 8. Paleta de comandos «Índice»: solo navegación. */
  function textoNormalizado(texto) {
    return String(texto === null || typeof texto === 'undefined' ? '' : texto).toLowerCase().trim();
  }

  function filtrarIndice(indice, consulta) {
    var texto = textoNormalizado(consulta);
    qsa('.acetato-indice-opcion', indice).forEach(function (entrada) {
      entrada.hidden = texto !== '' && textoNormalizado(entrada.textContent).indexOf(texto) === -1;
    });
  }

  function navegarPrimero(indice) {
    var entradas = qsa('.acetato-indice-opcion', indice);
    for (var i = 0; i < entradas.length; i += 1) {
      var entrada = entradas[i];
      if (!visible(entrada)) continue;
      var enlace = qs('a[href]', entrada);
      if (!enlace && entrada.matches && entrada.matches('a[href]')) enlace = entrada;
      if (enlace && enlace.href) {
        window.location.href = enlace.href;
        return true;
      }
    }
    return false;
  }

  function abrirIndice() {
    var indices = qsa('[data-acetato-indice]');
    indices.forEach(function (indice) {
      indice.classList.add('acetato-indice-abierto');
      var boton = qs('.acetato-indice-boton');
      if (boton) boton.setAttribute('aria-expanded', 'true');
      var input = qs('input', indice);
      if (input) {
        try {
          input.value = '';
        } catch (error) {
          /* campo de solo lectura */
        }
        filtrarIndice(indice, '');
      }
    });
    if (indices.length) {
      var campo = qs('input', indices[0]);
      if (campo && typeof campo.focus === 'function') campo.focus();
    }
    return indices.length > 0;
  }

  function cerrarIndice() {
    var cerrados = 0;
    qsa('[data-acetato-indice]').forEach(function (indice) {
      if (!indice.classList.contains('acetato-indice-abierto')) return;
      indice.classList.remove('acetato-indice-abierto');
      cerrados += 1;
    });
    if (cerrados) {
      var boton = qs('.acetato-indice-boton');
      if (boton) {
        boton.setAttribute('aria-expanded', 'false');
        if (typeof boton.focus === 'function') boton.focus();
      }
    }
    return cerrados > 0;
  }

  function alternarIndice() {
    if (qs('[data-acetato-indice].acetato-indice-abierto')) cerrarIndice();
    else abrirIndice();
  }

  function configurarIndice() {
    qsa('[data-acetato-indice]').forEach(function (indice) {
      qsa('input', indice).forEach(function (input) {
        escuchar(input, 'input', function () { filtrarIndice(indice, input.value); });
        escuchar(input, 'keydown', function (evento) {
          if (evento.key === 'Enter') {
            evento.preventDefault();
            navegarPrimero(indice);
          }
        });
      });
    });
    qsa('[data-acetato-indice-abrir]').forEach(function (boton) {
      escuchar(boton, 'click', alternarIndice);
    });
  }

  function cerrarUsuarios() {
    qsa('.acetato-usuario-boton[aria-expanded="true"]').forEach(function (boton) {
      boton.setAttribute('aria-expanded', 'false');
      var lamina = boton.parentElement
        ? qs('.acetato-usuario-lamina', boton.parentElement)
        : null;
      if (lamina) lamina.hidden = true;
    });
  }

  /* 9. Menús y cajón legacy, sin romper las páginas aún no migradas. */
  function panelDe(boton) {
    var id = boton.getAttribute('aria-controls');
    return id ? document.getElementById(id) : null;
  }

  function cerrarSubmenus() {
    qsa('.orq-menu-boton[aria-expanded="true"]').forEach(function (boton) {
      boton.setAttribute('aria-expanded', 'false');
      var submenu = panelDe(boton);
      if (submenu) submenu.hidden = true;
    });
  }

  function cerrarDockMas() {
    qsa('.acetato-dock-mas[aria-expanded="true"]').forEach(function (boton) {
      boton.setAttribute('aria-expanded', 'false');
      var panel = panelDe(boton);
      if (panel) panel.hidden = true;
    });
  }

  function cerrarMasBarra() {
    qsa('.acetato-mas > button[aria-expanded="true"]').forEach(function (boton) {
      boton.setAttribute('aria-expanded', 'false');
      var panel = panelDe(boton);
      if (panel) panel.hidden = true;
    });
  }

  function cerrarCajon() {
    var boton = qs('.orq-hamburguesa');
    var cajon = qs('#orq-cajon');
    if (boton) boton.setAttribute('aria-expanded', 'false');
    if (cajon) cajon.hidden = true;
  }

  function dentroDePanelAbierto(destino) {
    var botones = qsa('.acetato-dock-mas[aria-expanded="true"]');
    for (var i = 0; i < botones.length; i += 1) {
      var panel = panelDe(botones[i]);
      if (panel && (panel === destino || panel.contains(destino))) return true;
    }
    return false;
  }

  function configurarLegacy() {
    escuchar(document, 'click', function (evento) {
      var destino = evento.target;
      if (!destino || typeof destino.closest !== 'function') return;

      var boton = destino.closest('.orq-menu-boton');
      if (boton) {
        var abierto = boton.getAttribute('aria-expanded') === 'true';
        cerrarSubmenus();
        if (!abierto) {
          var submenu = panelDe(boton);
          boton.setAttribute('aria-expanded', 'true');
          if (submenu) submenu.hidden = false;
        }
        evento.stopPropagation();
        return;
      }

      var mas = destino.closest('.acetato-dock-mas');
      if (mas) {
        var abiertoMas = mas.getAttribute('aria-expanded') === 'true';
        cerrarSubmenus();
        cerrarMasBarra();
        cerrarDockMas();
        if (!abiertoMas) {
          var panel = panelDe(mas);
          mas.setAttribute('aria-expanded', 'true');
          if (panel) panel.hidden = false;
        }
        evento.stopPropagation();
        return;
      }

      var masBarra = destino.closest('.acetato-mas > button');
      if (masBarra) {
        var abiertoMasBarra = masBarra.getAttribute('aria-expanded') === 'true';
        cerrarSubmenus();
        cerrarDockMas();
        cerrarMasBarra();
        var laminaMas = panelDe(masBarra);
        masBarra.setAttribute('aria-expanded', abiertoMasBarra ? 'false' : 'true');
        if (laminaMas) laminaMas.hidden = abiertoMasBarra;
        evento.stopPropagation();
        return;
      }

      var usuario = destino.closest('.acetato-usuario-boton');
      if (usuario) {
        var abiertoUsuario = usuario.getAttribute('aria-expanded') === 'true';
        cerrarUsuarios();
        cerrarSubmenus();
        cerrarDockMas();
        var laminaUsuario = usuario.parentElement
          ? qs('.acetato-usuario-lamina', usuario.parentElement)
          : null;
        usuario.setAttribute('aria-expanded', abiertoUsuario ? 'false' : 'true');
        if (laminaUsuario) laminaUsuario.hidden = abiertoUsuario;
        evento.stopPropagation();
        return;
      }

      var hamburguesa = destino.closest('.orq-hamburguesa');
      if (hamburguesa) {
        var abiertoCajon = hamburguesa.getAttribute('aria-expanded') === 'true';
        cerrarSubmenus();
        cerrarDockMas();
        var cajon = qs('#orq-cajon');
        hamburguesa.setAttribute('aria-expanded', abiertoCajon ? 'false' : 'true');
        if (cajon) cajon.hidden = abiertoCajon;
        evento.stopPropagation();
        return;
      }

      if (destino.closest('#orq-cajon a')) cerrarCajon();
      if (!destino.closest('.orq-submenu') && !dentroDePanelAbierto(destino)) {
        cerrarSubmenus();
        cerrarDockMas();
        cerrarMasBarra();
        cerrarUsuarios();
      }
    });

    escuchar(document, 'keydown', function (evento) {
      var tecla = evento.key;

      if ((evento.ctrlKey || evento.metaKey) && (tecla === 'k' || tecla === 'K')) {
        evento.preventDefault();
        alternarIndice();
        return;
      }

      if (tecla === 'Escape') {
        if (cerrarIndice()) {
          evento.preventDefault();
          return;
        }
        if (cerrarCarpetasAbiertas()) {
          evento.preventDefault();
          return;
        }
        cerrarSubmenus();
        cerrarDockMas();
        cerrarMasBarra();
        cerrarUsuarios();
        cerrarCajon();
        return;
      }

      if (tecla === 'ArrowDown' && evento.target && evento.target.matches &&
          evento.target.matches('.orq-menu-boton')) {
        var submenu = panelDe(evento.target);
        if (submenu && submenu.hidden) evento.target.click();
        if (submenu) {
          var primerEnlace = qs('a', submenu);
          if (primerEnlace && typeof primerEnlace.focus === 'function') primerEnlace.focus();
        }
        evento.preventDefault();
      }
    });
  }

  /* Observación de cambios para KPIs dinámicos y fajas recién insertadas. */
  function observarCambios() {
    if (typeof window.MutationObserver !== 'function' || !document.body) return;
    var programado = false;
    var observador = new window.MutationObserver(function () {
      if (programado) return;
      programado = true;
      var aplicar = function () {
        programado = false;
        qsa('[data-acetato-kpi], .orq-total').forEach(function (elemento) {
          if (elemento.dataset.acetatoContado === '1') return;
          if (observadorKpis) observadorKpis.observe(elemento);
          else contarKpi(elemento);
        });
        actualizarFajas();
      };
      if (typeof window.requestAnimationFrame === 'function') window.requestAnimationFrame(aplicar);
      else aplicar();
    });
    try {
      observador.observe(document.body, {
        childList: true,
        subtree: true,
        attributes: true,
        attributeFilter: ['class', 'aria-current']
      });
    } catch (error) {
      /* no se puede observar: la página sigue funcionando */
    }
  }

  function iniciar() {
    entradaPorSesion();
    actualizarContador(leerClave('orq_carrito_count') || '0', false);

    escuchar(document, 'acetato:contador', function (evento) {
      var detalle = evento && evento.detail ? evento.detail : {};
      actualizarContador(detalle.cantidad);
    });

    configurarKpis();
    configurarVuelo();
    configurarCarpetas();
    configurarIndice();
    configurarLegacy();
    configurarInclinacion();
    actualizarFajas();
    escuchar(window, 'resize', alRedimensionar);
    observarCambios();
  }

  window.Acetato = {
    actualizarContador: actualizarContador,
    abrirIndice: abrirIndice,
    cerrarIndice: cerrarIndice
  };

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', iniciar, { once: true });
  } else {
    iniciar();
  }
})();
