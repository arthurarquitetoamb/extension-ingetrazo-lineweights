<img width="862" height="450" alt="lineweights" src="https://github.com/user-attachments/assets/c4999559-a4e2-42bf-81b3-9df4e00d062a" />

# Layer Lineweights for IngeTrazo

Preview and export the lineweights, colours and linetypes assigned
to your IngeTrazo layers. Loose lines and face contour edges are
rendered in the viewport and in the sheet composer with the width,
colour and linetype of their layer, so a drawing reads with its
intended hierarchy before it leaves the program.

Tested on IngeTrazo 0.6.5.1.

## Installation

Copy `layer_lineweights.py` into the IngeTrazo plugins folder and
restart IngeTrazo. The Layer Lineweights panel is pinned in the
plugins window from startup.

## The panel

- **Render Layer Lineweights (Viewport & Sheets)** turns the
  preview on and off.
- **Refresh** rereads the layer list after layers are created,
  renamed or deleted.
- **Use Layer Colors** draws each line in its layer colour. Turn it
  off to preview widths in a single dark tone.
- **Scale (px/mm)** is the general preview scale: a 0.50 mm line
  at scale 2.00 is drawn 1 px wide on screen. Raise it to inspect
  thin weights, lower it for a calmer view. It affects only the
  screen preview, never the exported weights.

## The layer table

One row per layer:

- **Render hide** removes the hidden lines of that layer from the
  preview, like a hidden-line removal. It starts marked for every
  layer. Unmark it and the hidden lines of that layer appear dashed
  in the layer colour instead of disappearing, which is useful for
  checking what sits behind a volume.
- **Layer** is the layer name.
- **Color** opens a colour picker for the layer. The chosen colour
  is written to the layer itself.
- **Lineweight (mm)** sets the layer lineweight. A preset list of
  standard weights can be applied with the preset control and Set.

Selected edges are highlighted while selected. Hidden edges and
the borders of textured image faces are never redrawn, so inserted
images stay clean.

## Sections

Section plane and section box are respected: lines beyond the cut
disappear, and an edge crossed by the cut keeps its remaining part
instead of being removed whole.

The **Cross-section** controls style the cut contour itself:

- **Cross-section inherits layer** (marked by default) draws the
  cut contour with the colour and lineweight of the layer of the
  cut object.
- Unmark it to use your own **Section color** and section width
  for every cut contour, for example a heavy red cut line over a
  light model.

## Sheet composer

Open the sheet composer and the frame lines are drawn with layer
colour, linetype and lineweight over the sheet. Only the lines are
affected; the frame style and the rest of the sheet are untouched.

## Exporting to CAD

**Export CAD (.DXF) with Layer Lineweights...** writes the current
view as a DXF file:

- Lines are projected from the current viewport, so orbit to the
  view you want before exporting.
- Each layer keeps its colour, linetype and lineweight in the DXF
  layer table and on every entity.
- Hidden lines shown dashed in the preview are exported dashed,
  even when their layer linetype is continuous.
- The cross-section contour is exported too: with inheritance it
  carries the cut object's layer, colour and weight; with your own
  section style it goes to a dedicated Cross-section layer with
  the chosen colour and width.
- Section plane and section box clipping applies to the export,
  exactly as in the preview.

## Tips for better use

- Assign lineweights by role, not by object: heavy for cut and
  silhouette layers, medium for visible contours, light for
  detail and annotation layers. The preview then reads like the
  final drawing at any zoom.
- Keep Render hide marked for presentation views; unmark it per
  layer only when you need to see or export what is behind.
- Use a strong section colour with inheritance off when checking
  a cut, then switch inheritance back on for documentation.
- If a new layer does not appear in the table, press Refresh.
- If lines look too thin or too heavy on screen, adjust Scale
  (px/mm) instead of changing the real layer weights.

## License

GPL-3.0-or-later.

