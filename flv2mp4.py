#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import shutil
import subprocess
import sys


def remux(source, destination, ffmpeg, remove_source):
    output = destination / source.with_suffix(".mp4").name
    if os.path.lexists(output):
        print(f"Skip {output}: already exists")
        return

    before = source.stat()
    work = output.with_name(f".{output.name}.part")
    work.mkdir()
    temporary = work / "recording.mp4"
    try:
        subprocess.run([
            ffmpeg, "-nostdin", "-hide_banner", "-loglevel", "error", "-xerror",
            "-abort_on", "empty_output+empty_output_stream",
            "-i", str(source), "-map", "0:v", "-map", "0:a?",
            "-c:v", "copy", "-c:a", "pcm_s16le", "-movflags", "+faststart", str(temporary),
        ], check=True)
        after = source.stat()
        if (before.st_size, before.st_mtime_ns, before.st_ino) != (
            after.st_size, after.st_mtime_ns, after.st_ino
        ):
            raise OSError(f"Recording changed during remux: {source}")
        if not temporary.stat().st_size:
            raise OSError(f"FFmpeg produced an empty file: {temporary}")
        if os.path.lexists(output):
            print(f"Skip {output}: already exists")
            return
        temporary.rename(output)
        print(f"{source} -> {output}", flush=True)
        if remove_source:
            source.unlink()
    finally:
        temporary.unlink(missing_ok=True)
        work.rmdir()


def main():
    parser = argparse.ArgumentParser(description="Remux finished FLV recordings to MP4.")
    parser.add_argument("source", type=Path, help="directory containing FLV recordings")
    parser.add_argument("destination", type=Path, help="existing output directory")
    parser.add_argument("--ffmpeg", default="ffmpeg", help="FFmpeg executable")
    parser.add_argument("--remove-source", action="store_true", help="remove each FLV after writing its MP4")
    parser.add_argument("--recording", type=Path, help=argparse.SUPPRESS)
    args = parser.parse_args()

    source = args.source.expanduser().resolve()
    if not source.is_dir():
        parser.error(f"Source directory is unavailable: {source}")
    destination = args.destination.expanduser().resolve()
    if not destination.is_dir():
        parser.error(f"Destination directory is unavailable: {destination}")
    ffmpeg = shutil.which(str(Path(args.ffmpeg).expanduser()))
    if ffmpeg is None:
        parser.error(f"FFmpeg executable is unavailable: {args.ffmpeg}")

    if args.recording is not None:
        recording = source / args.recording
        if args.recording.parent != Path(".") or recording.suffix.lower() != ".flv" or not recording.is_file():
            parser.error(f"Expected an FLV filename in {source}: {args.recording}")
        recordings = [recording]
    else:
        try:
            recordings = sorted(
                file for file in source.iterdir() if file.suffix.lower() == ".flv" and file.is_file()
            )
        except OSError as error:
            parser.error(str(error))

    failed = False
    for recording in recordings:
        try:
            remux(recording, destination, ffmpeg, args.remove_source)
        except (OSError, subprocess.CalledProcessError) as error:
            print(f"{recording}: {error}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
else:
    import obspython as obs

    def script_description():
        return "Remux each finished FLV to MP4 on another drive."

    def script_properties():
        properties = obs.obs_properties_create()
        obs.obs_properties_add_path(properties, "destination", "MP4 folder", obs.OBS_PATH_DIRECTORY, "", "")
        obs.obs_properties_add_path(properties, "ffmpeg", "FFmpeg executable (optional)", obs.OBS_PATH_FILE, "", "")
        obs.obs_properties_add_bool(properties, "remove_source", "Remove FLV after a successful remux")
        return properties

    def script_update(settings):
        global obs_destination, obs_ffmpeg, obs_remove_source
        obs_destination = obs.obs_data_get_string(settings, "destination")
        obs_ffmpeg = obs.obs_data_get_string(settings, "ffmpeg")
        obs_remove_source = obs.obs_data_get_bool(settings, "remove_source")

    def script_load(settings):
        script_update(settings)
        obs.obs_frontend_add_event_callback(recording_stopped)

    def recording_stopped(event):
        if event != obs.OBS_FRONTEND_EVENT_RECORDING_STOPPED or not obs_destination:
            return
        recording = obs.obs_frontend_get_last_recording()
        if not recording:
            return
        recording = Path(recording)
        if recording.suffix.lower() != ".flv":
            return

        python = Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python3")
        destination = Path(obs_destination)
        command = [
            str(python), str(Path(__file__).resolve()), str(recording.parent), str(destination),
            f"--recording={recording.name}",
        ]
        if obs_ffmpeg:
            command.extend(["--ffmpeg", obs_ffmpeg])
        if obs_remove_source:
            command.append("--remove-source")
        try:
            with (destination / "flv2mp4.log").open("ab") as log:
                subprocess.Popen(
                    command, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
        except OSError as error:
            obs.script_log(obs.LOG_ERROR, f"Could not start FLV remux: {error}")
