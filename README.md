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

Use the speed slider to play faster or slower. Click the timeline to jump to another part of the song.

## Transpose and loudness

It clicks the arrows next to **Transpose** and **Volume** on the piano. Crescendos and loud or soft marks in the sheet move the volume up and down.

- Before you start the player, set the piano to transpose 0 and volume 100%. The player counts its own clicks from there.
- Keep the player window off the piano's arrows, or it clicks itself.
- If it clicks the wrong place, press **Set spots**, then follow the steps at the bottom of the window.
- If your piano uses the arrow keys instead, change **Press piano buttons with** to **Arrow keys**.
- **Velocity keys** suits pianos where Alt plus a key sets how hard notes are hit. On other pianos it can play wrong notes.

Turn the piano's own **Sustain** off to hear held and short notes properly.

## Which pianos work

It uses the 88-key layout, where underlined keys are Ctrl and capitals and symbols are Shift. The middle 61 keys, from `1` to `m`, are the same on ordinary Roblox pianos. Songs that go very low or very high need the 88-key piano.

Some games don't allow autoplayers, so follow the rules of the game you're in.

## If something goes wrong

**Black keys play as white keys.** Roblox is missing the Shift press. From a terminal in this folder, give it more time:

```
.venv\Scripts\python -m roblox_piano play "songs\My Song.pdf" --modifier-gap 25
```

**It says the PDF is a scan or a photo.** PDFs exported from music software such as MuseScore or Flat work straight away. Scans need a free add-on called homr and Python 3.11 or newer:

```
.venv\Scripts\python -m pip install "homr[cpu]"
```

The first scan also downloads about 100 MB of extra files.

**A scanned song plays at the wrong speed.** Tempo can't be read from scans, so they play at 120 BPM. Fix it with the speed slider.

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

The PDF reader recognises symbols using shapes measured from the Bravura, Leland, Edwin, Emmentaler and Liberation Serif fonts. Their licences are in `licenses`.
