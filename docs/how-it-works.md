# How Hank works

Everything here was found by comparing the game's own files (version 1.0.2.1) and by tests in the game. File layouts build on the documentation of [vicerpf](https://github.com/0x000NULL/vicerpf).

## The character

SkelStudio's model is scaled evenly to Jason's height (1.83 m), fitted to the game's skeleton, and reduced to 47,807, 23,999 and 7,999 triangles for near, middle and far. The [VicePeds](https://github.com/FrosttysBots/VicePeds) importer turns it into a `.character` file, which VicePeds loads as an extra person at the start of the game.

## The cloth

| Part | How |
|---|---|
| Coat below the belt | One open sheet of 277 points and 240 faces, slit at the back. The row at the belt is fixed, the hem may move up to 30 cm |
| Bandana tails | A cloth of 50 points each, fixed inside the knot |

- The game keeps cloth in `.zsm` files. A list, `characters_secondary_motion_asset_map.zsmam`, says which model has which cloths and body shapes.
- The model's points are tied to the cloth in the vertex data: vertex streams 20 and 21 grow from 4 to 16 bytes a point. For a tied point, stream 20 also holds three cloth points and their weights.
- The material must be the variant for cloth, whose name ends in `_secmo`.
- The mod loader reads these files loose from `mods\loose\HankCloth\stream`. No game archive is replaced.
- The installer makes the list on your computer, from your own game, by adding one entry for Hank. The package contains no copy of the game's list.

## The glowing lenses

A second material in the same model draws a copy of the 408 lens triangles, 1.5 mm in front of the painted ones. It is `ped_standard_emissive_layer`, which the game uses for glowing eyes.

One trap cost us a version: the game has two families of clothing materials.

| Family | Where the colour picture comes from |
|---|---|
| `ped_standard_muv...`, used by the importer | Laid on by the outfit while the game runs |
| `ped_standard...`, which includes the glowing one | Named in the model file |

With one material of each family in the same model, the lenses glowed but the rest of Hank was white. No character file of the game mixes the two. Hank's body now uses `ped_standard_secmo` and names its own pictures, and the colours are right.

## Always Hank

VicePeds turns you back into Jason before the game saves, because a save made as another character loads wrongly. Its option "Jason and Lucia" then turns you into Hank again. The installer only sets that option.
