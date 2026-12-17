# Semáforo inteligente — Interfaz PySide6 + YOLO26n

Aplicación de escritorio para analizar vídeos de tráfico o una webcam. Esta versión es **solo de observación**: detecta vehículos y semáforos, pero no modifica luces ni se comunica con Godot/Unity.

## Funciones

- Selección de archivo de vídeo o webcam.
- Detección de personas, automóviles, motocicletas y semáforos con `yolo26n.pt`.
- Seguimiento con ByteTrack e historial temporal para estabilizar las clases.
- Estimación experimental del color del semáforo mediante HSV.
- Dibujo de polígonos para delimitar carriles desde el visor.
- Activación independiente por carril: **Ver** controla la visibilidad del polígono y **Analizar** incluye/excluye ese carril del análisis.
- Selección de carril, edición de vértices arrastrándolos, renombrado y eliminación.
- Guardar y cargar la configuración de carriles en JSON.
- Pausar, reanudar y detener el análisis.

## Instalación en Arch Linux

Se recomienda utilizar un entorno virtual:

```bash
sudo pacman -S python python-pip

python -m venv .venv
source .venv/bin/activate
python -m pip install --upgrade pip
pip install -r requirements.txt
```

Si la instalación de PySide6 o alguna dependencia falla en tu sistema, revisa que el entorno virtual esté activado y que estés usando una versión de Python compatible con las ruedas disponibles.

## Ejecutar

Desde la carpeta del proyecto:

```bash
python main.py
```

Al iniciar, selecciona **Abrir vídeo** o **Webcam**, y luego pulsa **Iniciar análisis**. La primera ejecución descargará los pesos `yolo26n.pt` si todavía no están disponibles.

## Dibujar carriles

1. Inicia el vídeo para que aparezca un fotograma en el visor.
2. Pulsa **Dibujar carril** y asigna un nombre.
3. Haz clic sobre la calzada para agregar vértices del polígono.
4. Pulsa **Finalizar**. Se requieren al menos tres puntos.
5. Repite para crear más carriles.
6. Selecciona un carril en la lista para renombrarlo, eliminarlo o editar sus vértices.

Para editar vértices, selecciona el carril y pulsa **Editar vértices del seleccionado**. Arrastra los círculos blancos y después pulsa **Terminar edición**.

## Interruptores por carril

- **Ver**: muestra u oculta el polígono en el visor. No cambia qué detecciones se analizan.
- **Analizar**: si está desactivado, los vehículos ubicados en ese polígono se muestran atenuados y no se consideran vehículos válidos de ese carril.

Cuando existen carriles, los autos y motocicletas que están fuera de todos los polígonos no se consideran parte de un carril. Los semáforos se siguen detectando en cualquier parte de la imagen. Si no se define ningún carril, los vehículos se analizan en toda la imagen.

## Guardar y cargar carriles

Utiliza **Guardar zonas** para crear un archivo `zonas.json` y **Cargar zonas** para reutilizarlo. El formato utiliza coordenadas normalizadas entre 0 y 1, por lo que se adapta a distintas resoluciones siempre que se mantenga el mismo encuadre de cámara.

También puede importar los archivos antiguos creados por el editor OpenCV, que utilizan la clave `zones`.

## Parámetros del detector

Los parámetros predeterminados se encuentran en `vision/detection_worker.py`:

- Confianza YOLO: `0.20`.
- Tamaño de inferencia: `960`.
- Clases COCO: persona (0), automóvil (2), motocicleta (3) y semáforo (9).
- Confirmación temporal inicial de vehículos: al menos 5 detecciones, 0.5 segundos y 60 % de votos de clase.
- Confirmación de semáforos: al menos 3 detecciones, 0.2 segundos y 55 % de votos.

Estos umbrales son valores iniciales experimentales. Se deben ajustar con los vídeos de prueba.

## Limitaciones conocidas

- El reconocimiento del color rojo/amarillo/verde es una estimación HSV dentro del recuadro detectado por YOLO. No es todavía un clasificador fiable del estado luminoso.
- El punto de asignación al carril es el centro inferior de la caja del objeto. En imágenes con mucha perspectiva puede ser necesario ajustar la lógica.
- La inferencia de YOLO se realiza en un hilo de trabajo para mantener la interfaz receptiva. El rendimiento depende del hardware y de `imgsz`.
- Esta aplicación no controla semáforos, no envía órdenes y no tiene comunicación con Godot/Unity.

## Estructura

```text
semaforo_pyside6/
├── main.py
├── requirements.txt
├── README.md
├── ui/
│   ├── lane_card.py
│   └── video_canvas.py
└── vision/
    ├── detection_worker.py
    └── zones.py
```
