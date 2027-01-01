**English** | [Türkçe](README.tr.md) | [简体中文](README.zh.md) | [हिन्दी](README.hi.md) | [Español](README.es.md) | [العربية](README.ar.md) | [Français](README.fr.md) | [বাংলা](README.bn.md) | [Português](README.pt.md) | [Bahasa Indonesia](README.id.md) | [Deutsch](README.de.md) | [日本語](README.ja.md) | [License](LICENSE)

# Optical Table

A free Blender add-on: build an optical setup on a virtual breadboard and see where the light goes before you touch the real one. Lasers, lenses, mirrors, gratings, interference and diffraction, at real dimensions, live in 3D and in 12 languages.

![White light split by a prism on the virtual optical table](docs/images/cover.jpg)

> **Trial version.** We are looking for people who work with optics to try it before the first full release. Please follow the [10-minute trial](docs/TRIAL.md) and [report what you find](https://github.com/n2elixai/optical-table/issues/new/choose), even if everything works. Reports from Windows and Linux and comparisons with a real setup help the most.

| | |
|---|---|
| ![Interference fringes behind a Mach-Zehnder interferometer](docs/images/interferometer.png) Interference | ![Double slit fringes and pinhole rings](docs/images/diffraction.png) Diffraction |
| ![Grating spectrometer with camera and power meter](docs/images/spectrometer.png) Camera and power meter | ![Printable plan with hole numbers and parts list](docs/images/layout-plan.png) Printable layout plan |

**Tested with:** Blender 4.2 LTS and 5.3 on macOS; the same versions on Windows and Linux by automatic tests only, without a person looking at the window. Results are checked against textbook formulas and [24 systems from the literature](literature/COMPARISON.md); a comparison with a measured setup is still missing. See [Not included](#not-included) for the limits.

## Install
1. Download `optical_table-0.12.1.zip` from the [releases page](https://github.com/n2elixai/optical-table/releases). Do not unpack it.
2. Blender: Edit > Preferences > Get Extensions > arrow at the top right > **Install from Disk** and choose the file.
3. Press **N** in the 3D view and open the **Optics** tab.

## Language
The add-on starts in English. Change it in the list with the globe icon at the top of the panel; the choice is remembered:
English, Türkçe, 简体中文, हिन्दी, Español, العربية, Français, বাংলা, Português, Bahasa Indonesia, Deutsch, 日本語.
After English and Turkish, the order follows the total number of speakers (Ethnologue 2026).

- The translations have not been reviewed by native speakers yet. To correct one, edit `optical_table/locale/<code>.json`.
- Blender cannot draw Hindi and Bengali conjunct letters, so some letters appear separated in these two languages.
- Existing parts keep their names when the language changes. In Hindi, Arabic and Bengali, new parts get English names.
- CSV headers are English in every language.

## Use
1. **New optical table**: an empty table or a ready example. It opens a separate scene and does not touch the current one.
2. **Add component**: the part goes to the hole nearest to the 3D cursor (move the cursor with Shift + right click).
3. Move the part with **G** and turn it with **R Z**; the rays update live. **Snap to holes** aligns it to the 25 mm grid.
4. Enter sizes under **Selected component**. Do not use scale (S).
5. **Results**: position, spot size, power and path on the screen. Select a source to list its path surface by surface.
6. Select a screen and press **Move to best focus**: it slides along the beam to the smallest spot. If the beam does not focus after the last component, the screen stays where it is.
7. Misalignment: select the screen, press **Set reference**, then move a part; the shift is shown in mm.

Light reaches a component along its local +X direction (the front face of a mirror looks to local -X). Angles follow from this.

## Light sources
New sources behave like real ones and are drawn as a glowing 3D body with the true width of the beam:

- **Laser beam**: enter the 1/e² beam diameter and the full divergence (mrad) from the datasheet. With divergence 0 it is calculated from the diameter, wavelength and M². A second axis makes the beam elliptical. The beam spreads with distance and focuses to a waist of finite size, not to a point.
- **Laser diode**: enter the two angles from the datasheet. They must be FWHM values; some manufacturers print 1/e² angles instead (divide those by 1.7).
- **LED / lamp**: size of the glowing surface, viewing angle and spectral width. Wide cones are drawn as separate rays in 3D.
- Examples: **New optical table > Laser diode + lens** and **LED + lens** show each source bare and with a collimating lens.
- **Ideal rays**: the thin lines of earlier versions, useful for following a path. Files from earlier versions open with this model.

**Load spectrum** replaces the wavelength with the manufacturer's measured spectrum. **Settings > Draw light as** switches between beam and rays.
The screen shows the beam width as D4σ (equal to the 1/e² diameter for a Gaussian beam). Very thin beams are drawn slightly wider so they stay visible; the numbers are not affected.

## Interference
When two beams from the same **Laser beam** or **Laser diode** overlap on a screen, the fringes appear on the screen and, magnified, under **Results**, with contrast, fringe spacing and path difference. The power shown then includes interference.

- Examples: **New optical table > Michelson interferometer** and **Mach-Zehnder interferometer**.
- Select a mirror and change **Fine shift (µm)** to move the fringes. Half a wavelength (0.3164 µm for a HeNe laser) moves them by one full fringe in a Michelson.
- Real beams are small, so the fringes are too. **Enlarge fringes** on the screen only changes the drawing, not the numbers.
- **Coherence length**: the path difference at which the contrast falls to 37%. 0 means unlimited. White light and lasers with a spectral width lose their fringes by themselves when the arms differ.
- LED and Ideal rays do not produce fringes.
- The fringe spacing λ/(2θ) from textbooks holds for a collimated beam. A spreading beam has curved wavefronts, so its spacing is different; the add-on includes this.

## Diffraction
Laser light that meets an **Iris**, **Pinhole** or **Double slit** spreads as in reality: rings behind a round hole, fringes behind slits, a bright spot in the middle of the shadow of a small round obstacle. The pattern is drawn on the screen and under **Results**, near and far from the opening and in the focus of a lens.

- Example: **New optical table > Double slit + pinhole**.
- **Opening** of the iris: round, slits (number, width, height, distance) or a round obstacle. Turn the component about X to tilt the slits.
- Several openings may follow one another. A pinhole in the focus of a lens cleans the beam (spatial filter); **Results** and the power meter show how much light gets through.
- **Brighten faint light** on the screen makes weak rings visible; the numbers do not change. For exact profiles use a camera.
- A laser with M² above 1 gives a blurred pattern, as in reality. LEDs and ideal rays pass geometrically, without diffraction.
- If the opening does not cut the beam noticeably (less than 1/100000 of the power), the beam continues unchanged.
- Behind an opening the drawn beam and the spot size (RMS, D4σ) follow only the bright central part. Read ring and fringe sizes from the picture or the width at half height.

## Polarization
- Each source has a **Polarization**: unpolarized (default), linear with an angle, or circular. 0° is horizontal, 90° is vertical.
- Components: **Polarizer**, **λ/2 plate**, **λ/4 plate**, other retardance, and **Polarizing cube** (passes horizontal, reflects vertical).
- Example: **Wave plate + polarizing cube**. Turn the plate's **Optical axis angle** and the power moves from one screen to the other.
- **Results** shows the polarization of a single beam on a screen. Uncoated glass (Brewster angle) and total internal reflection also change polarization.
- Polarizers, wave plates and the polarizing cube are ideal: no loss and perfect extinction. Mirrors add no phase difference between the two polarizations.

## Diffraction grating and parabolic mirror
- **Diffraction grating**: reflective or transmissive. Enter the lines per mm, the order and its efficiency from the datasheet. The lines are vertical; positive orders turn toward the local +Y side. The chosen order and, if wanted, the zero order are followed; the rest of the light counts as lost. The panel shows the Littrow angle and warns when the order does not form.
- **Load efficiency data** uses the manufacturer's efficiency curve instead of a single value.
- **Parabolic mirror**: enter the reflected focal length (RFL) and the off-axis angle from the datasheet. A parallel beam arriving along local +X is focused on the local +Y side of the mirror; light from the focus leaves parallel. To focus to the other side, turn the mirror by 180° about its local X axis.
- Example: **New optical table > Spectrometer**.

## Camera and power meter
Choose them with the **Type** of a screen or under **Add component**.

- **Camera**: enter the number of pixels and the pixel size. **Results** shows the picture on the sensor with horizontal and vertical profiles through the brightest point, the peak (mW/mm²) and the width at half height. **Save camera picture** writes a 16-bit gray PNG or a CSV. Large pictures are binned (192 × 192 cells at most); the peak and width of a narrow spot are still measured separately, close up.
- **Power meter**: gives the power that enters a round sensor in mW and dBm, and tells you when part of the light misses it.
- The picture is ideal: no noise, saturation, exposure time or wavelength response of the sensor.
- Clipped or aberrated beams and LEDs are drawn from the rays with smoothing; fine detail is limited by the number of rays.

## Tolerances
The **Tolerances** section shows how much the result suffers when the real components sit slightly shifted or turned.

1. Enter the largest shift (± mm) and angle error (± °) you expect when placing the components. Select a component to give it its **Own** values, or **None** to treat it as exactly placed.
2. Press **Calculate tolerances**. The calculation runs in the background and the components in the scene do not move. Small setups take a few seconds, interferometers up to about half a minute.
3. The result has two parts: **Largest effects, one at a time** shows which error of which component does the most harm; the numbers above it are the values that 9 of 10 setups stay below when all components have random errors at once.
4. Choose spot position, spot size, power or fringe contrast as the **Criterion** and enter the limit you allow; you see what percentage of setups stays within it.

- Random errors are equally likely anywhere between the ± limits and are the same in every run, so results can be repeated.
- A component turns about its own center. The screen used for measuring counts as exactly placed unless it has its own values.
- No realignment is assumed. For adjustable mounts enter the error left after adjustment, not the mounting error; for interferometers the difference is very large.
- Manufacturing errors of the components (radius, thickness, glass) are not included.

## Layout plan and parts list
**Results > Save layout plan** makes a single printable page for building the setup on a real table. It opens in the web browser; print it or save it as PDF from there.

- **Drawing:** the table from above with its holes, the numbered components and the light path. The numbers follow the light.
- **Placement:** the nearest hole of each component, its shift from that hole, its angle and its height above the table. The shifts are to the right and up as seen in the drawing. **Snap to holes** brings them to zero.
- **Parts list:** identical components are counted together, with their sizes and, for imported components, the data source.
- **Path of the center ray:** the distance from the source to every surface the light meets.

**Save parts list as CSV** writes the same positions for a spreadsheet.

Positions belong to the optic, not to its post: a mirror is measured at its front face, a lens at its center. Leave room for your own mounts, posts and clamps; they are not in the list. Without a table in the scene, positions are given in mm from the origin.

## Aspheric and cylindrical lenses
Add an **Aspheric lens** or **Cylindrical lens** and enter the radius, conic constant (k) and terms from the datasheet.
The terms are the coefficients of r², r⁴, r⁶… in order (mm); if the datasheet starts at r⁴, write 0 first.
A cylindrical lens focuses in the horizontal plane, or in the vertical plane when **Axis angle** is 90°. If **Length** is above zero the lens is rectangular.

## Loading a component from any manufacturer
The light follows the data you load; it does not matter who made the part. There are three ways:

**A. Design file**
1. Download the part's **Zemax (.zmx)** or **CODE V (.seq)** file. A **.zip** that contains one also works. Zemax archives (.zar) do not.
2. Choose **Catalog and library > Import lens file**, or drag the file into the 3D view.
3. The add-on calculates the focus itself and compares it with the value in the file (✓ or a warning).
   Compare radius, thickness, glass and diameter with the datasheet. Some files contain only the clear aperture; correct the diameter if so. If you enter the catalog EFL/BFL, the difference is shown, with a warning above 1%.
4. **Add**: the part goes to the table and into your personal library. Later, use **Add from library**.

**B. Datasheet**: choose **Enter datasheet values** and type the radii, thicknesses, glasses and diameter. EFL and BFL are compared while you type.

**C. Measured curves**: select a component and choose **Load coating data** (reflectance or transmission) or, for a source, **Load spectrum**. CSV, TXT and XLSX files with wavelength and value columns are read. The curve then decides how much light is reflected or passes at each wavelength; angle and polarization are not included.

Checked with real files: 16 from Thorlabs, 6 from Edmund Optics (.zmx and .seq), 3 from Newport (two in .zip) and 2 from OptoSigma, plus one Newport coating table. In every file the calculated focus agrees with the manufacturer's value within 0.004 mm. Files from other manufacturers have not been tried yet.

Aspheric (conic + even-order terms), cylindrical and acylindrical lenses are read too. Flat glass such as a laser diode window is skipped, and the dialog says so.
Data for molded glass (D-ZK3M, D-LAK6_MOLD) and B270 is approximate; see `glasses.py`.

The glass catalogs of SCHOTT, OHARA, HOYA, CDGM, SUMITA and HIKARI (1580 glasses, data from refractiveindex.info, CC0) are included.
For glasses that are not listed, import the manufacturer's **.agf** catalog (formulas 1, 2, 6 and 11). Otherwise the glass is approximated from nd and Vd, which should only be used in visible light.
A lens with unknown glass or intersecting surfaces is shown in red and blocks the light.

Do not redistribute manufacturers' files with the add-on; everyone should load the files they downloaded.

## Not included
- Diffraction at the edges of lenses, mirrors and other components; only the iris (round, slits, obstacle) diffracts. Put an iris in front of a lens to see the effect of its edge.
- Very wide diffraction angles: the calculation is paraxial, so openings of only a few wavelengths are approximate. Polarization effects of narrow slits are not included.
- Fringes from lens aberrations: each wavefront is a plane or a curved (quadratic) surface.
- Posts and mounts are only visual and do not block light. The table, source body, screen and lens edges do.
- Aspheric/parabolic mirrors, odd-order and toroidal surfaces, tilted surfaces and gratings in design files: the file is rejected. Parabolic mirrors and gratings can be added by hand.
- Polarization dependence of grating efficiency, and the glass thickness of a transmission grating.
- Glass of separate components must not overlap. For cemented lenses use "Achromat" or the "Multi-surface" shape.
- Absorption inside glass. White light is 7 wavelengths of equal power.

## Tests
Diffraction is compared with closed formulas (Airy pattern, 1, 2 and 5 slits, Fresnel zones, Poisson spot, focus of a lens, image of a slit, spatial filter, energy): `tests/test_diffraction.py`
Layout plan (hole numbers, outlines, grouping, the page in all 12 languages): `tests/test_plan.py`
Tolerances (mirror tilt, lens shift, statistics, contrast): `tests/test_tolerance.py`
Grating, parabolic mirror, camera and power meter (grating equation, Littrow, perfect focus, Gaussian power through a circle, knife edge): `tests/test_detect.py`
Interference and polarization are compared with closed formulas (Malus, Brewster, Fresnel rhomb, wave plates, fringe spacing, energy conservation, Gouy phase, coherence): `tests/test_waves.py`
Comparison with 24 systems from the literature: [literature/COMPARISON.md](literature/COMPARISON.md)

```bash
python3 -m unittest discover tests
```
```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tests/blender_test.py
```

## License
GPL-3.0-or-later, see [LICENSE](LICENSE). The bundled glass data is CC0 (refractiveindex.info). The add-on is not affiliated with Blender or with any component manufacturer.
