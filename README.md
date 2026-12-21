# MusicKit Score Viewer

Shows, plays and edits the scores of the NeXT MusicKit. Its 28 example scores are included.

To look and listen, download the whole folder and double-click `index.html`. There is nothing to install, and it works offline.

To edit too, you need a Mac with Apple's command line tools and the [MusicKit revival](https://github.com/ascardoso/MusicKit). Get and build it once:

```sh
git clone https://github.com/ascardoso/MusicKit.git MusicKit-Revival
make -C MusicKit-Revival/MusicKit -f native.mk
```

With `MusicKit-Revival` beside this folder, run this here and open http://localhost:8766/:

```sh
python3 tools/editor.py
```

If the MusicKit is elsewhere, add the folder that holds its `native.mk` to the command. The helper answers this computer only.

- **Timeline**: notes over time, one colour for each part. Click a note for its details, or an empty place to play from there. Scroll to zoom, drag to move. The space bar plays and pauses. The slider beside **Play** slows the music down or speeds it up, at the same pitch; click the number to go back to normal.
- **Blocks**: parts, instruments and output, connected. They light up as they sound.
- **Table**: the selected part's notes as text.

The lower panel shows how the selected part's instrument is wired from unit generators.

## Editing

Click **Edit**.

- Drag a note to move it, or its right end to change its length. Arrow keys move it too.
- Double-click an empty place to add a note like its neighbours. **Delete** removes the selection.
- Shift-click selects several notes, and ⌘A the whole part.
- The lower left panel changes the note's pitch, loudness, envelopes and other settings.
- The bar changes the tempo, and the selected part's instrument and number of voices.
- **Play** has the MusicKit play the changed score. This takes a second or two.
- **Save** writes a `.score` file that any MusicKit can play. **Open…** reads one, yours or anyone's.

Scorefiles can contain variables, sums, loops and comments. An edited score is saved in plain form instead: one line for each note, with the opening comment kept. A score you opened in the richer form is therefore never saved over without asking where.

Some notes have no length of their own, because they are held until the next note in their line. Such a note can only move as far as its neighbours.

`python3 tools/test_editor.py <MusicKit folder>` makes random changes to every example and checks each one.

## Where the data comes from

The MusicKit itself performed each score; `tools/build.py` recorded the notes, the sound and the actual connections. The names and descriptions of the blocks were written for this viewer. To rebuild, with the [MusicKit revival](https://github.com/ascardoso/MusicKit) built:

```sh
python3 tools/build.py <MusicKit folder, which holds native.mk> [score names]
```

## Licence

The viewer is under the [MIT licence](LICENSE). The scores are not: they are from the MusicKit's examples and belong to their authors, who are named in each score's description where the file gives them. The same goes for `data` and `audio`, which were made from the scores.
