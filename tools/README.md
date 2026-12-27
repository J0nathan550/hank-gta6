# Build tools

These scripts built Hank. They are here to read and to learn from. **To play you don't need them.**

You need Windows with Git Bash, Blender 5.3, Python with NumPy and Pillow, your own GTA VI 1.0.2.1, the VicePeds **Importer** 1.0.6, vicerpf 0.15.0, and `SKEL_Hank_v1.0.blend` from [SkelStudio's page](https://www.newgrounds.com/art/view/skelstudio/madness-hank-skel-cg-rig). The game files are only read.

| Folder | What it does |
|---|---|
| `p3` | Fits the model to the game's skeleton, in Blender |
| `p4` | Makes the game model: fewer triangles, baked textures |
| `p6` | Reads and writes the game's cloth files, and ties a model to cloth |
| `p7` | Hank's tails and coat, packing, and a check of the whole chain |
| `p8` | Removes the importer's copy of the model from a finished character |
| `p9` | The glowing lenses, and their check |

The numbers are the steps of the original work plan. Some test programs are left out because they only fit the computer they were written on, so a few comments name scripts that are not here.

## Settings

```bash
export APP='C:\path\to\VicePeds Importer\resources\app'
export CHARACTERSWAP_GAME='C:\path\to\game'
export CHARACTERSWAP_VODKA='C:\path\to\VODKA'
export CHARACTERSWAP_WORK='C:\path\to\an\empty\work\folder'
export PYTHONIOENCODING=utf-8
V='C:\path\to\vicerpf.exe'; O='C:\path\to\output'; BL='/c/Program Files/Blender Foundation/Blender 5.3/blender.exe'
mkdir -p "$O/own" "$O/chars" "$O/out" work
```

## Steps

Run them from the top folder of the repository, with the `.blend` file there.

```bash
"$BL" -b --factory-startup --disable-autoexec SKEL_Hank_v1.0.blend --python tools/p3/fit.py -- work
"$BL" -b --factory-startup --disable-autoexec work/Hank_work.blend --python tools/p4/build.py -- work/game
python tools/p7/tails.py "$APP" 'work\game\Hank.glb' "$O\\own"
python tools/p7/coat.py "$APP" "$O\\own\\Hank_tails.glb" "$O\\own" "$O\\own"
python tools/p9/make_glow_characters.py "$APP" "$O\\own\\Hank_tails.glb" "$O\\chars" 50000 24000 8000 "$O\\own\\ties_all.json" "Hank Coat=20000=own=plain"
python tools/p7/pack.py "$APP" "$V" "$O\\own" "$O\\out" "Hank Coat"
python tools/p7/check.py "$APP" "$V" "$O\\chars\\Hank Coat.character" "$O\\out"
python tools/p8/strip_source.py "$O\\chars\\Hank Coat.character" "$O\\Hank Coat.character"
```

If a build was stopped halfway, use a new empty work folder for the next one.

## Licence

The scripts are under the [MIT licence](LICENSE). Hank himself is not: he stays under [CC BY-NC-SA 3.0](../LICENSE.md).
