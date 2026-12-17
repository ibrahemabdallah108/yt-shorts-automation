import json
import subprocess
from pathlib import Path

WIDTH = 1080
HEIGHT = 1920
FPS = 30


def build_motion_filter(motion: str, duration_sec: float) -> str:
    frames = max(30, int(round(duration_sec * FPS)))
    base = f"scale={WIDTH * 2}:{HEIGHT * 2},zoompan="
    if motion == "zoom_out":
        expr_z = f"'1.22-0.22*(on/{frames})'"
        expr_x = "'iw/2-(iw/zoom/2)'"
        expr_y = "'ih/2-(ih/zoom/2)'"
    elif motion == "pan_right":
        expr_z = "'1.15'"
        expr_x = f"'(iw-iw/zoom)*(on/{frames})'"
        expr_y = "'ih/2-(ih/zoom/2)'"
    elif motion == "pan_left":
        expr_z = "'1.15'"
        expr_x = f"'(iw-iw/zoom)*(1-(on/{frames}))'"
        expr_y = "'ih/2-(ih/zoom/2)'"
    else:
        expr_z = f"'1.0+0.18*(on/{frames})'"
        expr_x = "'iw/2-(iw/zoom/2)'"
        expr_y = "'ih/2-(ih/zoom/2)'"

    return (
        f"{base}z={expr_z}:x={expr_x}:y={expr_y}:d={frames}:s={WIDTH}x{HEIGHT}:fps={FPS},"
        f"trim=duration={duration_sec:.3f},setpts=PTS-STARTPTS,format=yuv420p"
    )


def main() -> None:
    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    run_id = config.get("run_id", "video_001")

    out_dir = Path("runs") / run_id
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    timing = json.loads((out_dir / "timing.json").read_text(encoding="utf-8"))

    motion_map = {int(s["scene_id"]): s.get("camera_motion", "zoom_in") for s in storyboard.get("scenes", [])}
    clip_paths: list[Path] = []

    for item in timing.get("scenes", []):
        scene_id = int(item["scene_id"])
        duration = float(item["duration_sec"])
        img_path = out_dir / "assets" / f"scene_{scene_id:02d}.png"
        audio_path = Path(item["audio_file"])
        clip_out = clips_dir / f"clip_{scene_id:02d}.mp4"

        vf = build_motion_filter(motion_map.get(scene_id, "zoom_in"), duration)
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-loop",
                "1",
                "-i",
                str(img_path),
                "-i",
                str(audio_path),
                "-vf",
                vf,
                "-c:v",
                "libx264",
                "-pix_fmt",
                "yuv420p",
                "-c:a",
                "aac",
                "-b:a",
                "192k",
                "-shortest",
                str(clip_out),
            ],
            check=True,
        )
        clip_paths.append(clip_out)

    concat_file = clips_dir / "clips_concat.txt"
    concat_file.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in clip_paths) + "\n",
        encoding="utf-8",
    )

    final_video = out_dir / "final_video.mp4"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_file),
            "-c",
            "copy",
            str(final_video),
        ],
        check=True,
    )
    print(f"Assembled final Shorts video at {final_video}")
    print(f"Separate subtitles file available at {out_dir / 'subtitles.srt'}")


if __name__ == "__main__":
    main()
