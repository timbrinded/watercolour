# Actions, brushes and paints

## Starting a painting

```bash
watercolor new <directory> --prompt "<brief>" [--size 512] [--height 360] [--seed 0] \
    [--support cold_press|hot_press|rough] [--ground <image>] \
    [--palette name,name,...] [--stroke-budget N] [--no-scrap] [--no-pencil] [--pencil-after-paint]
```

- `--size` sets the width in pixels and `--height` defaults to the width. Each dimension can be 128 to 4096 pixels from 0.14.0 onwards. Earlier versions accept up to 1024 pixels.
- `--palette` names the paint box for this painting; the default is the thirteen paints of the first table under [Paints](#paints). The paints of the second table must be named here.
- `--stroke-budget` sets a limit on strokes, blots, pen lines, dry-media lines (`draw`), masking and fixative on the painting itself. A pass that would exceed it is refused whole, and the limit cannot be changed once the painting is started. Without it there is no limit (0.13.0 or later; before, the limit was 150 unless another was given). Give one only when the brief asks for a set number of strokes.
- `--no-pencil` refuses `pencil`, `erase` and `draw` on the painting. `--pencil-after-paint` (0.12.0 or later) allows `pencil` once paint is on the painting; without it pencil is the underdrawing only. The two cannot be given together.
- `--seed` fixes the paper and the small variation in each brush load. For a replay, keep the engine version too. From 0.15.0 a stroke in a pool can keep carrying colour after the brush lifts.
- `--support` is what the painting is painted on, fixed for the whole painting and shared by its scrap sheet. The default, `cold_press`, is the sheet every earlier painting was painted on.
- `--ground <image>` prints an image on the sheet before any paint. White leaves the support as it is and darker values multiply it, as ink does; transparency counts as white. The image is resampled to the sheet and refused when its proportions differ from the sheet's by more than 2%, so give `--size` and `--height` in its proportions. The print lies under all paint and never lifts or moves. The scrap sheet carries the middle of it, at the painting's scale.

| Support | What changes |
|---|---|
| `cold_press` | Nothing: the default. |
| `hot_press` | Smooth. The grain is fine and a fifth as deep, so bare paper and washes show almost no speckle and a pencil line is even. A dry brush leaves a tone mottled by the grain and broken where the hairs part, not fragments. The film stays on top a little longer, but the sheet holds less water, so a wash dries sooner in all. Tide lines and blooms dry harder, and paint lifts more easily. A film counts as shiny from 0.03, not 0.15. |
| `rough` | A coarse grain of broad tops and deep pits. Water gathers in the pits, so a flat wash mottles as it dries; granulating paint gathers coarsely; a dry brush paints the tops and leaves fewer, larger white pits; bare paper shows its relief. |

The strength bands, film depths and dry-brush recipe in this skill were measured on `cold_press`. On another support, try a load on the scrap sheet first; `supports-and-grounds.md` has the film and drying times on each.

## A pass

A pass is a JSON file holding a list of actions, carried out in order.

| Action | Fields | Notes |
|---|---|---|
| `load` | `brush`, `hair`, `size`, `pigments`, `water`, `rinse` | `size` is the radius in pixels, 0.5 to 80. `pigments` maps paint names to amounts totalling at most 8. `water` is how full the brush is, 0 to 1. With `"rinse": false` the new mix is added to what the same brush already holds. |
| `drain` | `water` | Touch the brush to a cloth. This caps its fullness (0 to 1), keeping the mix at the same strength. It takes one second on every sheet, enough for a current to carry paint past a join. For a fresh brush, setting `water` on `load` takes no time and allows the usual small variation between loads. |
| `stroke` | `path`, `speed`, `smooth`, `dwell`, `sheet` | Each point of `path` is `[x, y]`, `[x, y, pressure]`, or a mapping with `x` and `y` and any of `pressure` (0 to 1, default 0.7), `angle` (0 upright to 90 laid flat, default 45), `twist` (-90 to 90 degrees, flat heads only, default 0) and `t` (seconds). Either every point gives `t` or none does; times must not run backward, and a timed stroke lasts at most 120 seconds. Repeat a position with a later `t` to rest the brush without changing direction. Without times the brush travels at `speed` pixels per second (default 120). `smooth` curves the path, and everything set along it, through its points. A single point is a dab held for `dwell` seconds (default 0.3, at most 10); a longer dwell releases more water. |
| `blot` | `path`, `radius`, `sheet` | Radius 1 to 80. Takes up most surface water and loose pigment. |
| `pencil` | `path`, `darkness`, `radius`, `smooth`, `sheet` | Each point is `[x, y]` or `[x, y, pressure]`; a point with no pressure is drawn at full pressure. `darkness` (default 0.6) is more than 0 and at most 2.5 (0.12.0; before, unchecked); `radius` (0.5 to 10, default 0.9, 0.12.0) is the half-width at full pressure, and lifting narrows the line to half and fades it. Lines drawn over one another build tone. Allowed only until paint first touches the painting, unless it was started with `--pencil-after-paint`: then pencil on dried paint lies on the paint, under any paint laid later, and takes nowhere paint is still wet. Pencil drawn over masking fluid comes away with it. Does not count against the budget. `dry-media.md` has the darkness of each setting. |
| `erase` | `path`, `radius`, `sheet` | Removes pencil from bare paper; pencil under or on paint is out of its reach (0.12.0). Allowed only until paint first touches the painting, even with `--pencil-after-paint`. |
| `wait` | `seconds`, `at`, `film`, `sheet` | Up to 3600 seconds. Water keeps moving and drying. Use `{"action": "wait", "seconds": 1}` to see where a current carries the paint. With `"at": [x, y]` and `"film": depth`, the harness reads the same 5 × 5 patch as `look --at` immediately and at intervals of up to a second. It stops at the first reading at or below that depth or when time runs out. |
| `dry` | | Waits until every sheet is dry. |
| `tilt` | `x`, `y`, `sheet` | Each within 0.3. Positive `y` pulls paint down the sheet. Stays until changed. |
| `mask` | `path`, `radius`, `smooth`, `sheet` | Masking fluid (0.8.0 or later). Each point is `[x, y]` or `[x, y, pressure]`; `radius` (0.5 to 40) is the width at full pressure, a point with no pressure is laid at full pressure, and lifting narrows the line to 0.15 of it, so one stroke tapers like a brush. It seals the paper: no water crosses into it, a wash dries against it with a crisp, darker edge, paint already under it is kept, and paint landing on it stands on the rubber. From 0.10.0 any radius and any taper seals an unbroken line at every angle: the finest fluid seals a band one to two pixels wide (one along a row or column on whole-pixel coordinates, about 1.5 at other angles), and the paper it kept stays white beside a dark wash. It forms only where no film of water stands. Counts against the stroke budget. |
| `unmask` | `path`, `radius`, `sheet` | Rubs masking fluid away: all of it, or along a path (`path` and `radius` together). Paint dried on the rubber comes away with it; paint still wet on it is smeared onto the paper, so `dry` first. |
| `pen` | `path`, `width`, `ink`, `speed`, `smooth`, `sheet` | A line in ink (0.10.0 or later). Each point is `[x, y]` or `[x, y, pressure]`; `width` (0.25 to 8) is the full width of the line at full pressure, a point with no pressure is drawn at full width, and lifting narrows the line to 0.15 of it. No line is drawn narrower than one pixel: a finer one lays a pixel's worth of ink along its path. `ink` maps paints on the palette to the amount laid on each pixel the line covers, more than 0 and at most 8 in all; the same amount is laid from the start of the line to its end, however long it is. On dry paper the ink lies on the paper with a crisp edge, and the pixels beside the line stay paper; where a film of water stands it goes into the water and spreads with it; on masking fluid it comes away with the rubber. The pen moves at `speed` pixels per second (default 120); a single point is a dot that takes 0.3 seconds. It needs no brush and leaves the brush in hand as it is. Counts against the stroke budget and ends the underdrawing. A one-pixel line along a row or column on whole-pixel coordinates dries to about 0.21, 0.05 and 0.003 in `carbon_ink` at 0.5, 1 and 2, and about 0.43, 0.19 and 0.04 in `soluble_ink`. Between pixel centres the ink is shared between two pixels, so the same line at 2 in `carbon_ink` reads about 0.05 on two pixels; whole-pixel coordinates give the crispest line and dot. |
| `fix` | `path`, `radius`, `sheet` | Fixative: alum size or acrylic medium (0.10.0 or later). With neither field it covers the whole sheet; otherwise give `path` (points `[x, y]`) and `radius` (1 to 80) together. Paint settled on the paper under it, whether before the fix or after, can no longer be lifted, rolled into the grain or scrubbed: a later wash, pour or stiff brush leaves it exactly as it was. Wet paint on it flows and spreads as on bare paper, but each grain is locked as it settles, so a drained brush or a blot takes up only what is still in the water: from a wash losing its shine a drained brush lifts about half as much as from bare paper. It is laid only where no film of water stands, and not on masking fluid. It cannot be seen and cannot be removed. Takes 5 seconds. Counts against the stroke budget. Does not end the underdrawing. |
| `draw` | `medium`, `pigments`, `path`, `radius`, `smooth`, `sheet` | Dry media (0.12.0 or later): `coloured_pencil` (wax or oil pencil, crayon) or `pastel` (soft pastel, chalk; with `ivory_black`, charcoal). `pigments` maps paints on the palette to the stick's strength, more than 0 and at most 4 in all; add `opaque_white` for tints and white. Each point is `[x, y]` or `[x, y, pressure]`, pressure 0 to 1 (default 0.7): light pressure marks only the peaks of the grain, full pressure fills it, and 0 lifts the stick, so one action can hold a whole patch of hatching. `radius` (0.5 to 20) is the half-width at full pressure, narrowing to half as the stick lifts. `smooth` defaults to false. The mark lies over the paint and earlier marks and under any paint laid later; paint under it can no longer be lifted, and no water moves it. It takes only on paper with no film and no fuller than damp, and never on masking fluid. The stick travels at 80 pixels per second. Counts against the stroke budget; does not end the underdrawing. Refused with `--no-pencil`. `dry-media.md` has the values. |

Fixative, for example:

- `{"action": "fix"}`: the whole sheet, before the first ink pour, so that the ink is permanent once it has settled.
- `{"action": "fix", "path": [[40, 60], [200, 60], [200, 140]], "radius": 24}`: alum over passages that have dried.
- `{"action": "fix", "path": [[128, 128]], "radius": 60, "sheet": "scrap"}`

`"sheet": "scrap"` sends an action to the 256 by 256 scrap sheet, if the painting has one. Scrap strokes are not counted, so they take nothing from a stroke budget.

### Layers (0.11.0 or later)

- Paint dries once no film stands on it and the paper is no fuller than 0.6, as `look --at` reads it. Paint laid on paint that has dried lies over it as a new layer, and so does paint the water carries onto it. Water standing on dried paint again, clear or not, does not make it wet paint: colour charged into that water, or spreading through it, settles over it. Covering paint then hides what is beneath in proportion to its thickness (`body-colour.md` has the coats and values); transparent paint glazes as before.
- Paint laid into paint that is still wet from being laid mixes with it, so white dropped into a wet wash spreads as a milky tint.
- The water of a new layer lifts from the dried layer under it as clear water does, whatever paint it carries; what it lifts mixes into the new layer.
- When a third layer begins, the two older ones are merged where they look the same mixed (transparent glazes, the same paint again), and stay liftable. Under covering paint, where merging would change the colour, the oldest is kept only as its colour: nothing lifts or moves it any more.
- Pencil drawn before the paint lies under it, so covering paint hides it. Pencil drawn on dried paint (`--pencil-after-paint`) and `draw` marks lie on the paint, under any paint laid later (0.12.0).

Each load picks up slightly more or less pigment and water than asked for, as a real brush does.

## Brushes

A brush is the shape of its head, the hair it is made of, and its size. `hair` is optional; left out, the head is made of the hair usual for its shape. Use the [brush sheets](brush-marks.md) to compare dry marks and see the settings behind them.

| Shape | Head | Use |
|---|---|---|
| `round` | round, pointed; a fifth of its width at no pressure | Most strokes; swells and tapers strongly. |
| `designer` | round, long and slim | Drawing and long expressive lines; widest range of width. |
| `spotter` | round, short | Small precise touches; holds little. |
| `rigger` | round, very long and thin | Lines. Holds twice a round. |
| `extended_point` | fine point on a large reservoir | Long fine lines without reloading. |
| `mop` | round, soft (squirrel) | Large washes; holds two and a half times a round. |
| `stippler` | round, stiff, hairs apart (badger) | Broken texture. |
| `flat` | flat, square end | Planes and bands with square ends; keeps 90% of its width at no pressure. |
| `bright` | flat, short | Short controlled planes. |
| `flat_wash` | flat, wide, soft (squirrel) | Broad even washes. |
| `hake` | flat, wide, thin (goat) | Background washes. |
| `comber` | flat, hairs apart | Several fine lines in one stroke: grass, fur. |
| `fan` | flat, thin, spread | Sparse streaks. |
| `angular` | flat, end cut at an angle | Strokes that begin and end on a slant. |
| `dagger` | slanted, tapering (sable blend) | Fine line to broad stroke by pressure. |
| `sword` | long slanted point (Kolinsky) | Lining; the widest change of width. |
| `filbert` | flat, rounded end | Petal and leaf marks. |
| `cats_tongue` | rounded end drawn to a point | As a filbert, with a point. |
| `oval_wash` | rounded, large, soft (squirrel) | Washes with a soft rounded edge. |

| Hair | Holds | Character |
|---|---|---|
| `kolinsky_sable` | most of the sables | Finest point, strong spring. |
| `red_sable` | standard | The baseline. |
| `sable_blend` | a little less | Firmer; parts sooner. |
| `squirrel` | more than twice a sable | Very soft; lays a lot of water, soft edge. |
| `goat` | nearly twice a sable | Soft, no point; for washes. |
| `badger` | little | Stiff; breaks the mark up. |
| `golden_synthetic` | less than sable | Springy, with a quick release. |
| `synthetic_sable` | slightly less than sable | Behaves as sable. |
| `synthetic_squirrel` | nearly twice a sable | Behaves as squirrel. |

A brush that is running dry, moving fast, or carrying thick paint parts into clumps and leaves streaks along the stroke; on paper that already has a film of water even a thick load goes on unbroken. A full brush presses paint along less than a damp one does. A damp brush also carries wet paint on its tip and gives it back further along the stroke, and the emptier it is the more of that paint it keeps: this is why a brush at about 0.6 blends and one at 0.2 lifts. At zero `twist` a straight blade sits across its travel. `angular`, `dagger` and `sword` have diagonal cuts. To put each cut along the stroke, turn it about 63°, 59° or 51° respectively. A round head ignores `twist`.

## Paints

| Name | Colour | Behaviour |
|---|---|---|
| `french_ultramarine` | warm deep blue | granulates strongly |
| `cerulean_blue` | cool pale blue | granulates strongly, fairly opaque |
| `cobalt_blue` | middle blue | smooth; the usual sky blue |
| `phthalo_green` | cold strong green | stains; hard to lift |
| `hookers_green` | deep green | stains moderately |
| `hansa_yellow` | clean lemon yellow | stains; transparent from 0.11.0, so over a dried colour it glazes it |
| `yellow_ochre` | dull earth yellow | fairly opaque |
| `quinacridone_rose` | cool rose | stains strongly |
| `cadmium_red` | warm opaque red | |
| `burnt_sienna` | orange-brown earth | the usual partner for a blue in a grey |
| `burnt_umber` | dark brown earth | granulates |
| `ivory_black` | black | use sparingly, in mixes |
| `opaque_white` | covering white | over dried paint it lies on top and covers (0.11.0): `body-colour.md` |

### Paints that must be named in `--palette`

On 0.10.0 or later, for styles that ask for them: `--palette hansa_yellow,quinacridone_rose,phthalo_turquoise,phthalo_blue,dioxazine_violet`. Strengths are for filled rows of a size 8 flat on dry paper.

| Name | Colour | Behaviour |
|---|---|---|
| `phthalo_blue` | intense cold blue | Stains like phthalo green; does not granulate. Pale, it leans to cyan; a full blue needs strength 5 or more (value 0.33 at 5). The blue for glazes that must hold. |
| `phthalo_turquoise` | turquoise | Stains; never granulates. Best at 1 to 4; heavier, it turns green. One part with three of `phthalo_blue` gives cyan. |
| `dioxazine_violet` | intense violet | Stains; never granulates. Violet at 1 to 2.5; at 5 a near-black violet (value 0.17). |
| `viridian` | clear cool green | Lifts evenly once dry, unlike phthalo green; granulates a little. |
| `fluorescent_pink` | opera, neon pink | Neon at 2 to 5; heavier, it turns red. |
| `fluorescent_yellow` | acid lemon | Neon from 2.5. |
| `carbon_ink` | neutral black ink | As dark as `ivory_black` at about half the load; does not granulate. Once dry it barely lifts, so washes and scrubbing can go over a line (a clear wash over a dried line moved about 1% of its ink). |
| `soluble_ink` | cool black dye ink | Does not granulate. Water that reaches a dried line takes most of it back up, and a damp brush drawn across it pulls it out into grey shading (a clear round leaves about half the line it crosses, a flat about a fifth). Every later wash over it dissolves it too. `measured_layers.py` refuses it: every later layer dissolves it. |
| `azurite` | deep mineral blue | Covering (0.11.0): a round 6 at 4 in two coats took a dark of 0.16 to 0.30, its own colour on white paper being 0.32. Smooth thick fills dry flat. `body-colour.md`. |
| `malachite` | mineral green | Covering (0.11.0): one coat at 4 over a dark of 0.16 reads 0.37, two 0.44 (0.51 on white paper). `body-colour.md`. |
| `shell_white` | chalky warm white (gofun) | Covering (0.11.0), but less than `opaque_white`: at 4 over a dark of 0.16, one coat 0.49, two 0.64, four 0.77. `body-colour.md`. |

The fluorescent paints stain and do not granulate. They do not glow and are never lighter than the paper, so a dull or dark surround is what makes them read as neon; `measured_layers.py` refuses them. Neon orange is `fluorescent_pink` 1.25 with `fluorescent_yellow` 3.75, and lime is `fluorescent_yellow` 3.5 with `phthalo_turquoise` 1.5.

Granulating paints settle into the grain of the paper and look speckled in a wash; in a film of water deeper than about 0.6 (a wash laid twice, a deep sky) they gather into distinct dark specks. Staining paints (phthalo green and blue, phthalo turquoise, quinacridone rose, dioxazine violet) hold under later washes once dry, and a stiff, drained brush takes off only a fifth to two fifths. While still wet they lift and blot like any paint.

## Looking

```bash
watercolor look <directory> [--view color|value|wetness] [--region x0,y0,x1,y1] [--grid] [--scrap] [--at x,y ...]
```

- `color` is the painting as it appears; wet paint looks a little darker than it will dry.
- `value` shows lightness only.
- `wetness` shows how wet the sheet is on two continuous scales, with the scale drawn beneath the picture. The film of water standing on the surface runs from pale blue (a trace) through mid blue (0.4) and deep blue (0.8) to violet (1.5) and magenta (2.5, flooded). Paper with no film on it turns from grey (dry) to green as it fills with water.
- `--region` enlarges part of the sheet; `--grid` draws labelled pixel coordinates over it.
- `--at x,y` (repeatable) reads the wetness at a point as numbers: `film`, the depth of water on the surface, and `paper`, how full the sheet is from 0 to 1. Use it before any stroke whose result depends on wetness.

`status` reports the clock, the strokes used and the stroke budget (`null` when there is none), the `support` and whether a printed `ground` lies on it, what is in the brush and how full it is, and for each sheet its `wetness` (the film at its deepest, the film's usual depth where there is one, and how full the damp paper is) and the share of it that is shiny (film over 0.15, or 0.03 on `hot_press`), moist (a thinner film), damp (no film, paper more than 0.6 full) or dry. Those four names are only landmarks on the two scales; the numbers are what to act on.

When the last pass stopped before its end, because the command was killed or a fault ended it, every report also carries `interrupted_pass`: `actions_completed` out of `actions_given`, and `seconds_passed_in_next_action`, the part of a `wait` or `dry` that had already run when it stopped. Giving the same `paint` command again carries on from there, and its report then has `resumed_after_action` with the number of actions it did not repeat. A pass that differs in any way is a new pass and starts from its first action.

`watercolor --version` prints the version. `drain`, `wait` with `film`, `--at` and the wetness scale need 0.5.0 or later; carrying on after a command is cut short needs 0.5.2; water showing as light in the colour picture needs 0.6.0; the lit rim of a pool that stands proud needs 0.7.0; `pen`, the two inks, masking fluid's unbroken finest line, `fix`, `--support`, `--ground` and the paints that must be named in `--palette` need 0.10.0; layers, the covering paints and a transparent `hansa_yellow` need 0.11.0; `draw`, `--pencil-after-paint`, and pencil `radius`, pressure and building tone need 0.12.0; a painting with no stroke budget needs 0.13.0.
