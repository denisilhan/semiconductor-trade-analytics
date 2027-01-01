# Chipmaking Equipment Trade (3D page)

Where chip-making machines go, 2018–2025.

Double-click `index.html`. No server is needed. The font comes from Google Fonts; offline, the page uses a system font.

| File | Job |
|---|---|
| `build_data.py` | Reads the newest suitable batch and `data/reference/export_controls.csv`, writes `assets/trade.js`. Stops if partner countries do not add up to the World row. |
| `countries.csv` | Country code, name and map position. A new country needs a row here. |
| `data.js` | Every calculation and number format. The other scripts ask it for values. |
| `globe.js` | Draws the globe, lines, labels and camera. Knows nothing about trade. |
| `scene.js` | Turns a selection of data into lines, dots and labels for the globe. |
| `story.js` | Ties the globe to the scroll position, fills numbers in the text, draws small bars, opens the country card. Left and right arrows jump between parts. |
| `explore.js` | The interactive panel. |
| `figures.js` | The four drawings of chip making. |
| `charts.js` | Yearly chart, table and export rules. |
| `assets/land.js` | Country shapes for the globe. |

Colours: blue sells, red buys, grey is there for comparison. Lines run from blue to red. A country that does both gets the colour of its larger side when nothing is chosen.

Refresh the data from the project root: `python web/build_data.py`. Numbers in the text update by themselves, sentences do not. If a rise becomes a fall, edit the sentence in `index.html`.

One number is not in the batch: China's own sales in 2025 (`CHINA_SOLD_2025` in `story.js`), read by hand from UN Comtrade on 2026-12-31. The $1.4bn in the closing notes is typed in too.

Exports and China's imports are separate lists and are never added. China records imports by country of origin, so they are not evidence of rerouting.

Sources: UN Comtrade; Natural Earth through world-atlas 2.0.2; three.js 0.170.0 (MIT).
