[English](README.md) | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | **Español** | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Mesa óptica

Complemento gratuito para Blender: monte su sistema óptico en una mesa virtual y vea adónde va la luz antes de tocar el real. Láseres, lentes, espejos, redes de difracción, interferencia y difracción, con medidas reales, en 3D, al instante y en 12 idiomas.

![Mesa óptica](docs/images/cover.jpg)

> **Versión de prueba.** Buscamos personas que trabajen con óptica para probarlo antes de la primera versión completa. Haga la [prueba de 10 minutos](docs/TRIAL.md) (en inglés) y [cuéntenos el resultado](https://github.com/n2elixai/optical-table/issues/new/choose), aunque todo funcione. Lo que más ayuda son los informes desde Windows y Linux y las comparaciones con un montaje real.

| | |
|---|---|
| ![Interferencia](docs/images/interferometer.png) Interferencia | ![Difracción](docs/images/diffraction.png) Difracción |
| ![Cámara y medidor de potencia](docs/images/spectrometer.png) Cámara y medidor de potencia | ![Plano de montaje imprimible](docs/images/layout-plan.png) Plano de montaje imprimible |

**Probado con:** Blender 4.2 LTS y 5.3 en macOS. En Windows y Linux solo se han ejecutado pruebas automáticas; nadie ha revisado todavía la ventana allí. Los resultados se han comparado con fórmulas de libros de texto y con [24 sistemas de la literatura](literature/COMPARISON.md) (en inglés). Aún falta la comparación con un montaje medido.

## Instalación

1. Descargue `optical_table-0.12.0.zip` de la [página de versiones](https://github.com/n2elixai/optical-table/releases). No lo descomprima.
2. En Blender: Edit > Preferences > Get Extensions > flecha arriba a la derecha > **Install from Disk** y elija el archivo.
3. Pulse **N** en la vista 3D y abra la pestaña **Optics**. Elija el idioma en la lista con el icono del globo, arriba.

## Primeros pasos

1. Pulse **Nueva mesa óptica** y elija una mesa vacía o un ejemplo, como **Espejo + lente**.
2. Añada un componente: se coloca en el orificio más cercano al cursor 3D.
3. Muévalo con **G** y gírelo con **R Z**; los rayos se actualizan al instante. **Ajustar a los orificios** lo alinea con la cuadrícula de 25 mm.
4. Introduzca las medidas de la hoja de datos. No use la escala (S).
5. En **Resultados** verá la posición, el tamaño del punto, la potencia y el recorrido en la pantalla.

Manual completo: [English](README.md) · [Türkçe](README.tr.md)

## Qué no incluye

- Difracción en los bordes de lentes y espejos; solo difracta el iris.
- Ángulos de difracción muy grandes: el cálculo es paraxial.
- Franjas debidas a aberraciones de las lentes.
- Absorción dentro del vidrio.

Esta traducción aún no ha sido revisada por hablantes nativos. [Proponer una corrección](https://github.com/n2elixai/optical-table/issues/new/choose).

## Licencia

GPL-3.0-or-later, véase [LICENSE](LICENSE). Los datos de vidrios incluidos son CC0 (refractiveindex.info). El complemento no está vinculado a Blender ni a ningún fabricante de componentes.
