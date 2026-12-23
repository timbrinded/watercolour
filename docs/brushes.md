# Brushes

Choose a **head** for the outline, a **hair** for the load and release, and a **size** for the span you need. The [trial index](../.claude/skills/paint-watercolour/references/brush-marks.md) starts with the mark you want.

```json
{"action": "load", "brush": "filbert", "hair": "squirrel", "size": 10, "pigments": {"cobalt_blue": 0.6}, "water": 1.0}
```

`hair` may be left out, in which case the head is made of the hair usual for its shape. `size` is the radius in sheet pixels at full pressure and the usual 45° hold.

The shapes and hairs follow the watercolour ranges of [Rosemary & Co](https://www.rosemaryandco.com/watercolour-brushes), whose descriptions give the order of each property. The physical parameters are estimates. The widths and remaining loads below are measurements from the rig.

![Nineteen heads, each pressed, pulled, swelled, turned or stood upright, drawn dry and used on wet paper](../.claude/skills/paint-watercolour/references/figures/brush-shapes.png)

Read across a row to see which edges, gaps and tapers survive drying. The span beside each name measures the steady pull, including gaps. The last column repeats the curved swell on a film of clear water.

## Shapes

| Shape | Head | Usual hair | What it is for |
|---|---|---|---|
| `spotter` | round, short | red sable | Small precise touches; holds little, stays where it is put. |
| `round` | round, pointed | red sable | Most work. Swells from a point to its full width with pressure. |
| `designer` | round, long and slim | red sable | Drawing and long expressive lines; the widest range from point to belly. |
| `rigger` | round, very long and thin | red sable | Lines: rigging, branches, grasses. Holds a long line's worth of paint. |
| `extended_point` | round, a fine point on a large reservoir | red sable | Long fine lines without reloading. |
| `mop` | round, full and soft | squirrel | Large soft washes and wetting the paper. |
| `stippler` | round, short and stiff, hairs apart | badger | Broken texture: foliage, stone. |
| `flat` | flat, square end (a one-stroke) | red sable | Bands, planes and architectural strokes with square ends. |
| `bright` | flat, short | red sable | Short controlled planes; scrubs more, holds less. |
| `flat_wash` | flat, wide and soft | squirrel | Broad even washes. |
| `hake` | flat, wide, thin | goat | Background washes and wet-in-wet. |
| `comber` | flat, hairs of uneven length | red sable | Grasses, fur, feathers: several fine lines in one stroke. |
| `fan` | flat, thin, spread | red sable | Sparse streaks; softening. |
| `angular` | flat, end cut at an angle | red sable | Strokes that start and finish on a slant; tight corners. |
| `dagger` | flat, slanted, tapering | sable blend | From a fine line to a broad stroke by pressure. |
| `sword` | flat, long slanted point | Kolinsky sable | Lining with a continuous flow; the widest change of width. |
| `filbert` | flat, rounded end | red sable | Petal and leaf marks; edges that do not show a corner. |
| `cats_tongue` | flat, rounded end drawn to a point | red sable | As a filbert, with a point for detail. |
| `oval_wash` | flat, rounded, large and soft | squirrel | Washes with a soft rounded edge. |

## Hairs

Each row draws six 144 px strokes with one load of a size 4 round. Squirrel retained 36% of its capacity, red sable 25% and golden synthetic 20%. The percentage alone cannot tell you when to reload. Check the pull where the line breaks up.

![Six pulls of a round brush from one load of each hair](../.claude/skills/paint-watercolour/references/figures/brush-hairs.png)

| Hair | Holds | Point | Spring | Character |
|---|---|---|---|---|
| `kolinsky_sable` | most of the sables | finest | strong | The reference watercolour hair. |
| `red_sable` | standard | fine | good | The baseline every other hair is measured against here. |
| `sable_blend` | a little less | good | good | Sable with nylon or ox ear; firmer, parts sooner. |
| `squirrel` | more than twice a sable | fine when wet | almost none | Very soft; lays a great deal of water and leaves a soft edge. |
| `goat` | nearly twice a sable | none | almost none | Soft and absorbent, for washes; will not hold a point. |
| `badger` | little | none | moderate | Stiff; breaks a mark up and disturbs paint beneath it. |
| `golden_synthetic` | less than sable | good | strongest | Firm and springy, with a quick release. |
| `synthetic_sable` | slightly less than sable | fine | good | Made to behave as sable. |
| `synthetic_squirrel` | nearly twice a sable | fine when wet | little | Made to behave as squirrel. |

## Width, angle and timing

[Pressure and dry width](../.claude/skills/paint-watercolour/references/figures/brush-pressure.png) compares every head at four pressures. [Fine lines and separate hairs](../.claude/skills/paint-watercolour/references/figures/brush-detail.png) shows the effect of size, down to a radius of half a pixel. With a small blade turned edge-on, paint can be too faint to read even when the hairs touch the sheet.

![Dry width at different angles and twists, followed by timed strokes](../.claude/skills/paint-watercolour/references/figures/brush-controls.png)

- **Angle** runs from 0° upright through the usual 45° to 90° on the side. A size 12 rigger at pressure 0.9 dried 16, 23 and 45 pixels wide respectively. A flat kept its width and changed the depth of its contact.
- **Twist** rotates a blade relative to its travel. At 45° hold a straight flat dried 24 pixels across at twist 0° and 7 at 90°. The narrowest turns for the diagonal cuts were about 63° for `angular`, 59° for `dagger` and 51° for `sword`. Turning further opens them again.
- **Timing** uses `t` in seconds on every point. Repeat a position at a later time to pause. The brush keeps its heading and can still release paint. To flick, accelerate and lift together.

![One arc traced at a steady hold, lifting, turning and combining both](../.claude/skills/paint-watercolour/references/figures/brush-turns.png)

Compare the [groups of strokes](../.claude/skills/paint-watercolour/references/figures/brush-groups.png) when choosing a mark to repeat. Each pair of heads follows the same paths. Look at the gaps in the second column and the joins in the last two.

## Speed, water and paper

The [speed sheet](../.claude/skills/paint-watercolour/references/figures/brush-speed.png) compares all nineteen heads from 50 to 900 pixels per second. Speed alone does not determine whether a mark breaks. Compare a drier load, stronger paint or a lower hold on the same paper.

![Water, strength, paper grain and the effect of charging and lifting at different film depths](../.claude/skills/paint-watercolour/references/figures/brush-effects.png)

## Reproduce the trials

Run these from the repository. A single sheet can be named, for example `uv run python trials/brush_trials.py turns`.

```bash
uv run python trials/brush_trials.py
uv run python trials/brush_survey.py
uv run python trials/brush_survey.py --widths
```

The first command mounts unscaled crops of dry sheets under `trials/output/brushes/`. Each folder contains the JSON passes and `measurements.csv`. Each original PNG also carries its passes, sheet settings and brush definitions. The [skill index](../.claude/skills/paint-watercolour/references/brush-marks.md) shows how to extract one offline. Match the version, seed, size, support, palette and load order. CPU and CUDA results can differ slightly.

The planning scripts read head geometry and hair properties directly from the original head sheet. Keep the original PNG alongside the skill. The preview estimates the outline and allows for the outside gaps on a tufted head. Check individual tracks and spread on scrap.

The dry span counts from the first to the last cell with more than 0.02 cobalt blue, including gaps, then takes the median across the middle 44 columns of the stroke. The span is omitted for dabs, clear water, groups and the rows of six pulls. Water left is the fraction of the brush’s current capacity at lift.

The second command measures contact **before drying** in `contact.csv`. It crosses every head, hair and paper with three seeds, then checks six sizes at two pressures with the usual hair, including turned edges. In the central 50 columns of a 76 px pull between rows of cells, it counts columns with no cell above 0.02 blue and the mean number of separate tracks. The least total pigment in a column distinguishes a faint trace from a complete miss.

The third command measures dry width on cold press. In `widths.csv` each head makes four 100 px pulls with fresh loads of cobalt blue 2.2 at 165 px/s. The middle 34 columns give the span at each pressure. Sizes 6 and 24 bracket the size 12 pressure sheet. Seeds 6 and 27 are for calibration and seed 13 is for checking predictions.

The [trial archive](https://github.com/timbrinded/watercolour/releases/download/v0.17.0/brush-trials-0.17.0.zip) includes the same wet pulls run with 0.16.0. The first 1,539 rows cover every head, hair and support. All left pigment above the threshold in every sampled column in both versions. The remaining 1,224 vary size and turn.

| Check | 0.16.0 | 0.17.0 |
|---|---:|---:|
| Size and turn trials with at least one column below the visibility threshold | 356 | 22 |
| Of those, trials with at least one column entirely free of pigment | 341 | 0 |
| Mean absolute error of the planning script on the same 152 dry widths from seed 13 | 1.74 px | 0.82 px |

The width comparison uses marks painted by 0.17.0 for both predictions. The largest remaining error was 3.04 px. Compare the actual marks in the [printable reference](https://github.com/timbrinded/watercolour/releases/download/v0.17.0/brush-reference-0.17.0.pdf).

To refresh the published sheets, add `--update-reference` to the first command. This copies each finished image to the skill and updates the four older image paths in this manual. Inspect the marks and check the numerical examples before committing. Run `uv run pytest tests/test_brush_trials.py` to check the embedded passes against the trial definitions.

## How the maker's ranges map onto these

| Maker's range | Hair here |
|---|---|
| Pure Kolinsky Sable (Series 8, 11, 22, 33, 44, 52, 55, 56, 60, 66, 323, 331, 332, 363, 441, 731) | `kolinsky_sable` |
| Pure Red Sable and Pure Sable (Series 77, 78, 79, 81, 88, 90, 91, 92, 93, 95, 96, 99, 101, 7320, 7350) | `red_sable` |
| Red Sable Blend (Series 401, 402, 721, 767 to 772) | `sable_blend` |
| Pure Squirrel (Series 38 to 43, 48, and the squirrel mops) | `squirrel` |
| Goat Hair Hakes and Mops (Series 106 to 109, 788, 882, 888, Mundy Mops) | `goat` |
| Badger Hair (Series 27, 37, 1580, 1582) | `badger` |
| Golden Synthetic (Series 221 to 241, 301 to 318, 344, 2230 to 2250) | `golden_synthetic` |
| Red Dot Collection | `synthetic_sable` |
| Sienna, Candidus | `synthetic_squirrel` |
| Snowdrop | `synthetic_sable` (assumed; the page does not say which hair it imitates) |

| Maker's name for the head | Shape here |
|---|---|
| Pointed round, round | `round` |
| Designer | `designer` |
| Spotter, micro, miniature, stubby round | `spotter` |
| Rigger, half rigger, longer rigger, mini rigger | `rigger` |
| Extended point, needle point | `extended_point` |
| Mop | `mop` |
| Deerfoot stippler, flat stippler, foliage and tree brushes | `stippler` |
| One stroke, long flat, lettering | `flat` |
| Short flat, bright, beaver tail, stubby flat | `bright` |
| Flat wash, large background wash | `flat_wash` |
| Hake | `hake` |
| Comber, rake | `comber` |
| Fan, feathered fan | `fan` |
| Angular, side loader, angled hake | `angular` |
| Dagger | `dagger` |
| Swordliner, sword | `sword` |
| Filbert, domed filbert, almond filbert | `filbert` |
| Cat's tongue, long pointed filbert | `cats_tongue` |
| Oval wash, oval mop, pointed oval wash | `oval_wash` |

## Not modelled

- **Handles and packaging:** triangular handles, travel and pocket brushes, and sets use heads already listed.
- **Japanese and sumi brushes**, the rotary tree brush, the smooshing brush and the gilder's tip.
- **The eradicator**, a stiff brush for lifting dried paint. While a wash still has a thin film on it, a brush drained to 0.2 or less lifts paint from it (`{"action": "drain", "water": 0.2}`), and the stiffer the hair the more settled paint it loosens; `blot` takes up wet paint.
- **Softeners and blenders used dry** to feather wet paint. A clean damp brush run along an edge does that job here.
- **Which way the brush leans.** The angle of the brush is modelled, but not its direction: laid over, a brush always drags its side squarely across its travel.
