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

## Resolve export

With the
[FFmpeg Encoder Plugin](https://github.com/EdvinNilsson/ffmpeg_encoder_plugin)
installed, import [resolve-svt-av1-flac.xml](resolve-svt-av1-flac.xml) via
**Deliver → Render Settings → ⋯ → Import Preset**.
