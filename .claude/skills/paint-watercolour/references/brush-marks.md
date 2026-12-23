# Brush marks on 0.17.0

Start with the [head sheet](figures/brush-shapes.png). Read along one row for the ends, the body and the gaps. Read down one column to compare heads doing the same thing. Every mark has dried. *Wet paper* means the brush went into a film of water before the sheet dried.

| When choosing a mark | Open | What to compare |
|---|---|---|
| How wide will a band be? | [Pressure](figures/brush-pressure.png) | At size 12 and pressure 0.1 the designer dried 5 px wide, the round 7, the mop 18 and the flat 22. |
| How do I keep an edge thin? | [Angle, twist and timing](figures/brush-controls.png) | Stand a point up. Turn a blade. A straight flat narrows most near 90°. The slanted cuts narrow earlier and widen again. |
| Can one stroke make that silhouette? | [Turning and lifting](figures/brush-turns.png) | Compare the ends of the same arc made by lifting, turning or doing both. Look at the negative space below it. |
| Why does a patch look like a pattern? | [Groups of strokes](figures/brush-groups.png) | Compare the same mark alone, repeated at even intervals and grouped. The final column dries the sheet after each stroke. Look at the joins. |
| Will a line survive at this scale? | [Fine lines and tufts](figures/brush-detail.png) | The size 0.5 spotter ran short in this trial. The rigger and extended point carry further. Compare the fan and comber over bare paper and a dried wash. |
| Will I reach the end with this load? | [Hair and reach](figures/brush-hairs.png) | Follow a row of six pulls without reloading. The percentage is the fraction of brush capacity left after the last pull. |
| Why did a fast mark break up? | [Speed](figures/brush-speed.png) | Compare speeds on the same head at water 0.75. Repeat at your actual load if the stroke must stay continuous. |
| Will the texture or edge survive? | [Paint, water and paper](figures/brush-effects.png) | Isolate water and strength. Then compare three papers and the same touch at four stages of a sienna wash. |

[Print all nine sheets](https://github.com/timbrinded/watercolour/releases/download/v0.17.0/brush-reference-0.17.0.pdf) or use the linked PNGs to extract passes.

## Reading the head sheet

`size` is the full-pressure radius in sheet pixels at 45°. *Span* is the median dry width across the central third of the pull, gaps included. Compare with the 100 px scale when the image is shown smaller than the sheet.

- **Press** is one point at pressure 1 for 0.3 s. **Pull** goes 132 px at pressure 0.9.
- **Swell** follows `[[30,71,0.08],[96,56,1],[162,71,0.08]]`. **Wet paper** repeats it on a clear mop wash at film 0.45. Both use the second load so the pigment variation and hairs match.
- **Point or edge** uses angle 0° and pressure 0.4. Twist is 90° for straight and rounded blades, 63° for `angular`, 59° for `dagger` and 51° for `sword`. Round heads ignore twist.
- **Broken stroke** combines angle 65°, water 0.55, cobalt blue 4 and speed 240 px/s. For a single change, use the separate sheets.

For a fine continuous line, check the full length at the intended size. At size 0.5 a fan turned to 90° left a trace too faint to rely on. A small stippler can skip whole patches. For a band with gaps, measure between the outside tracks and then check how much white paper remains between them.

The film rows in *Paint, water and paper* start with one horizontal pull of a size 32 mop carrying burnt sienna 0.8. The round adds a blue swell, the comber a straight pull, the clear dab adds water and the damp pull tries to lift. Each number is the film threshold at the centre before the next load. `dry` waits for the sheet to dry through.

On this wash the comber spread to 43 px at film 0.7. Its tracks stayed distinct on the dry wash at 22 px. The clear dab left a ring at 0.12 and almost none at 0.7. A damp pull made only a faint change, so try the lift on scrap before counting on a white highlight.

## Try one mark

[This pass](brush-turn.json) turns a sword from its edge to its face and back. From the skill directory, use a fresh name for the sheet.

```bash
watercolor new sword-study --size 192 --height 128 --seed 0 --no-scrap \
  --palette cobalt_blue,burnt_sienna --prompt "Turn a sword through a curve"
watercolor paint sword-study references/brush-turn.json
```

The PNGs also contain the exact passes. With Pillow installed, give `brush_pass.py` the original file, the row number beside the brush and a column counting from 1. This extracts the same sword turn. For the hair sheet use column 1 to get all six pulls.

```bash
python scripts/brush_pass.py references/figures/brush-turns.png 6 3 > turn.json
```

Use a fresh sheet with the settings above. On the effects sheet use `--support hot_press` for row 6 and `--support rough` for row 8. Other rows use cold press. A screenshot or recompressed copy may lose the embedded data.

The [trial archive](https://github.com/timbrinded/watercolour/releases/download/v0.17.0/brush-trials-0.17.0.zip) has the other passes. The folder names match the sheets. File numbers give the row and column, starting at 1. Each hair row is one pass. Use the support from `measurements.csv` for the paper trials.

When adapting a mark, keep the head, load and paper fixed while changing one control. Look at the result alone, then dry it before judging the edge. A repeat on another sheet or at another load number will vary. See [shapes and fills](shapes-and-fills.md) for using marks together.
