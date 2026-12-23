# 10-minute trial

Thank you for trying the add-on. Any computer and Blender 4.2 or newer will do. Install it as described in the [README](../README.md#install), then go through the table.

| # | Do this | Expected |
|---|---|---|
| 1 | Edit > Preferences > Get Extensions > arrow > Install from Disk, choose the zip | No error; **Optics** tab appears after pressing N |
| 2 | New optical table > Mirror + lens | Red beam turns at the mirror and focuses on the screen |
| 3 | Move the lens with G | Beam follows without a noticeable delay |
| 4 | New optical table > Mach-Zehnder interferometer | Vertical fringes, contrast 100% on both screens |
| 5 | New optical table > Double slit + pinhole | Fringes on Screen 1, rings on Screen 2 |
| 6 | Screen 2, width at half height | 2.616 × 2.616 mm |
| 7 | Results > Save layout plan, open the file | One page with drawing and tables |
| 8 | Results > CSV, open it | Numbers in columns, no broken letters |
| 9 | Import a .zmx lens file, also from a folder with ü or ç in its name | Lens appears with its name |
| 10 | Change the language to Deutsch, restart Blender | Language is remembered, umlauts are correct |
| 11 | Save the .blend, close, open again | Setup and beams come back |
| 12 | Render an image (F12) | Beams are visible |

## If you have a real setup
Build it in the add-on with the values from the datasheets and compare one measured number: a focal distance, a spot size, a fringe spacing or a deflection angle. Send us the measured value, the calculated value and the components.

## Send the result
Use the [trial report](https://github.com/n2elixai/optical-table/issues/new/choose), also when everything worked. You can write in English or Turkish.
