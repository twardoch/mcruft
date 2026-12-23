---
this_file: src_docs/md/research/products/batch-2.md
---

# Batch-2 products

What the adapters rely on, observed by running the CLIs on 2026-12-23 (macOS arm64) with generated
samples. Versions: WordCraft 0.21.0, GridCraft 0.20.0, FigCraft 0.21.0, CADCraft 0.22.1, LightCraft
0.23.0, FilmCraft 0.21.1, EffectCraft 0.26.0, SoundCraft 0.21.0.

## Silent traps

- **WordCraft:** `file.printPdf` with `pages` sorts the selection and removes duplicates.
- **GridCraft:** `convert` writes only the active sheet; `file.exportPdf` with `"sheets":"all"` prints all.
- **FigCraft:** `convert` to pdf, png or svg draws only the current canvas page. `export --page` takes a
  name, and names may repeat, so the adapter exports each frame with `--node ID`.
- **CADCraft:** `convert` draws only the model space. `publish` writes one PDF per sheet. The default
  stroke font yields lines, not text.
- **LightCraft:** `print.exportPdf` puts photos on Letter paper; `render` applies EXIF orientation.
- **FilmCraft:** `file.exportFrame` takes `time` in ticks (254016000000 per second) and ignores
  `seconds`. Times past the end give black frames. Probing an unreadable file exits with 0. Placed images
  are not scaled to the sequence.
- **SoundCraft:** `convert` writes 24-bit audio by default.
- **DeckCraft:** `text.set` on a picture in a pptx succeeds without any effect. Boxes of group children
  are in the group's own coordinates.
- **DesignCraft:** item bounds are in spread coordinates; positive angles turn counter-clockwise.

## Not verified

Files written by Figma, AutoCAD, After Effects or cameras; third-party IDML; FigCraft `jam` boards; text
threaded through several DesignCraft frames (only the command sequence is tested).
