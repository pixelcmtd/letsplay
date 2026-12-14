# letsplay

All scripts you could ever need postprocessing/editing/rendering Let's Plays.

## render.py

The one tool that takes a list of timestamps and renders them using `ffmpeg`.

## FLV to MP4

Copies video and converts audio to 16-bit PCM for Resolve on Linux.

```sh
python3 flv2mp4.py "path/to/source-dir" "path/to/dest-dir"
```

On Windows, use `py`. Add `--remove-source` to delete each FLV after its MP4 is
written.

### OBS 29+

1. Add [flv2mp4.py](flv2mp4.py) under **Tools → Scripts** and set **MP4
   folder**. Set **FFmpeg executable** if OBS can't find it.
2. Disable OBS's automatic remux. The script remuxes the last FLV when recording
   stops and writes `flv2mp4.log` in the MP4 folder. Source removal is opt-in.

## Stream archive

1. Run `gh auth login` with an account that can push branches and open pull
   requests in `chrissxMedia/new.chrissx.de`. Use Python 3.9 or newer. On
   Windows, install the time zone database with `py -m pip install tzdata` for
   the Python version OBS uses.
2. Add [streams.py](streams.py) under **Tools → Scripts** in each OBS scene
   collection you stream with. Enable **Open a pull request**.
3. Select your YouTube broadcast in OBS or stream to Twitch. When streaming
   stops, the script opens a PR adding one row to `src/data/streams.csv`. Check
   **Tools → Scripts → Script Log** for the PR URL or errors.

The script uses OBS start and stop times in UTC. The archive ID uses the start
date in Europe/Berlin, with `_2`, `_3` and so on for additional streams that
day. It reads the selected YouTube broadcast ID from OBS. The livestream VOD
stays empty for Twitch and when OBS has no ID. Add HQ VODs manually.

Stream metadata stays in memory. You can switch scenes while streaming.
Reloading the script or switching scene collections loses the start time. If
GitHub submission fails, click **Retry failed pull requests** before reloading
the script or closing OBS.

## Resolve export

With the
[FFmpeg Encoder Plugin](https://github.com/EdvinNilsson/ffmpeg_encoder_plugin)
installed, import [resolve-svt-av1-flac.xml](resolve-svt-av1-flac.xml) via
**Deliver → Render Settings → ⋯ → Import Preset**.
