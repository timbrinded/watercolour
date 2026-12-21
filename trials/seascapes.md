# Sea States

![An estuary at dusk, a green breaker above a reef and gannets circling a sea stack](../docs/images/sea_states.jpg)

Seven watercolours on cold-press paper. Each composition starts with a blank sheet and a small palette. The scripts plan the marks. The painting session applies them in order and records the work.

| Painting | Composition | Width × height | Seed |
| --- | --- | ---: | ---: |
| Cross Sea | `breaker` | 2160 × 1350 | 712 |
| The Evening Moorings | `estuary` | 2520 × 1120 | 181 |
| Updraught | `sea_stack` | 1440 × 2160 | 917 |
| The Last of the Light | `galleon` | 2160 × 1440 | 1607 |
| Broaching | `broaching` | 2000 × 1400 | 1789 |
| A Lee Shore | `lee_shore` | 1360 × 1920 | 1835 |
| Through the Bar | `rescue` | 2160 × 1080 | 1847 |

![A galleon climbing a breaking wave against a squall](../docs/images/last_light.jpg)

![A galleon rolls into the trough, its bow lost in a wall of spray](../docs/images/broaching.jpg)

![A brig heels under the cliffs at sunset as spray climbs towards the lighthouse](../docs/images/lee_shore.jpg)

![A lifeboat crew pulling into a moonlit breaker, a lantern at the stern](../docs/images/rescue.jpg)

From the repository root, choose a composition and a fresh directory.

```bash
uv run --frozen python trials/seascape.py breaker paintings/cross_sea
```

For a small study, add `--scale 0.3` to that command. At a different scale the brush widths and paths change with the drawing, while the paper grain stays the same size. The washes will settle differently.

Paint the numbered passes in order. Each pass returns a view of the sheet in `sheet/looks/`. To inspect each stage before continuing, run the paint command once per file.

```bash
(
    set -e
    for pass in paintings/cross_sea/passes/*.json
    do
        uv run --frozen watercolor paint paintings/cross_sea/sheet "$pass"
    done
    uv run --frozen watercolor finish paintings/cross_sea/sheet
)
```

If painting stops during a pass, resume with the same file, then continue with the remaining files. Repeating a completed pass lays down those marks again. The finished sheet contains `painting.png`, `timelapse.mp4` and the action history in `log.jsonl`.

In *Cross Sea*, masking fluid saves the white lip of the wave. A drier round brush breaks up the spray. *The Evening Moorings* gets its light from bare paper and transparent washes, with a pen for the rigging. *Updraught* releases its first mask after the sky dries. The stone can then take warm colour while a second mask protects the birds and the foam.

In *The Last of the Light*, a break in the sky lights the sails from behind. Masking keeps paper white at the bow and under the amber wash on the stern windows. A short wave cuts back across the foreground swell.

*Broaching* uses the same six pigments. The storm and sea meet in a single wet wash that leaves no horizon. The only masking is under the stern lights. A round brush carries white over the dried hull and across the rigging. Several flicks from the same brushful let the spray thin out as it blows away.

In *A Lee Shore* the low sun and the high lamp are two small reserves of bare paper. The rain slants down from the left. A column of spray rises against the cliff on the opposite diagonal. The brig has just enough room to turn between them.

*Through the Bar* takes the eye down to the rowers. A thin wash of phthalo turquoise lets moonlight through the lip of the wave. White laid in short strokes across the bow takes some of the boat back into the water.
