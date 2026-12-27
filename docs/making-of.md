# How Hank was made

The road from a Blender model to a playable character, in the order it happened. The technical side is in [how-it-works.md](how-it-works.md).

## 1. A man of blocks

![A figure of coloured blocks in the Custom Characters menu](images/making-block-test.jpg)

Before any work went into Hank, a figure of coloured blocks went into the game. It proved that a new character loads, stands at the right height and moves its joints the right way.

## 2. Hank on the game's skeleton

![Hank in four poses, from the front and from behind](images/making-poses.jpg)

SkelStudio's model was scaled to Jason's height, fitted to the game's skeleton and reduced for the game. Then it was bent into poses to find places where the mesh breaks.

## 3. The first moving tail

| | |
|---|---|
| ![Hank from behind, with a green line on the left tail and a red one on the right](images/making-tail-back.jpg) | ![Hank from the side, with a red box around the start of the tail](images/making-tail-side.jpg) |

The first builds with cloth froze or crashed the game. In this one a tail moved for the first time, but only one: green moves, red does not. The start of the tail, in the red box, was stiff too. After this both tails got a cloth of their own, fixed only inside the knot.

## 4. The coat

![Test pictures of Hank running, from behind and from the front](images/making-coat-running.jpg)

![Test pictures of Hank standing, sitting and crouching](images/making-coat-sitting.jpg)

The coat was tested outside the game first, running and sitting down. The tails are red and blue here to tell them apart. At first the legs showed through the coat even when he stood still, because one direction was stored the wrong way round. A small patch can still show for a moment in a long stride.

## 5. The glowing goggles

The first try made the lenses glow and everything else white. The game has two families of clothing materials that cannot share one model. With the body moved to the same family as the lenses, the colours came back.

![Hank on a street in the game, in his right colours and with glowing goggles](images/in-game-street.jpg)

## 6. Done

![Hank aims a shotgun at a police helicopter in the game](images/in-game-helicopter.jpg)
