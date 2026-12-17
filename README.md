# Semáforo inteligente — PySide6 + YOLO26n

Prototipo de escritorio para analizar una intersección a partir de un video o una webcam, estimar la demanda en dos vías y probar decisiones con **semáforos virtuales**. El sistema es demostrativo: **no se conecta a semáforos reales, controladores físicos ni equipos externos**.

## Funcionalidades

- Abrir archivos de video o seleccionar una webcam.
- Detección de personas, automóviles, motocicletas y semáforos con `yolo26n.pt` (YOLO26n).
- Seguimiento con ByteTrack e historial temporal para estabilizar clases.
- Polígonos existentes de carril/zona: dibujar, editar vértices, renombrar, eliminar, mostrar/ocultar, incluir/excluir y guardar/cargar JSON.
- Asignación de cada zona activa a **Vía A**, **Vía B** o **Sin asignar**.
- Conteo único de vehículos confirmados por ID ByteTrack, presencia por vía y estimación visual de vehículos detenidos/tiempo de espera.
- Recomendación sensible a demanda, espera, verde mínimo/máximo y tiempo máximo sin servicio.
- Máquina de estados virtual con verde, amarillo y despeje todo-rojo; ambas vías incompatibles nunca reciben verde a la vez.
- Dos semáforos virtuales, estado de fase, temporización, métricas estimadas e historial de decisiones.
- Configuración de duraciones de las fases desde **Tiempos de fase**.
- **Probar simulación**: permite ejercitar el controlador con demanda sintética sin video, cámara o YOLO.
- Pausar, reanudar y detener el análisis. La inferencia se ejecuta en un hilo de trabajo; la interfaz se actualiza mediante señales Qt.

## Requisitos e instalación

Se recomienda Python 3.10+ y un entorno virtual. No se agregaron dependencias: se mantienen PySide6, OpenCV, NumPy y Ultralytics del proyecto.

### Windows (PowerShell)

```powershell
py -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

### Linux

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
python main.py
```

YOLO/Ultralytics descargará `yolo26n.pt` al iniciar si el modelo aún no está disponible. La velocidad depende del hardware, la resolución y el tamaño de inferencia.

## Uso con grabación o cámara

1. Pulsa **Abrir vídeo** o **Webcam** y después **Iniciar análisis**.
2. Con un fotograma visible, pulsa **Dibujar carril** para crear las zonas que representen áreas de aproximación/espera de la intersección.
3. En cada tarjeta de zona, deja **Analizar** habilitado y asigna la zona a **Vía A** o **Vía B**. Una vía puede estar compuesta por más de una zona; configura al menos una zona activa para cada vía.
4. Usa **Guardar zonas** para conservar la configuración. Las coordenadas normalizadas se adaptan al tamaño del video siempre que el encuadre sea el mismo.
5. Observa los conteos, la estimación de demanda y las dos señales virtuales. Puedes modificar los tiempos con **Tiempos de fase**; se aplican al próximo análisis o simulación.

Para la grabación de prueba incluida en `videos/` se añadió una configuración provisional en `videos/zonas_interseccion.json`: **Vía A** corresponde a la aproximación derecha y **Vía B** a la aproximación izquierda. Puedes cargarla con **Cargar zonas** y ajustar sus vértices o asignaciones si el encuadre cambia.

Si una vía no tiene zona activa asignada, sus mediciones se muestran como **Sin configurar** y el algoritmo evita cambiar por una comparación de demanda incompleta (se mantiene la fase hasta que corresponda el límite máximo configurado). El límite máximo también evita dejar una vía en verde indefinidamente.

### Controles por zona

- **Ver** solo controla la visualización del polígono.
- **Analizar** incluye/excluye esa zona de la medición.
- La asignación a Vía A/B determina a qué aproximación se reporta la detección.
- Si hay zonas solapadas, la asignación espacial usa el primer polígono que contiene el punto inferior central de la caja.

## Algoritmo y tiempos predeterminados

La estimación por vía usa tracks confirmados de automóvil/motocicleta dentro de las zonas activas. El conteo acumulado utiliza cada ID una sola vez por sesión; si un mismo track atraviesa zonas de ambas vías, conserva la primera vía observada para el conteo, aunque su presencia actual puede aparecer en la zona actual. La espera se estima con el desplazamiento del punto inferior central de la caja en coordenadas normalizadas. Un track se considera detenido tras observación de movimiento bajo y confirmación temporal; el resultado es una **estimación visual**, no una medición física.

La puntuación de demanda combina vehículos presentes, vehículos esperando y tiempo medio de espera de los tracks detenidos. Se compara con la muestra anterior y se informa su variación como **SUBE**, **BAJA** o **ESTABLE**. La recomendación compara ambas puntuaciones y esperas, aplica un margen para evitar oscilaciones y favorece la vía que exceda el tiempo máximo sin servicio. No se presenta la espera media como cero cuando no hay muestras suficientes: se indica **no disponible**.

Valores iniciales configurables para la simulación:

- Verde mínimo: **8 s**.
- Verde máximo: **35 s**.
- Amarillo: **3 s**.
- Despeje todo-rojo: **1.5 s**.
- Espera máxima antes de priorizar: **50 s**.

Secuencia de cambio: verde actual → amarillo de esa vía → ambas vías en rojo durante el despeje → verde de la otra vía. La lógica está en `simulation/traffic_controller.py` y no depende de YOLO; se puede probar con `Probar simulación` o mediante pruebas unitarias.

## Simulación sin video

Pulsa **Probar simulación** para iniciar una demanda sintética que alterna entre las vías y ver las transiciones virtuales. Este modo prueba la máquina de estados, no evalúa visión artificial ni representa datos de tráfico reales. Detén la simulación antes de iniciar procesamiento de video.

## Parámetros de detección

Se mantienen en `vision/detection_worker.py`:

- Confianza YOLO: `0.20`.
- Tamaño de inferencia: `960`.
- Clases COCO: persona (0), automóvil (2), motocicleta (3) y semáforo (9).
- Confirmación temporal de vehículos: mínimo 5 detecciones, 0.5 s y 60 % de votos.
- Confirmación de semáforos: mínimo 3 detecciones, 0.2 s y 55 % de votos.

Los valores son experimentales y pueden requerir ajuste al encuadre y calidad del material.

## Pruebas

Desde la carpeta del proyecto:

```bash
python -m unittest discover -v
```

Las pruebas actuales cubren conteo sin duplicados, cruce de zonas, disponibilidad de métricas, prioridad por demanda, transición verde/amarillo/todo-rojo, exclusividad de verdes y límite máximo de verde. No requieren modelo ni cámara.

## Limitaciones

- La espera se estima por desplazamiento de cajas normalizadas. Perspectiva, vibración de cámara, oclusiones, escala y calidad del seguimiento pueden clasificar mal un vehículo detenido; calibra zonas con grabaciones representativas.
- Los conteos únicos dependen de la continuidad y calidad de ByteTrack. Un ID perdido/reasignado puede causar omisiones o duplicados entre tracks.
- El conteo acumulado es por sesión, no un conteo de cruces basado en una línea virtual; el primer carril asignado a cada track determina su vía de conteo.
- Si las zonas se solapan, la pertenencia queda determinada por el primer polígono que coincide.
- Los colores HSV del semáforo **real** detectado en el video siguen siendo experimentales y no influyen en las luces virtuales.
- Las temporizaciones son valores de demostración configurables, no están certificadas para operación vial. El prototipo no debe emplearse para controlar una intersección real ni permite afirmar una reducción de congestión urbana.

## Estructura

```text
main.py
analysis/
  recommendation_engine.py
  traffic_analyzer.py
simulation/
  traffic_controller.py
ui/
  lane_card.py
  video_canvas.py
  virtual_traffic_light.py
vision/
  detection_worker.py
  zones.py
tests/
  test_traffic_analyzer.py
  test_traffic_controller.py
```
