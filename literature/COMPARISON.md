# Comparison with the literature: 24 optical systems

Date: 23 December 2026 · Add-on 0.12.0 · Blender 5.3

Every system was built with the components of the add-on, the rays were traced, and the result was compared with a reference value. The limits of the first 42 comparisons were written down before the results were seen and have not been changed; the three "independent calculation" rows were added later to examine the values that differ.

**Result:** 42 of 45 comparisons are within their limits. In the other 3, an independent calculation with the same dimensions confirms the add-on; the difference lies in the reference value (see below).

Kind **P**: published number. **F**: textbook formula or independent calculation.

| # | System | Quantity | Add-on | Reference | Limit (±) | Kind | Basis | Result |
|--:|---|---|--:|--:|--:|:-:|---|---|
| 1 | Tilted glass plate | lateral shift | 3.34499 mm | 3.34499 mm | 0.0001 | F | Snell's law | agrees |
| 2 | Thorlabs LA1509 | effective focus (EFL) | 99.65131 mm | 100 mm | 0.5 | P | catalog | agrees |
| 2 | Thorlabs LA1509 | back focus (BFL) | 97.27815 mm | 97.3 mm | 0.05 | P | catalog | agrees |
| 3 | Thorlabs LB1676 | effective focus (EFL) | 99.66786 mm | 100 mm | 0.5 | P | catalog | agrees |
| 3 | Thorlabs LB1676 | back focus (BFL) | 98.47394 mm | 98.8 mm | 0.05 | P | catalog | **differs** |
| 3 | Thorlabs LB1676 | BFL, independent calculation | 98.47394 mm | 98.47458 mm | 0.002 | F | y-nu trace | agrees |
| 4 | Color error of a single lens | Δf(C-F)/f | 0.0155 | 0.01558 | 0.0002 | F | 1/V, N-BK7 V=64.17 | agrees |
| 5 | Plano-convex lens | spherical aberration, curved side first | 1.16313 y²/f | 1.16667 y²/f | 0.035 | F | 3rd order, n=1.5 | agrees |
| 5 | Plano-convex lens | spherical aberration, flat side first | 4.49191 y²/f | 4.5 y²/f | 0.135 | F | 3rd order, n=1.5 | agrees |
| 6 | Ball lens 10 mm | back focus (BFL) | 2.33744 mm | 2.33748 mm | 0.001 | F | nD/4(n-1) - D/2 | agrees |
| 7 | Concave mirror R=200 | focus near the axis | 99.99995 mm | 100 mm | 0.001 | F | f = R/2 | agrees |
| 7 | Concave mirror R=200 | focus at 40 mm height | 97.93793 mm | 97.93793 mm | 0.001 | F | R - R/(2cosθ) | agrees |
| 8 | Tilted concave mirror (20°) | tangential focus | 187.91122 mm | 187.93852 mm | 0.2 | F | Coddington equations | agrees |
| 8 | Tilted concave mirror (20°) | sagittal focus | 212.83554 mm | 212.83555 mm | 0.2 | F | Coddington equations | agrees |
| 9 | Pair of mirrors at 45° | deviation, input 0° | 90 ° | 90 ° | 0.001 | F | 2 × 45°, independent of the input | agrees |
| 9 | Pair of mirrors at 45° | deviation, input 3° | 90 ° | 90 ° | 0.001 | F | 2 × 45°, independent of the input | agrees |
| 10 | Corner cube (3 mirrors) | return, worst of 3 directions | 180 ° | 180 ° | 0.001 | F | retroreflection | agrees |
| 11 | Prism spectrometer | N-BK7 index, 587.6 nm | 1.5168 | 1.5168 | 0.00002 | P | SCHOTT catalog index | agrees |
| 11 | Prism spectrometer | N-BK7 index, 486.1 nm | 1.52238 | 1.52238 | 0.00002 | P | SCHOTT catalog index | agrees |
| 11 | Prism spectrometer | N-BK7 index, 656.3 nm | 1.51432 | 1.51432 | 0.00002 | P | SCHOTT catalog index | agrees |
| 12 | Total reflection in a right prism | critical angle | 41.24524 ° | 41.24524 ° | 0.001 | F | asin(1/n) | agrees |
| 13 | Porro prism (tilted 4°) | return angle | 180 ° | 180 ° | 0.001 | F | two total reflections | agrees |
| 14 | Rainbow (water, n=4/3) | primary bow, observation | 42.02966 ° | 42 ° | 0.5 | P | observed radius | agrees |
| 14 | Rainbow (water, n=4/3) | primary bow, theory | 42.02966 ° | 42.02966 ° | 0.005 | F | Descartes, minimum deviation | agrees |
| 14 | Rainbow (water, n=4/3) | secondary bow, observation | 50.97809 ° | 51 ° | 0.5 | P | observed radius | agrees |
| 14 | Rainbow (water, n=4/3) | secondary bow, theory | 50.97809 ° | 50.97809 ° | 0.005 | F | Descartes, minimum deviation | agrees |
| 15 | Galilean beam expander | beam magnification | 3 × | 3 × | 0.003 | F | -f2/f1 | agrees |
| 16 | Keplerian telescope | beam magnification | −3 × | −3 × | 0.003 | F | -f2/f1 | agrees |
| 17 | 2f-2f imaging | image distance / f | 1.99834 | 2 | 0.002 | F | 1/s + 1/s' = 1/f | agrees |
| 17 | 2f-2f imaging | magnification | −0.99895 × | −1 × | 0.002 | F | -s'/s | agrees |
| 18 | Huygens eyepiece | effective focus | 39.99959 mm | 40 mm | 0.02 | F | 2f1f2/(f1+f2) | agrees |
| 18 | Huygens eyepiece | Δf(C-F)/f (single lens: 0.0156) | 0.00014 | 0 | 0.001 | F | condition d=(f1+f2)/2 | agrees |
| 19 | Cooke triplet (Geiser) | effective focus | 50.00039 mm | 50 mm | 0.5 | P | Sasian OPTI 517, p. 7 | agrees |
| 19 | Cooke triplet (Geiser) | back focus (BFL) | 41.23714 mm | 41.10346 mm | 0.4 | P | Sasian OPTI 517, p. 7 | agrees |
| 20 | Stock lens triplet f/9 | effective focus | 97.77578 mm | 96 mm | 1 | P | Sasian OPTI 517, p. 12 | **differs** |
| 20 | Stock lens triplet f/9 | image distance | 81.50221 mm | 80.07258 mm | 0.8 | P | Sasian OPTI 517, p. 12 | **differs** |
| 20 | Stock lens triplet f/9 | effective focus, independent calculation | 97.77578 mm | 97.77587 mm | 0.002 | F | y-nu trace | agrees |
| 20 | Stock lens triplet f/9 | image, independent calculation | 81.50221 mm | 81.50226 mm | 0.002 | F | y-nu trace | agrees |
| 21 | Herriott cell | number of passes | 10 | 10 | 0 | F | d = 2f(1-cosθ), θ=2π/N | agrees |
| 21 | Herriott cell | largest error of the spot positions | 0.00379 mm | 0 mm | 0.02 | F | x = A·cos(iθ) | agrees |
| 21 | Herriott cell | exit position (entrance hole) | 10 mm | 10 mm | 0.02 | F | re-entrance condition | agrees |
| 22 | Michelson | path difference (mirror 0.1 mm) | 0.19997 mm | 0.2 mm | 0.0001 | F | 2Δd | agrees |
| 23 | Mach-Zehnder | path difference with equal arms | 0 mm | 0 mm | 0.0001 | F | symmetry | agrees |
| 23 | Mach-Zehnder | with 5 mm of silica added | 2.28509 mm | 2.2851 mm | 0.0001 | P | (n-1)t, Malitson n(632.8)=1.45702 | agrees |
| 24 | Uncoated glass plate | transmitted power ratio | 0.91908 | 0.91908 | 0.0001 | F | 2n/(n²+1) | agrees |

## The three values that differ

- **LB1676 back focus (98.47 / 98.8 mm):** with the given R = 102.4 mm and a thickness of 3.6 mm, the thick lens formula gives 98.47 mm, too. The 98.8 mm of the catalog appears when the nominal focal length of 100 mm is put into the formula; the catalog was probably calculated this way.
- **Stock lens triplet (97.78 / 96 mm and 81.50 / 80.07 mm):** the independent calculation gives 97.78 and 81.50 mm as well. The lecture note does not state the wavelength; the visible wavelengths we tried do not close the gap. The cause is unknown.

## Pictures

Rainbow: one internal reflection in a water drop; the rays bunch up near 42°.
![Rainbow](rainbow.png)

Cooke triplet (Geiser prescription):
![Cooke triplet](cooke-triplet.png)

Herriott cell, 10 passes (5 lines are visible because the ray returns along the same path):
![Herriott cell](herriott-cell.png)

## What these results do not show

- Only ray optics is tested here; for Michelson and Mach-Zehnder only the path difference is compared. Interference, polarization and diffraction are compared with closed formulas in `tests/test_waves.py` and `tests/test_diffraction.py`.
- Rows of kind F show that the add-on follows the formula; they are not measurements in a real laboratory.
- In the prism rows, the reference index and the glass data of the add-on come from the same manufacturer (SCHOTT). What is tested is recovering the index from the path of the ray.
- Systems 5, 14 and 19 use media that are not in the panel (n = 1.5, water, LAK9, SF5). They are defined only in the test.

## Sources

- [Thorlabs LA1509, 3DOptix catalog](https://www.3doptix.com/catalog/optics/lens/thorlabs/LA1509) and [LB1676](https://www.3doptix.com/catalog/optics/lens/thorlabs/LB1676)
- [J. Sasian, OPTI 517, lecture note on the Cooke triplet](https://wp.optics.arizona.edu/jsasian/wp-content/uploads/sites/33/2016/03/L20_OPTI517_Cooke_triplet.pdf), p. 7 (Geiser) and p. 12
- [Atmospheric Optics, secondary rainbow](https://atoptics.co.uk/rainbows/ord2form.htm): 42° and 51°
- [US7307716, relations of the Herriott cell](https://patents.google.com/patent/US7307716); original work: Herriott, Kogelnik, Kompfner, Appl. Opt. 3, 523 (1964), whose text was not accessed
- The other F rows are standard formulas of geometrical optics. The SCHOTT indices at the F and C lines and Malitson's index of silica were not checked separately against an online source.

## Run it again

```bash
/Applications/Blender.app/Contents/MacOS/Blender --background --factory-startup --python tests/literature_test.py
```
