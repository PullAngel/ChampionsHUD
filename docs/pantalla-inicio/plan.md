# Plan: pantalla de inicio nueva

Escrito el 2026-12-26 para ejecutarlo en otra sesión (Sonnet 5.6). La referencia visual es [`maqueta.html`](maqueta.html): abrir con `?e=permisos`, `listo`, `activo` o `cortado`; `&quieto` saltea la apertura.

**Estado:** implementado el 2026-12-26. Un cambio respecto del plan: para volver a autorizar se reemplaza la captura en vez de reiniciar el servicio.

## Qué está mal hoy

1. No comparte identidad con el HUD: fondo plano, `[OK]` / `[  ]` como iconos, tipografía del sistema.
2. En el SM-A556E el botón principal queda fuera de pantalla: hay que desplazarse para activar.
3. El texto de ayuda es falso. Dice "mantené presionada la burbuja" para cerrar; desde hace tiempo se cierra arrastrándola a la X. `ScreenCapture.ensure()` repite el mismo error.
4. No sabe si el HUD ya está activo: siempre ofrece "Activar".
5. Si Android corta la captura, volver a activar no la recupera: `onStartCommand` ignora el permiso nuevo porque `capture != null`, aunque esté muerta (`dead`).

## Qué se agrega, y por qué

| Función | Problema real que resuelve |
|---|---|
| Un solo botón que cambia según el estado, siempre visible | Puntos 2 y 4 |
| Activar **y abrir el juego** | Hoy manda la app al fondo y hay que buscar el juego a mano |
| Ver y elegir el equipo activo | Hay varios equipos guardados; jugar con el equivocado arruina todos los cálculos |
| Avisar de huecos en el equipo | Sin movimientos no hay daño; una especie que falta en los datos rompe la pestaña FIELD |
| Regulación y antigüedad de los datos | Las estimaciones salen de ahí, y hoy hay que entrar a SETUP para saber de cuándo son |
| Volver a autorizar la captura | Punto 5 |
| Gestos correctos de la burbuja | Punto 3 |

**Se descarta:** noticias, estadísticas, historial, consejos del día y tarjeta de "combate en curso" (el combate ya se recupera solo). El botón de actualizar datos espera a que `DATA_URL` tenga una dirección: hoy está vacía. El modo demo sigue diferido en `future.md`.

## Decisión técnica

La pantalla pasa a ser `assets/home.html` dentro de un WebView, con `MainActivity` como puente. Motivos: comparte fuente, iconos y colores con el HUD; se prueba en el PC sin compilar, que es el riesgo que señala `future.md`; y no suma dependencias. Costo: hay que evitar el parpadeo de carga (etapa 3).

Los permisos y el servicio siguen en Kotlin. `home.html` solo muestra estado y pide acciones.

### Puente `Home`

| Método | Devuelve o hace |
|---|---|
| `state()` | `{"overlay":bool,"notify":bool,"hud":"off"\|"on"\|"cut","game":bool}` |
| `loadTeam()`, `loadDex()`, `loadMeta()` | El JSON crudo, con `TeamStore` y `DataRepository` |
| `setActiveTeam(id)` | Cambia solo `activeId`. Devuelve `false` si el HUD no está en `off` |
| `next()` | El permiso que falte o, con todo listo, el pedido de captura |
| `openGame()`, `stop()` | Abre el juego; apaga el servicio |
| `ready()` | La página ya pintó |

Los métodos de `@JavascriptInterface` corren fuera del hilo principal: toda acción de interfaz va en `runOnUiThread`. En `onResume`, y al cambiar el servicio, Kotlin llama a `window.refresh()`. El WebView carga solo el archivo local y bloquea cualquier otra navegación.

## Etapas

Rama nueva `feat/pantalla-inicio`, desde `feat/rediseno-visual`. Un commit por etapa.

### 1. Estado del servicio (Kotlin)
- `OverlayService`: `companion object` con `@Volatile var status` (`off`, `on`, `cut`). Pasa a `on` cuando la captura arranca, a `cut` en `MediaProjection.onStop` o si `START_STICKY` lo revive sin permiso, y a `off` en `onDestroy`.
- `ScreenCapture`: aceptar un callback `onDead` y corregir los dos textos de "mantené la burbuja".
- Volver a autorizar: al recibir el permiso nuevo, detener el servicio y arrancarlo otra vez. El combate se conserva en `battle.json`; comprobar que el último guardado termina antes de que el servicio nuevo lo lea.

**Listo cuando:** cortar la captura desde Android deja `cut`, y volver a autorizar permite escanear.

### 2. `home.html` con datos reales
- Partir de la maqueta y quitar los datos de ejemplo. Sin puente, usar datos ficticios para poder abrirla en el PC.
- Especies: repetir el esquema de claves de `loadDex()` (`num`, y `900000+…` para formas alternativas) y `DEX_FIX`. **No** resolver por nombre.
- Avisos, en este orden y como máximo dos: especie ausente de los datos; menos de 6; sin movimientos; datos de más de 60 días. El umbral es una propuesta. No afirmar que la regulación venció: la app no lo sabe.
- Los avisos describen, no aconsejan (decisiones #1, #19 y #21).
- Selector de equipo: lista propia dentro de la página, con filas de al menos 48 px y desplazamiento. Solo con el HUD en `off`; si está activo, su WebView pisaría el cambio al guardar.
- Sin `team.json`, decir "Todavía no cargaste un equipo" y explicar que se carga en TEAM. No mostrar el equipo por defecto como si fuera del usuario.
- Escapar los nombres de equipo antes de insertarlos: los escribe el usuario.
- Tests en `tests/run.js`: mismas claves que `loadDex()`, avisos, equipo ausente, `v:1` y nombre con `<`.

**Listo cuando:** los cuatro estados se ven bien en 832×384 y 640×360, con el botón principal siempre a la vista.

### 3. `MainActivity` y apertura
- Reemplazar las vistas por el WebView y el puente. Conservar los `registerForActivityResult`, los márgenes de las barras y `sensorLandscape`.
- Apertura de 0,9 s: la lente se enciende, las dos tapas se separan y la lente viaja a su lugar. Solo en arranque en frío; no al volver de Ajustes ni del juego. Un toque la saltea, y se omite si el sistema tiene las animaciones desactivadas.
- Android 12+ muestra su propia pantalla de carga: ponerle `windowSplashScreenBackground` rojo de carcasa y el icono de la lente en `values-v31`, para que empalme. En 10 y 11, el mismo rojo en `windowBackground`.
- Retener el primer dibujo con `OnPreDrawListener` hasta `ready()`, con un tope de 1,5 s para no quedar bloqueado nunca.

**Listo cuando:** no hay destello blanco ni negro entre tocar el icono y ver la pantalla.

### 4. Abrir el juego
- Con el teléfono conectado, obtener el paquete: `adb shell pm list packages | grep -iE "poke|champ"`. **No adivinarlo.**
- Declararlo en `<queries>` del manifiesto y abrirlo con `getLaunchIntentForPackage`.
- Si no está instalado, el botón dice "Activar el HUD" y se mantiene el comportamiento actual.

### 5. Verificación y cierre
- `node tests/run.js` y `python validate_data.py`.
- Compilar en segundo plano, instalar con `-r -t` y conservar los datos. Antes, respaldar `team.json` y `battle.json`.
- En el teléfono: permisos desde cero, activar, volver, apagar, cortar la captura, cambiar de equipo y confirmar en TEAM, y tamaño de letra grande.
- Quitar permisos o cortar la captura lo hace Angel, igual que aceptar los avisos de Android.
- Actualizar `docs/decisions.md` (#28), `future.md`, `roadmap.md` y `architecture.md` en el mismo commit que el código.

## Notas para quien lo ejecute

- No tocar el motor de `hud.html`. El fallo de FIELD con especies ausentes se avisa acá; arreglarlo es otra tarea.
- Los commits necesitan la dirección `noreply` de GitHub: con el correo personal, GitHub rechaza la subida.
- Nombres reales de Pokémon solo dentro de la app; cualquier captura para publicar usa las criaturas inventadas.
- `capturas-portafolio/` queda fuera de git.
