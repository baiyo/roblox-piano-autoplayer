# Roblox Piano Autoplayer

Give it a sheet music PDF and it plays the song on a Roblox piano by pressing the piano keys for you. Windows only.

## Set up

1. Install [Python](https://www.python.org/downloads/) 3.10 or newer.
2. Double-click `play.bat`. The first run takes a minute to set itself up.

## Play a song

1. Drop your sheet music PDFs into the `songs` folder. MusicXML files from MuseScore and similar apps work too.
2. Double-click `play.bat` and pick a song.
3. Press **Play**, then click the Roblox piano.

| Key | What it does |
| --- | --- |
| F6 | Play or pause |
| F7 | Back to the start |
| F8 | Close the song |
| Page Up, Page Down | Transpose up or down, even while playing |

It only presses keys while Roblox is the active window. If you click away, it pauses.

The line above the **Play** button always says what to do next. You can press **Play** while a sheet is still being read, and it gets ready to play as soon as it can.

- **Speed** plays faster or slower and keeps your place in the song. Hold **−** or **+** to change it quickly.
- The bars above the time show how high and low the notes go through the song. Click them to jump to that part.
- The small piano lights up the keys it is pressing.
- Double-click a song, or pick it with the arrow keys and press Enter, to play it.
- If the sheet had unclear parts, **things to check in this sheet** lists them.

## Transpose and loudness

It clicks the arrows next to **Transpose** and **Volume** on the piano. Crescendos and loud or soft marks in the sheet move the volume up and down.

- Before you start the player, set the piano to transpose 0. The player counts its own clicks from there.
- Each time you press play, it turns the volume right down and back up, so it knows where the volume is. It never plays below 40%.
- With **Loudness** in **Piano settings** set to **Velocity keys** or **Off**, set the volume to 100% yourself before you start the player.
- Keep the player window off the piano's arrows, or it clicks itself.
- If it clicks the wrong place, open **Piano settings**, press **Set button spots** and follow the steps above the **Play** button.
- If your piano uses the arrow keys instead, open **Piano settings** and set **Piano buttons** to **Arrow keys**.
- **Velocity keys** suits pianos where Alt plus a key sets how hard notes are hit. On other pianos it can play wrong notes.

Turn the piano's own **Sustain** off to hear held and short notes properly.

## Which pianos work

It uses the 88-key layout, where underlined keys are Ctrl and capitals and symbols are Shift. The middle 61 keys, from `1` to `m`, are the same on ordinary Roblox pianos. Songs that go very low or very high need the 88-key piano.

Some games don't allow autoplayers, so follow the rules of the game you're in.

## Which symbols it reads

It reads the signs that change how a piano part sounds: notes and rests from a longa to a 256th, clefs (also with a small 8 or 15), key and time signatures, accidentals, ties, slurs, tuplets, grace notes, trills, mordents, turns, tremolos, slides, rolled chords, staccato, accents, breaths, fermatas, dynamics from *pppp* to *ffff*, hairpins, pedal marks, *una corda*, octave lines, repeats, D.C., D.S. and coda jumps, bar-repeat signs and long rests.

- A small note **with a stroke** through its stem is played quickly just before the beat. One small note **without a stroke** is played on the beat and takes half of the next note.
- Quarter tones have no key on a piano, so the closest key is played and the player warns you.
- Notes with a cross for a head, and staves with a percussion clef, have no pitch and stay silent.
- Signs for other instruments, such as bowing marks, harmonics and guitar tablature, are skipped. So are fingerings and the middle pedal.
- A slash that repeats a single beat is skipped, because it looks the same as a slash for "play any chord".

## If something goes wrong

**Black keys play as white keys.** Roblox is missing the Shift press. From a terminal in this folder, give it more time:

```
.venv\Scripts\python -m roblox_piano play "songs\My Song.pdf" --modifier-gap 25
```

**A scan or photo takes a while.** PDFs exported from music software such as MuseScore or Flat open straight away. PDFs that hold pictures of the pages need the picture reader, [homr](https://github.com/liebharc/homr):

- The first picture sets it up for you. That needs the internet and a few minutes, and it stays inside the `.venv` folder.
- Reading takes about a minute per page. You can play other songs while you wait.
- Finished songs are kept in `.song_cache`, so they open straight away next time. Delete that folder to read them again.

**A scanned song plays at the wrong speed.** It uses the tempo printed above the first bar, such as ♩ = 125. If it can't read one, it plays at 120 BPM, or 60 when the song has a lot of very short notes, and tells you. Fix it with **Speed**.

**Some notes are wrong.** Reading sheet music is not perfect, and busy scores are harder. A warning names the bars that didn't add up.

## Commands

Run these with `.venv\Scripts\python -m roblox_piano`:

| Command | What it does |
| --- | --- |
| `play song.pdf --speed 0.8 --transpose 2` | Play a sheet |
| `play song.pdf --dry-run` | List the key presses without sending them |
| `keys song.pdf` | Print the song as piano keys |
| `convert song.pdf -o song.json --midi song.mid` | Save an editable song and a MIDI file to listen to |

## Credits

The PDF reader recognises symbols using shapes measured from the Bravura, Leland, Finale Maestro, Edwin, Emmentaler and Liberation Serif fonts. Their licences are in `licenses`.

## License

The original project code is licensed under PerryLink AGPLNC-1.0.
See [LICENSE](LICENSE) for the terms and [NOTICE](NOTICE) for attribution.

PyMuPDF is a separately installed dependency under its [own licensing terms](https://pymupdf.io/licensing).
Third-party font notices are in [licenses](licenses/).
