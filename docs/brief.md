# Project brief

What the project is for and the fixed inputs. Current state and decisions:
[status.md](status.md).

## Goal

Map how nitrogen varies across a late-season clover cover crop from Mavic 3M
flights, and turn it into a variable-rate N prescription for the next cash
crop. The signal is in the plants (biomass and tissue N), so the maps that
matter are red-edge indices, with canopy height as a possible second input.

The pipeline's job is the step before that: one co-registered RGB + MS stack
per flight, on a ground grid, stored where it can be used.

**In scope now:** camera geometry, surface model, band placement,
orthorectification, blending, and delivery of the maps.
**Parked:** radiometric calibration (user, 2026-12-21). Until it is done, the
MS maps hold raw DN and aren't reflectance.

## What accuracy is needed

- N zones are metres to tens of metres wide, so a few centimetres of band
  misregistration won't move a zone boundary.
- Bands should still line up within about one MS pixel (2.6 cm), so an index is
  computed from the same plant in every band.

## The camera rig

| | RGB | Multispectral (each of 4) |
|---|---|---|
| Bands | RGB, index 5 | Green 1, Red 2, RedEdge 3, NIR 4 |
| Size | 5280 × 3956 | 2592 × 1944 |
| Shutter | mechanical | electronic |
| GSD at 50 m | about 1.3 cm | about 2.6 cm |
| File | `_D.JPG` | `_MS_G`, `_MS_R`, `_MS_RE`, `_MS_NIR` `.TIF`, 16-bit |

The five files of one capture share a `CaptureUUID`. Positions are RTK-fixed,
with σ of about 1–2 cm in the metadata. More on how the bands sit relative to
each other: [band-geometry.md](pipeline/band-geometry.md).

## The test flight

Corteva field, 2026-09-09, 50 m above ground, about 4.4 m/s, 391 captures. The
working set is `subset_test`: 60 captures over a 90 × 90 m block, all RTK-fixed.

- **53 nadir captures** make the map.
- **7 oblique captures (0385–0391)**, gimbal at −45°, are only for the surface
  model.

It is one flat, low-texture field from one flight. Anything measured on it
needs a second site before it is treated as general.
