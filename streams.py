#!/usr/bin/env python3
from base64 import b64decode
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys


repo = "chrissxMedia/new.chrissx.de"
csv_path = "src/data/streams.csv"


def github(endpoint, **data):
    command = ["gh", "api", "--hostname", "github.com", f"repos/{repo}/{endpoint}"]
    if data:
        command.extend(["--method", "POST", "--input", "-"])
    result = subprocess.run(
        command, input=json.dumps(data).encode() if data else None,
        capture_output=True, check=True, timeout=60,
    )
    return json.loads(result.stdout)


def read_csv(sha):
    file = github(f"contents/{csv_path}?ref={sha}")
    text = b64decode(file["content"]).decode()
    header, *lines = text.splitlines()
    rows = [line.split(",") for line in lines]
    if header.rstrip() != "id (filename),started,ended,length,hq vod,livestream vod (with chat)" or any(
        len(row) != 6 or not re.fullmatch(r"\d{4}_\d{2}_\d{2}(?:_[1-9]\d*)?", row[0]) for row in rows
    ):
        raise ValueError(f"Unexpected format in {csv_path}")
    return header, rows


def create_branch(base, branch, title, content):
    tree = github("git/trees", base_tree=base["commit"]["tree"]["sha"], tree=[
        {"path": csv_path, "mode": "100644", "type": "blob", "content": content},
    ])
    commit = github("git/commits", tree=tree["sha"], parents=[base["sha"]], message=title)
    github("git/refs", ref=f"refs/heads/{branch}", sha=commit["sha"])


def open_pr(stream):
    from zoneinfo import ZoneInfo

    platform = stream["platform"]
    video = stream["youtube_id"]
    if platform not in ("youtube", "twitch") or (video and not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video)):
        raise ValueError("Invalid platform or video ID")
    started = datetime.strptime(stream["started"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    ended = datetime.strptime(stream["ended"], "%Y-%m-%dT%H:%M:%S.%fZ").replace(tzinfo=timezone.utc)
    if ended < started:
        raise ValueError("Stream ended before it started")
    hours, seconds = divmod(int((ended - started).total_seconds()), 3600)
    length = f"{hours:02}:{seconds // 60:02}:{seconds % 60:02}"
    fields = [stream["started"], stream["ended"], length, "", video]
    day = started.astimezone(ZoneInfo("Europe/Berlin")).strftime("%Y_%m_%d")
    prefix = f"auto/streams/{day}/"
    branch = prefix + (video or f"{platform}-{started:%Y%m%dT%H%M%S%f}")

    pulls = github(f"pulls?state=all&head=chrissxMedia:{branch}")
    if pulls:
        return pulls[0]["html_url"]

    base = github("commits/master")
    header, rows = read_csv(base["sha"])
    for row in rows:
        if row[1] == stream["started"] or (video and video in row[5].split(";")):
            return f"Already archived as {row[0]}"

    reserved = {row[0] for row in rows}
    archive_id = None
    for ref in github(f"git/matching-refs/heads/{prefix}"):
        _, proposed = read_csv(ref["object"]["sha"])
        reserved.update(row[0] for row in proposed)
        if ref["ref"] == f"refs/heads/{branch}":
            matches = [row[0] for row in proposed if row[1:] == fields]
            if len(matches) != 1:
                raise ValueError(f"Unexpected stream data on {branch}")
            archive_id = matches[0]

    if not archive_id:
        numbers = [
            1 if value == day else int(value.rsplit("_", 1)[1])
            for value in reserved if value[:10] == day
        ]
        archive_id = f"{day}_{max(numbers) + 1}" if numbers else day
        index = next((i for i, row in enumerate(rows) if row[0][:10] > day), len(rows))
        rows.insert(index, [archive_id, *fields])
        content = header + "\n" + "".join(",".join(row) + "\n" for row in rows)
        create_branch(base, branch, f"Add stream {archive_id}", content)

    source = "YouTube" if platform == "youtube" else "Twitch"
    body = f"{source} stream from {stream['started']} to {stream['ended']} according to OBS."
    return github("pulls", base="master", head=branch, title=f"Add stream {archive_id}", body=body)["html_url"]


if __name__ == "__main__":
    try:
        print(open_pr(json.load(sys.stdin)))
    except subprocess.CalledProcessError as error:
        sys.exit(error.stderr.decode(errors="replace").strip()[:1000] or str(error))
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as error:
        sys.exit(str(error))
else:
    import obspython as obs

    active = None
    process = None
    pending = []
    failed = []

    def script_description():
        return "Open pull requests for YouTube and Twitch streams using GitHub CLI."

    def script_properties():
        properties = obs.obs_properties_create()
        obs.obs_properties_add_bool(properties, "open_prs", f"Open a pull request in {repo} when streaming stops")
        obs.obs_properties_add_button(properties, "retry", "Retry failed pull requests", retry)
        return properties

    def script_update(settings):
        global send_streams
        send_streams = obs.obs_data_get_bool(settings, "open_prs")

    def script_load(settings):
        script_update(settings)
        obs.obs_frontend_add_event_callback(stream_event)

    def start_import():
        global process
        if process is not None:
            return
        python = Path(sys.base_prefix) / ("python.exe" if os.name == "nt" else "bin/python3")
        while pending:
            try:
                process = subprocess.Popen(
                    [str(python), str(Path(__file__).resolve())],
                    stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
                )
                with process.stdin:
                    process.stdin.write(json.dumps(pending[0]).encode())
                obs.timer_add(check_import, 500)
                return
            except OSError as error:
                process = None
                failed.append(pending.pop(0))
                obs.script_log(obs.LOG_ERROR, f"Could not start stream import: {error}")

    def check_import():
        global process
        if process.poll() is None:
            return
        obs.remove_current_callback()
        stream = pending.pop(0)
        with process.stdout:
            message = process.stdout.read().decode(errors="replace").strip()
        if process.returncode:
            failed.append(stream)
            obs.script_log(obs.LOG_ERROR, f"Could not import stream {stream['started']}: {message}")
        else:
            obs.script_log(obs.LOG_INFO, message)
        process = None
        start_import()

    def retry(properties, prop):
        pending.extend(failed)
        failed.clear()
        start_import()
        return False

    def stream_info():
        service = obs.obs_frontend_get_streaming_service()
        if not service:
            return None
        settings = obs.obs_service_get_settings(service)
        try:
            name = obs.obs_data_get_string(settings, "service")
            if name == "Twitch":
                return {"platform": "twitch", "youtube_id": ""}
            if name.startswith("YouTube"):
                video = obs.obs_data_get_string(settings, "broadcast_id")
                if not re.fullmatch(r"[a-zA-Z0-9_-]{11}", video):
                    obs.script_log(obs.LOG_WARNING, "No YouTube broadcast ID. Add the VOD manually.")
                    video = ""
                return {"platform": "youtube", "youtube_id": video}
        finally:
            obs.obs_data_release(settings)

    def stream_event(event):
        global active
        if event == obs.OBS_FRONTEND_EVENT_STREAMING_STARTED and active is None:
            active = stream_info()
            if active:
                active["started"] = timestamp()
        elif event == obs.OBS_FRONTEND_EVENT_STREAMING_STOPPED and active:
            stream = active
            active = None
            if send_streams:
                stream["ended"] = timestamp()
                pending.append(stream)
                start_import()

    def timestamp():
        return datetime.now(timezone.utc).isoformat(timespec="milliseconds").replace("+00:00", "Z")
