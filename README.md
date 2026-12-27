# Hank for GTA VI

![Hank from the front, the side and the back, and his face with red goggles](docs/images/hank.jpg)

Play as **Hank from Madness Combat** in GTA VI. He is an extra character and replaces nobody.

- His long coat and both bandana tails move with the game's own cloth physics
- His red goggle lenses glow
- He is as tall as Jason and keeps his own proportions
- He can come back by himself after every save, if you want
- An installer, a checker and a remover are included

### [⬇ Download the latest version](https://github.com/J0nathan550/hank-gta6/releases/latest/download/Hank-for-GTA-VI.zip)

<sub>This picture is a render of the model made for the game. Screenshots are below.</sub>

## Pictures

![Hank aims a shotgun at a police helicopter in the game, his bandana tails flying behind him](docs/images/in-game-helicopter.jpg)

<sub>In the game</sub>

| Details | Coat and tails while running |
|---|---|
| ![Close-ups of the shirt, belt and bandaged hand](docs/images/details.jpg) | ![Two moments of a run with the coat and tails swinging](docs/images/cloth-running.jpg) |
| Render of the game model | Cloth test without textures. The tails are coloured to tell them apart |

**More:** [how Hank was made](docs/making-of.md), with the pictures from building him.

## What you need

| | Tested version | Where |
|---|---|---|
| GTA VI, your own legal copy | 1.0.2.1 (Xbox version on PC) | |
| VODKA | 0.9.2, not on drive G: | Its GitHub page was blocked for legal reasons on 2026-12-27, so there is no link here |
| ViceHook | 0.20.0 (with VISE 0.9.1) | [0x000NULL/vicehook](https://github.com/0x000NULL/vicehook/releases) |
| VicePeds, the **mod** | 1.0.6 | [VicePeds-Mod-1.0.6.zip](https://github.com/FrosttysBots/VicePeds/releases/tag/v1.0.6) |
| vicerpf, only for installing | **0.15.0** | [vicerpf-v0.15.0-windows-x64.zip](https://github.com/0x000NULL/vicerpf/releases/tag/v0.15.0) |

Other versions may work but were not tested. The installer stops, without changing anything, if your game's cloth list is a different one.

## Install

1. Install VODKA, ViceHook and VicePeds. In the game, **F3** must open the VicePeds menu.
2. Back up your saves and VODKA's `mods` folder. Then close the game and the launcher.
3. [Download Hank](https://github.com/J0nathan550/hank-gta6/releases/latest/download/Hank-for-GTA-VI.zip) and unpack the zip.
4. Unpack vicerpf 0.15.0 **into the same folder**, next to `Install.cmd`. The installer then finds it by itself.
5. Run **`Install.cmd`**. It asks for the folders of VODKA and the game, which you can drag into the window, and may ask two questions:
   - **Put version 0.2.6 in?** Only if your `vicerpf_mods.dll` cannot move cloth. Say yes; your old file is kept.
   - **Always Hank?** Yes turns you back into Hank after every save, load and respawn.
6. Start the game, press **F3**, open **Custom Characters** and pick **Hank Coat**.

> [!IMPORTANT]
> Don't copy `Hank Coat.character` into the game by hand. You would get Hank, but with a stiff coat.

Windows may warn about `Install.cmd` because it comes from the internet. It is a plain text script: you can read all it does in [Hank.ps1](mod/Hank.ps1).

## Something is wrong?

| Problem | What to do |
|---|---|
| The coat or tails don't move | Start the game once, load a save, close the game and run `Check.cmd`. It says what is wrong |
| The cloth stopped after reinstalling VicePeds | Run `Install.cmd` again. VicePeds brings a `vicerpf_mods.dll` that cannot move cloth |
| You turn into Jason when the game saves | That is on purpose, a save made as somebody else would load wrongly. Choose "always Hank" to come back after about 3 seconds |
| You are still Jason in cutscenes | This is a limit of the mod |
| You want him gone | Close the game and run `Remove.cmd` |

More in the [full guide](mod/README.md). Still stuck? [Open an issue](https://github.com/J0nathan550/hank-gta6/issues/new/choose) with the text of `Check.cmd`.

**Known limits:** in a long stride or deep crouch a bit of leg may show through the coat for a moment. Swimming, vehicles and ragdoll are not fully tested. Another mod that changes the game's cloth list cannot be used together with this one.

## How it works

Curious how a character gets moving cloth and a glowing material? See [docs/how-it-works.md](docs/how-it-works.md). The scripts that build Hank are in [tools/](tools/). What changed in each version is in the [changelog](CHANGELOG.md).

## Credits and licence

- **Model:** ["Madness - Hank Skel CG Rig"](https://www.newgrounds.com/art/view/skelstudio/madness-hank-skel-cg-rig) by **SkelStudio**
- **Character:** Hank J. Wimbleton from Madness Combat by **Krinkels**
- **Tools:** VicePeds by FrosttysBots; vicerpf and its mod loader by 0x000NULL; Blender

Hank is shared under [CC BY-NC-SA 3.0](https://creativecommons.org/licenses/by-nc-sa/3.0/), like the original model: give credit, no commercial use, same licence for your changes. Details in [LICENSE.md](LICENSE.md). The scripts in `tools/` are under the [MIT licence](tools/LICENSE).

This is an unofficial fan work. SkelStudio, Krinkels, Rockstar Games and Take-Two Interactive did not make or approve it.
