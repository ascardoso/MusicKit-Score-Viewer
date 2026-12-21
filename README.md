# MusicKit Score Viewer

Shows, plays and edits the scores of the NeXT MusicKit. 15 of its example scores are included.

**[Open it in your browser](https://ascardoso.github.io/MusicKit-Score-Viewer/)** to look and listen. To do that offline, download the whole folder and double-click `index.html`. The other MusicKit programs are listed in [the MusicKit](https://github.com/ascardoso/MusicKit#try-it-in-your-browser).

## Opening and editing scores

To open your own `.score` files, or to change scores, run the viewer on a Mac with macOS 11 or later:

```sh
git clone https://github.com/ascardoso/MusicKit-Score-Viewer.git
cd MusicKit-Score-Viewer
python3 tools/editor.py
```

Then open http://localhost:8766/ in your browser. Control-C in the terminal stops it. It answers your own computer only.

**What you need.** Only Python 3, which comes with Apple's command line tools. If the Mac doesn't have them, it offers to install them the first time you run `python3`, or you can run `xcode-select --install`.

**What the engine is for.** A `.score` file is like sheet music: it lists notes and instrument settings, but holds no sound. The MusicKit is the synthesizer that performs it. The program `engine/scoredump` is the MusicKit, built for Apple silicon and Intel Macs, so you don't need to install it. The example scores were performed beforehand, which is why they play without it.

**If macOS blocks the engine.** This can happen if you downloaded the folder with a browser, because macOS stops downloaded programs that Apple hasn't checked, and checking needs a paid developer account. A copy made with `git clone` normally isn't affected. To allow the engine, open System Settings > Privacy & Security, find the message about “scoredump” and click **Allow Anyway**. Then try again.

## Using it

- **Timeline**: notes over time, one colour for each part. Click a note for its details, or an empty place to play from there. Scroll to zoom, drag to move. The space bar plays and pauses. **Loop** (or the L key) starts the score again when it ends. The slider slows the music down or speeds it up, at the same pitch; click the number to go back to normal.
- **Parts**: click a part on the left to highlight its notes and dim the others, and **All parts** (or Esc) to bring them all back. You always hear them all.
- **Blocks**: parts, instruments and output, connected. They light up as they sound.
- **Table**: the selected part's notes as text.

The lower panel shows how the selected part's instrument is wired from unit generators.

To make new waveforms for a score, use [MusicKit WaveEdit](https://github.com/ascardoso/MusicKit-WaveEdit). It writes a line to copy into a scorefile, or a short test score to open here.

## Editing

Click **Edit**.

- Drag a note to move it, or its right end to change its length. Arrow keys move it too.
- Double-click an empty place to add a note like its neighbours. **Delete** removes the selection.
- Shift-click selects several notes, and ⌘A the whole part.
- The lower left panel changes the note's pitch, loudness, envelopes and other settings.
- The bar changes the tempo, and the selected part's instrument and number of voices.
- **Play** has the MusicKit play the changed score. This takes a second or two.
- **Save** writes a `.score` file that any MusicKit can play, unless it uses an instrument you made (see below). **Open…** reads one, yours or anyone's.

Scorefiles can contain variables, sums, loops and comments. An edited score is saved in plain form instead: one line for each note, with the opening comment kept. A score you opened in the richer form is therefore never saved over without asking where.

Some notes have no length of their own, because they are held until the next note in their line. Such a note can only move as far as its neighbours.

`python3 tools/test_editor.py` makes random changes to every example and checks each one.

## Making instruments

Choose a part that plays `Fm1i` or `Wave1i` and click **Edit instrument**. You get a copy to change; the original stays as it is.

- Drag from the circle on a block's right to an input of another block to connect them. Drag a wire off its input to remove it.
- **Add a block** offers oscillators, noise, filters, envelopes, slow waves for vibrato, and ways to add, multiply and fade signals.
- Click a block for its settings. A setting can be a fixed number, or follow the note: `m1Ratio` in a score, for example, can set an oscillator's pitch ratio.
- **Try a note** plays one note of the part. The panel on the right says what is silent, not connected or in a loop.
- **Use it** gives the instrument to the part, and adds it to the **Instrument** list for other parts and scores.

A saved score carries its instruments in a comment at its end, so it plays anywhere in this viewer. Other MusicKit programs don't know those instruments, so there you would have to choose one of theirs. Your list of instruments is kept by your browser, on this computer.

Only `Fm1i` and `Wave1i` can be copied so far. `python3 tools/test_instruments.py` checks that unchanged copies sound exactly like the originals.

## Where the data comes from

The MusicKit itself performed each score; `tools/build.py` recorded the notes, the sound and the actual connections. The names and descriptions of the blocks were written for this viewer. You only need `tools/build.py` to make the data or the engine again, and that takes [the MusicKit’s source](https://github.com/ascardoso/MusicKit); its first lines say how.

## Credits and licence

- **The viewer** is under the [MIT licence](LICENSE).
- **The engine** (`engine/scoredump`) is not. It is the [MusicKit](https://github.com/leighsmith/MusicKit), made at NeXT and Stanford University's CCRMA by David A. Jaffe, Julius O. Smith and others, and continued by Leigh M. Smith, Stephen Brandon and the MusicKit Project. Gregory Casamento brought it to current macOS, and [this version](https://github.com/ascardoso/MusicKit), whose source the engine was built from, brought its original instruments back. It is free to use in other applications if its authors stay credited. The notices and full terms are in [engine/LICENSE.txt](engine/LICENSE.txt); keep that file with the engine.
- **The scores** are not under the MIT licence either. They are from the MusicKit's examples and belong to their authors. Only those whose files say “Feel free to copy and modify” are included. The same goes for `data` and `audio`, which were made from the `scores`.
