# Hank for GTA VI 1.1

Hank from Madness Combat as an extra playable character. He is as tall as Jason, keeps his own proportions, and replaces nobody. His coat (below the belt) and both bandana tails move with the game's own cloth physics.

**New in 1.1:** the goggle lenses glow.

**New in 1.0.1:** the installer finds out why the cloth does not move and repairs it. You give folders, not full paths. There is a `Check.cmd`, and Hank can come back by himself after every save.

You can install over 1.0 and 1.0.1.

## You need

| What | Version tested |
|---|---|
| Your own legal copy of GTA VI | 1.0.2.1, the Xbox version run on PC. The installer stops on a version with a different cloth map |
| VODKA | 0.9.2, not on drive G: |
| VISE with ViceHook | 0.9.1 with 0.20.0 |
| VicePeds, the mod | 1.0.6, https://github.com/FrosttysBots/VicePeds |
| vicerpf | 0.15.0, https://github.com/0x000NULL/vicerpf (only for installing; the one inside the VicePeds Importer does not work) |

Install VODKA, VISE and VicePeds first, and check that the VicePeds menu opens in the game with F3.

## Install

1. Make a backup of your saves and your `mods` folder.
2. Close the game and the launcher.
3. Run `Install.cmd` and answer its questions. You can drag folders into the window:
   - the folder of VODKA
   - the folder of the game
   - the folder of vicerpf (not asked if you put it inside this package's folder)
   - whether it may put in the right `vicerpf_mods.dll`, if yours cannot load moving cloth. Your old one is kept
   - whether you always want to be Hank instead of Jason
4. Start the game, press F3, open **Custom Characters** and pick **Hank Coat**.

**Do not just copy `Hank Coat.character` into the folder by hand.** You would get Hank, but his coat and tails would be stiff.

The installer adds these files to VODKA's `mods` folder:

- `Custom Characters\Hank Coat.character`
- `loose\HankCloth\stream\csw_hank_coat.zsm`, `csw_hank_tail_left.zsm`, `csw_hank_tail_right.zsm`
- `loose\HankCloth\stream\characters_secondary_motion_asset_map.zsmam`: the game's list of moving cloth with Hank added, made on your computer from your own game
- only after your yes: `vicerpf_mods.dll` 0.2.6, and one line in `Custom Characters\loader\places.txt` (always Hank)

At the next start VicePeds' own loader adds the character to `mods\rpf\common.rpf`, as it does for every custom character.

## Always Hank

Before the game saves, VicePeds turns you back into Jason, because a save made as somebody else would load wrongly. With "always Hank" it turns you into Hank again about 3 seconds later, and also after loading and after a respawn. You can change it in the game: F3 > **Jason and Lucia** > **Jason** > **Hank Coat** or **Normal Jason**.

- In cutscenes, and when you see Jason while playing Lucia, he still looks like Jason.
- The menu may say that Hank "was saved with an older importer". That is on purpose: VicePeds would otherwise build a second Hank into the game, and that one has no moving cloth.
- If a mission does not go on, set **Normal Jason** for it.

## The cloth does not move

Start the game once, load your save, close the game and run `Check.cmd`. It shows what is wrong. The usual reasons:

1. **The wrong `vicerpf_mods.dll`.** The VicePeds download holds one that cannot load moving cloth, and its guide tells you to overwrite the one you have. Run `Install.cmd` again and say yes to version 0.2.6. Do this again if you reinstall VicePeds.
2. **Only the character file was copied.** Run `Install.cmd`.
3. **VicePeds built Hank into Jason's place.** This happens with Hank 1.0 on a computer with the VicePeds Importer. In the game set F3 > **Jason and Lucia** > **Jason** > **Normal Jason**, close the game, wait a minute, start and close it once more, then run `Install.cmd`.

## Remove

Close the game and the launcher, then run `Remove.cmd`. It deletes only the files listed above, and only if they are unchanged. It puts your old `vicerpf_mods.dll` back if no other mod has loose files.

## Good to know

- The lenses glow with a material of the game's own. The brightness cannot be changed in the game.
- If all of Hank except the lenses is white, you have an early, faulty copy of 1.1. Install this one over it.
- In a long stride or a deep crouch a small patch of leg may show through the coat for a moment.
- The coat above the belt moves with the body and is not cloth.
- Another mod that changes the same cloth list cannot be used together with this one. The installer tells you and stops.

## If something goes wrong

Send the text of `Check.cmd`, and `mods\vicerpf_mods.log`, `vise.log` and `mods\Custom Characters\loader\log.txt`. Look through them first, because they contain folder names from your computer.

Licence and credits: `LICENSE.md`. A log of a working start: `TEST-LOG.txt`.
