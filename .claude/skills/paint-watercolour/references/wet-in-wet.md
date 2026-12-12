# Wet in wet

For a soft transition, let the colours touch. For a streak that turns, carry the first colour across the second. For an accent that stays close to its mark, wait for the pool to thin. The travel measurements below use the brush-driven currents introduced in 0.15.0 on cold press. Use them as starting points on scrap.

[Travel after lift](#how-far-will-a-stroke-travel) · [Brush load](#brush-fullness-and-timing) · [Two colours](#joining-two-colours) · [Tilt](#steer-the-pool) · [Charging](#charging-a-colour-into-a-wet-wash) · [Variegated wash](#a-variegated-wash-inside-a-crisp-shape) · [Soft edges](#softening-one-edge) · [Lifting](#lifting-and-rewetting) · [Blooms](#blooms)

## Reading the water

Read two numbers at the next mark.

- **`film`** is the depth of water standing on the surface. Rows of a full round leave about 0.5, rows of a mop or wash brush about 0.8. A second pass over the same rows makes it 0.6 (a small round) to 1.2 (a mop). It thins as the paper drinks it and the air takes it.
- **`paper`** is how full the sheet itself is, from 0 (dry) to 1 (it can take up no more).

For a join running down the sheet, take a reading on the join and one brush radius to either side. Each `--at` averages a 5 × 5 patch, clipped at the sheet edge. Look at the map too. A narrow break in the film can hide inside the average.

```bash
watercolor look paintings/<name> --view wetness --at 228,180 --at 240,180 --at 252,180
```

The wetness view includes a scale. Pale blue means a trace of film, deep blue about 0.8 and violet 1.5. Bare damp paper turns from grey to green as it fills. `status` gives the film at its deepest and at its usual depth.

**Check the path between the colours.** In [experiments with watercolour drops on paper](https://arxiv.org/abs/1909.09098), González-Gutiérrez and colleagues distinguished puddles, water in surface hollows and water held inside the paper. A high `paper` reading alone cannot tell you whether colour can flow across the join. Look for an unbroken film.

**Watch the pigment after lifting.** End the pass. Pick a coloured tip or notch, then send `[{"action": "wait", "seconds": 1}]` and compare its position. A glint can move without the colour moving with it. A second `look` alone advances nothing. If the colour is already turning into the right place, let it run. A `dwell` keeps the brush in contact and changes the pool.

**Wait for a drying wash by depth.** In the rose and blue study below, the film at the centre rose from 0.57 just after the turn to 0.71 one second later as water flowed back. Once the wash is settling, use a threshold to catch the moment for an accent or a lift.

```json
{"action": "wait", "seconds": 300, "at": [240, 180], "film": 0.12}
```

This action checks immediately, then once per simulated second. It stops on the first reading at or below 0.12, or after 300 seconds. Check the full length of a proposed highlight before lifting it. A neighbouring pool can still fill the line.

**Separate a soft wash from a sharp detail.** Work elsewhere on the sheet while the wash settles. Before a pupil, a scale or a fine white line, check both readings again. In one study the film over the eye had gone but `paper` still read 0.63. The paint can still mix there. For a crisp layer wait for zero film and `paper` at or below 0.6, or use `dry` when the whole sheet can settle. See [body colour](body-colour.md) for highlights.

### How far will a stroke travel?

These are measurements in sheet pixels. On a 160 px sheet, two full mop strokes laid a pale yellow bed. A size 9 round carrying quinacridone rose at strength 2.2 and water 0.74 travelled 72 px at speed 120, pressure 0.9. The table follows the centre of the rose **from the moment the brush lifted**, across seeds 6, 13 and 27.

| Film at the centre before the stroke | After 1 s | After 3 s | Use |
|---|---:|---:|---|
| 1.03–1.06 | 6.6–6.9 px | 8.4–8.8 px | A trailing colour or a curl. End the stroke short of a reserved light. |
| 0.49–0.50 | 1.1–1.4 px | 1.1–1.3 px | A soft join with little drift. Bring the colours into contact. |
| About 0.24 | 0.3–0.5 px | Under 0.4 px | A local accent. Reduce the load to avoid pushing out a rim. |

A stationary dab held for the same 0.6 seconds in the deep wash moved less than a pixel sideways in three seconds while still spreading outwards. Use a touch for a local flush of colour and a sweep for travel.

**Adjust speed before adding water.** On that deep bed, the same path at speed 60 carried the rose about 4 px after lift in three seconds. At speed 240 it carried about 12 px. A faster brush also left a little less pigment. Rehearse at the intended size and speed. Judge the width of the softened edge separately from how far its centre moved.

## Brush fullness and timing

`drain` touches the brush to a cloth. It keeps the colour and strength of the mix.

```json
[
  {"action": "load", "brush": "round", "size": 9, "pigments": {"cerulean_blue": 4.0, "cobalt_blue": 2.5}, "water": 1.0},
  {"action": "drain", "water": 0.6}
]
```

For an immediate second colour use `"water": 0.6` on a fresh `load`. Loading takes no time, with slight variation in what the brush picks up. A `drain` caps the existing load and advances the whole painting by a second. It cannot refill a drier brush. In a deep wash the centre of a size 10 rose stroke moved 7.1–7.3 px while the blue brush drained. Aim at where the colour will be when you touch it.

| Fullness | What the brush does to wet paint |
|---|---|
| **1.0, full** | Lays a wash, feeds a pool or pushes a bloom into drying paint. |
| **about 0.6, damp** | Gives its colour to a wet wash. A clean brush at this setting carries paint across a join and takes some up. |
| **about 0.45** | Pulls paint out of the edge of a wet stroke into a fade. |
| **0.2 and less, thirsty** | Draws up loose paint. For a pale line, wait until the film has thinned enough for the gap to stay open. |

For a quiet blend, [match the moisture of the two washes](https://www.dylanpierce.com/post/match-the-wetness-with-watercolor). Judge [how much water the brush will release](https://www.handprint.com/HP/WCL/tech23.html). A large mop can deliver much more than a small round at the same fullness. `film` and `water` use different scales.

**For a dark accent with a soft edge**, try a small round at 0.45–0.60 while the film is still near 0.24. Increase the pigment strength if it dries too pale. Filling the brush with more of the same mix adds water too. By film 0.08 even the 0.45 load left a rim on part of the mark. For a smooth passage, stop and glaze once dry.

![Dry rose strokes over a pale yellow wash. Increasing brush fullness widens the stroke. The lower row, painted later, has a hard rim.](figures/wet-accents.png)

## Joining two colours

**A quiet gradient.** Follow [Louise De Masi’s wet-on-wet exercise](https://www.louisedemasi.com/tips/2023/9/11/how-to-blend-watercolour-paint). Wet the entire transition, bring one colour in from each side until their edges touch, and take the brush away. Leave a patch of pure colour at either end. A band of clear water between them can dry as a pale stripe even on a very wet sheet.

**A tongue of colour.** Start *inside* the colour you want to carry. Cross the join once with a clean damp round, then lift inside the other colour. Reverse the stroke to reverse the tongue. For a curl, bend back through the join in one continuous stroke. Wait one second, look at the tip, then give it two more seconds if it is still turning. Water flowing back can close part of the pale track.

![Rose and blue on a clear wet bed, three seconds later and dry. A gap stays pale. Three lengthwise passes lift the join. A single crossing pulls colour in the direction of travel.](figures/wet-joins.png)

**When to stop.** In the rose and blue study on cold press, one straight stroke from rose to blue picked up 8–9% of the pigment on the sheet. Three strokes along the join with a fresh clean brush each time picked up 21–23%. After drying, the central strip (9 × 29 px) held about half as much pigment as in the untouched join. Use that motion for a pale seam. For an even transition, leave a good join alone. The white glint in the wet row is reflected light.

### Paint the curve

Use the [five-stroke pass](wet-join.json) on a fresh 160 × 160 sheet. The commands below run from the repository root. With the installed skill, use `watercolor` directly and point `paint` at `references/wet-join.json` in the skill directory.

```bash
uv run watercolor new paintings/wet-join --prompt "Turn rose through blue" \
  --size 160 --seed 6 --palette quinacridone_rose,phthalo_blue,hansa_yellow
uv run watercolor paint paintings/wet-join .claude/skills/paint-watercolour/references/wet-join.json
uv run watercolor look paintings/wet-join --view wetness --at 68,80 --at 80,80 --at 92,80
uv run watercolor finish paintings/wet-join
```

The pass lays two clear mop strokes, then rose and blue with size 14 rounds, then one turn with a clean size 9 round at 0.6. To see the current in stages, split off the last two waits as separate passes and look after each. To compare with the untouched join, omit the last `load` and `stroke` on a second sheet and keep both waits. Always compare the dry sheets too.

**Make the turn once.** Across both pairs of paints, three papers and three seeds, one curve left more overlap between the two pigments than tracing the curve three times. One curve left 75–77% of the original pigment on the sheet. Three left 60–62%. For a stronger turn, start farther inside the colour you want to carry.

**Choose the surface for the finish.** Here the same turn dries smoothly on hot press. On rough paper the grain breaks up the colour. In the lower row burnt sienna and French ultramarine follow the same bend, with blue collecting in the hollows. Leave the flecks if you want that texture.

![The same curved stroke on hot press, cold press and rough paper. The first row uses quinacridone rose and phthalo blue, the second burnt sienna and French ultramarine.](figures/wet-papers.png)

### Steer the pool

Use [gravity to move a wet bead](https://danielsmith.com/tutorials/extra-fine-watercolors/four-basic-watercolor-washes) when the whole passage should drift. To bend one edge while a neighbouring wash stays still, use the brush instead. A tilt acts on every wet area of that sheet.

```json
[
  {"action": "tilt", "x": 0, "y": 0.08},
  {"action": "wait", "seconds": 6},
  {"action": "tilt", "x": 0, "y": 0}
]
```

Compared with a level sheet, this moved the centre of a rose stroke on a deep yellow wash about 2 px down. Holding for 15 seconds moved it about 5 px. Negative `y` took it up. Use the harness scale of −0.3 to 0.3. Level the sheet before drying and check the edge again as the water settles.

## Charging a colour into a wet wash

[Charging](https://leemuirhaman.com/2019/06/04/charge-ahead-and-mingle-blending-color-on-watercolor-paper) means adding a second colour directly to the wash. Let the first colour show through around the stronger one. A single touch can give a petal a blush. For a shadow that wraps around it, sweep in the direction of the turn.

1. **Lay a continuous wash.** Overlap rows of a mop, oval wash or flat wash. For a moving charge, aim for film 0.8 to 1.2. If the first pass is deep enough, stop. For a quiet transition, let it settle towards 0.5.
2. **Load a smaller round.** Try strength 3 to 6 against a wash of 0.3 to 0.6, with `water` near 0.6. A granulating paint such as cerulean blue can leave fine specks in the hollows. Try quinacridone rose for a smoother charge.
3. **Place the colour and lift.** For a broad charge, lay two or three touching strokes, reloading each time. For a narrow streak, use one. A second load in the same spot deepens it and brings a fresh push of water.
4. **Watch where it runs.** If it stops short of the next patch, bring that patch to meet it. If the two colours have met, give them time. Use `dry` only when you have finished working wet across the whole painting.

For the travelling charge in the [stroke study](#how-far-will-a-stroke-travel), use this complete pass on the same size of sheet as the rose and blue exercise. For the flush, change only the last stroke to `{"action": "stroke", "path": [[80, 80, 0.9]], "dwell": 0.6}`.

```json
[
  {"action": "load", "brush": "mop", "size": 31, "pigments": {"hansa_yellow": 0.13}, "water": 1.0},
  {"action": "stroke", "path": [[35, 58, 0.94], [125, 58, 0.94]], "speed": 150, "smooth": false},
  {"action": "load", "brush": "mop", "size": 31, "pigments": {"hansa_yellow": 0.13}, "water": 1.0},
  {"action": "stroke", "path": [[35, 99, 0.94], [125, 99, 0.94]], "speed": 150, "smooth": false},
  {"action": "wait", "seconds": 6},
  {"action": "load", "brush": "round", "size": 9, "pigments": {"quinacridone_rose": 2.2}, "water": 0.74},
  {"action": "stroke", "path": [[44, 80, 0.9], [116, 80, 0.9]], "speed": 120, "smooth": false}
]
```

## A variegated wash inside a crisp shape

The picture to aim for: a leaf, petal or fruit whose outline is hard against dry paper while its colours change softly inside it, with no line between one colour and the next.

1. **Lay the whole shape in a pale wash, deep.** Draw its edge first with the point of a small round (size 3 to 4, lighter pressure at each tip so points stay sharp), then fill the middle with rows of a larger round, twice. Keep the second pass back from the edge by about a brush width: water added at the edge creeps out and blunts the points. Aim for a film of about 0.6 in the middle.
2. **Lay each colour over its own part of the shape, as patches that touch and overlap.** Use a round about as wide as a lobe (size 9 to 12) and run each stroke from the middle out to the edge, lightening the pressure where it ends in a tip. Colour must meet colour: where two patches touch, neither should have the first wash between them. Separate strokes of colour on a pale ground dry as stripes, not as a variegated wash.
3. **Make the patches unequal.** Vary their size, their strength (from half strength, about 1.5, to full, 3 to 4.5) and how full the brush is (0.55 to 0.75: the wetter ones travel further). Leave one or two parts of the first pale wash alone as the lightest passages. Patches of one size and strength give transitions of one width, which looks sprayed.
4. **Run the local colour along the edge** with a size 5 round a few pixels inside the outline, except where the edge is meant to stay pale. Otherwise the first wash shows as a halo all round the shape.
5. **Wait for the film to thin to 0.3, then put in a few much stronger touches** (strength 6 to 8, water 0.5, a size 6 round) where the picture needs its darks: the shadowed edge of a lobe, a tip, the deepest red. At this depth they soften but stay put, which gives the picture two kinds of transition and a wider range of value.
6. **For a pale interruption**, touch clear water into one or two places at film 0.2 from a full size 5 round held still for 0.4 seconds. Leave this out if the passage should stay smooth. For a [bloom](#blooms) with a dark rim, touch the water in after the veins of step 7, at film 0.06 to 0.10.
7. **Wait for the film to thin to 0.12, then lift the veins** with a size 2.5 round drained to 0.2: twice along the main ones, once along the rest, so they differ in strength. Start each vein a little way out from where they meet, or the lifting piles up there into a pale blot. Earlier than this the wash flows back and closes the line; once the film has gone, nothing lifts. A stiff flat brush turned end-on lifts a thinner, whiter line; three passes of one looked scratched, not lifted.
8. `dry`.

Work quickly through steps 2 to 4: every stroke uses up the minute and a half the film lasts. Loading with `"water": 0.6` instead of load-then-drain saves a second a stroke. Read the film at the end of step 4; if it is already under 0.3, go straight to the accents.

The trial `variegated_leaf` in the repository's `trials/engine_trials.py` is this method written out, about 160 strokes.

## Softening one edge

[Grahame Booth’s demonstration](https://www.artistsandillustrators.co.uk/how-to/watercolour/how-to-blend-and-soften-watercolours) starts with a clean damp brush outside the colour, skims the edge, then lifts clear. Rinse between passes. In the harness keep the exit short. A long retreat across bare paper can carry a little tail of colour with it, even at light pressure.

For example, a fresh size 12 blue stroke along `y = 70` at pressure 0.94 had its lower edge near `y = 81`. A clean size 10 round running just outside that edge caught enough blue to soften one side and kept the upper edge crisp.

```json
[
  {"action": "load", "brush": "round", "size": 10, "pigments": {}, "water": 0.45},
  {"action": "stroke", "path": [[40, 85, 0.15], [55, 85, 0.9], [105, 85, 0.9], [120, 85, 0.15]], "speed": 100, "smooth": false}
]
```

## Lifting and rewetting

- **Lifting.** As the film thins from 0.3 towards 0.1, try a clean round drained to 0.2. Lift once, `wait` one second and see whether the line fills again. If it does, wait for a thinner film before repeating. In earlier trials two passes took up 30–40% of the colour. Even staining colours such as quinacridone rose can lift while still afloat. For a thinner line, use a stiff `bright` in `golden_synthetic` turned end-on with `"twist": 90`.
- **Preserving an earlier tint.** Lay it first and dry it. Lift the light from the next wash. Staining paints hold better after drying. To protect a dry tint completely, `fix` it (0.10.0 or later). The next wash then gives up less to the lift because its paint locks as it settles, so use fixative only where the tint must hold.
- **Wetting a dry wash again.** After `dry`, lay clear water over the shape with a soft mop in one pass. Charge the new film. Use a light touch because earth and granulating paints can lift as you rewet them.

## Blooms

[Louise De Masi watches the sheen fade](https://www.louisedemasi.com/tips/2024/5/21/how-to-create-or-avoid-watercolour-blooms) to judge when added water may cause a backrun. For a smooth wash, finish while it still flows freely. If one patch starts to lose its shine, resist evening it up with fresh water. Take up a surplus bead with the tip of a thirsty brush or let the wash dry before glazing.

**To make a bloom**, wait until the film has thinned and put clear water down in one spot. Watch the pale centre and the line of displaced colour around it. In this rose wash a full size 8 round, pressure 0.85, held for 0.6 s, made a soft patch at film 0.55, a partial rim at 0.24 and a distinct darker rim at 0.13 and 0.075. The clean round at `water` 0.2 lifted a smaller light at the same points. A large wet brush can start a rim earlier than a small one.

![Dried rose washes after a single touch of clear water. A thirsty brush lifts a small light. A full brush on thinning film pushes the colour out into a ring.](figures/wet-blooms.png)

<details>
<summary>Earlier burnt sienna trials by brush size (0.8.0)</summary>

One dab at pressure 0.8 into a flat wash of burnt sienna, then dried. Each cell gives the size across the rim in pixels, then the darkest stretch of the rim as a multiple of the wash's own strength. The texture of a plain wash read about 1.15. Use the trend across brush sizes as a guide and check the desired effect on scrap with the current harness.

| Brush, held for | film 0.03 | 0.06 | 0.08 | 0.10 | 0.13 | 0.18 | 0.25 |
|---|---|---|---|---|---|---|---|
| round 5, 0.4 s | 22 px, 1.75 | 24, 1.55 | 26, 1.4 | 28, 1.3 | 30, 1.25 | 34, 1.2 | 36, 1.2 |
| round 6, 0.8 s | 26, 1.7 | 30, 1.7 | 34, 1.5 | 36, 1.4 | 38, 1.3 | 38, 1.25 | 38, 1.2 |
| round 7, 0.6 s | 26, 1.75 | 32, 1.7 | 34, 1.55 | 36, 1.45 | 38, 1.35 | 42, 1.25 | 44, 1.2 |
| round 8, 0.8 s | 30, 1.7 | 36, 1.8 | 38, 1.65 | 42, 1.5 | 44, 1.35 | 48, 1.3 | 50, 1.25 |
| mop 14, 2 s | 76, 1.9 | 64, 2.05 | 68, 2.25 | 72, 2.15 | 78, 1.95 | 82, 1.65 | 82, 1.4 |

The small rounds gave stronger rims late in drying. A mop held for 2 seconds still left a rim at film 0.18. A size 2 round left only a faint one even at 0.03.

</details>

## What goes wrong

- **A bloom where you wanted a blend.** The new load supplied too much water for the thinning film. Make the next join sooner or reduce the brush size and fullness.
- **A pale line between the colours.** If the colours never touched, close the gap while the wash is fresh. If a clean brush made the line, stop working it. Water can flow back in. Judge the dry result before glazing.
- **The colour overshoots the outline.** Slow the sweep, lift earlier, or switch to a dab. Check the tilt on the sheet.
- **The charge is pale.** Deep water dilutes it. Use stronger paint, put more than one load in the same place, and expect it to dry lighter.
- **Stripes instead of a blend.** Strokes of colour laid apart on a pale ground. Make them touch.
- **Mud.** Three or more colours stirred together, or complements (a red into a green) worked with the brush. Let colours meet; do not mix them on the sheet with the brush.
- **Blunt tips and filled notches.** Too much water at the edge of the shape. Keep the second pass of the first wash inside the outline.
- **Nothing lifts.** The film has gone. Lift earlier, or use a stiffer hair. Dried staining paint gives up only a fifth to two fifths even to a stiff, drained brush. On fixed paper settled paint gives up nothing, and a wash laid there gives up less while it is wet.
- **Speckle you did not want.** A granulating paint in a film deeper than about 0.6. Lay the wash once, not twice, or use a paint that does not granulate (cobalt blue instead of cerulean or ultramarine; burnt sienna instead of burnt umber to grey a blue).
- **A straight hard line across a soft passage.** Paint travels through a film to the film's boundary and dries there as a crisp edge, so the accidental side of a bed of clear water shows once colour reaches it. Carry the bed off the sheet or well past the reach of the colour (three stroke widths; at two a faint line still showed), or put its boundary on a contour. The same fact used on purpose makes a shape: water laid in the shape wanted, colour dropped in, and the colour takes the water's outline with a soft inside.
- **Islands of colour with paper between.** Clear water and a few drops over a large area. Eleven drops into a bed covering a third of a 960 pixel sheet stayed eleven islands. Over a large area the wash itself is the bed: rows of colour, each mixed for its place and laid while the last is wet.
- **The passage will not go dark.** Paint dropped into clear water dries much lighter than it would on dry paper: at strength 7 between 0.35 and 0.64 depending on how much was dropped, at 2.5 between 0.63 and 0.80. Darks come from paint laid on dry paper, or from a second layer.
- **The bloom has no rim.** The film was still deep or the drop was small. Try a full round of size 5 or more at film 0.06 to 0.10 (see [Blooms](#blooms)). The harness can give a smooth or lobed rim. A finely branching cauliflower edge is less reliable.
- **White slits between the rows of a wash.** Rows spaced at the brush's full painted width leave a hairline of dry paper, and the paint on each side draws it with two hard edges. Space rows at two thirds of that width.
