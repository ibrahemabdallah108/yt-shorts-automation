import json
import subprocess
from pathlib import Path

WIDTH = 1080
HEIGHT = 1920
FPS = 30


def split_duration(duration_sec: float, max_subcut_sec: float) -> list[float]:
    total = max(0.5, float(duration_sec))
    max_cut = max(1.2, float(max_subcut_sec))
    if total <= max_cut + 0.4:
        return [round(total, 3)]

    parts: list[float] = []
    remaining = total
    while remaining > max_cut + 0.35:
        parts.append(round(max_cut, 3))
        remaining = round(remaining - max_cut, 3)
    if remaining >= 0.4:
        parts.append(round(remaining, 3))
    elif parts:
        parts[-1] = round(parts[-1] + remaining, 3)
    return parts


def build_motion_filter(motion: str, duration_sec: float, cut_idx: int) -> str:
    d = max(0.4, float(duration_sec))
    if motion == "zoom_out" or cut_idx % 3 == 0:
        up_w, up_h = int(WIDTH * 1.12), int(HEIGHT * 1.12)
    else:
        up_w, up_h = int(WIDTH * 1.24), int(HEIGHT * 1.24)

    max_x = max(0, up_w - WIDTH)
    max_y = max(0, up_h - HEIGHT)

    if max_x == 0 and max_y == 0:
        return f"fps={FPS},trim=duration={d:.3f},setpts=PTS-STARTPTS,format=yuv420p"

    if motion == "pan_right":
        x_expr = f"max(0,min({max_x},{max_x}*(t/{d})))"
        y_expr = f"max(0,min({max_y},{max_y}*0.45+sin(t*4.0)*{min(24, max_y//2)}))"
    elif motion == "pan_left":
        x_expr = f"max(0,min({max_x},{max_x}*(1-(t/{d}))))"
        y_expr = f"max(0,min({max_y},{max_y}*0.45+cos(t*4.0)*{min(24, max_y//2)}))"
    elif motion == "zoom_out":
        x_expr = f"max(0,min({max_x},{max_x}*0.5+cos(t*3.5)*{min(28, max_x//2)}))"
        y_expr = f"max(0,min({max_y},{max_y}*0.35+sin(t*3.2)*{min(24, max_y//2)}))"
    else:
        x_expr = f"max(0,min({max_x},{max_x}*0.5+sin(t*4.0)*{min(28, max_x//2)}))"
        y_expr = f"max(0,min({max_y},{max_y}*0.45+cos(t*3.6)*{min(24, max_y//2)}))"

    return (
        f"scale={up_w}:{up_h}:flags=lanczos,fps={FPS},"
        f"crop={WIDTH}:{HEIGHT}:x='{x_expr}':y='{y_expr}',"
        f"trim=duration={d:.3f},setpts=PTS-STARTPTS,format=yuv420p"
    )


def extract_audio_slice(src_audio: Path, start_sec: float, dur_sec: float, dst_audio: Path) -> None:
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-ss",
            f"{start_sec:.3f}",
            "-t",
            f"{dur_sec:.3f}",
            "-i",
            str(src_audio),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(dst_audio),
        ],
        check=True,
    )


def main() -> None:
    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    style_name = config.get("style_profile", "fantasy_parable")
    style_path = Path("config/styles") / f"{style_name}.json"
    style_cfg = json.loads(style_path.read_text(encoding="utf-8")) if style_path.exists() else {}
    max_subcut_sec = float(style_cfg.get("max_subcut_sec", 2.4))

    run_id = config.get("run_id", "video_001")
    out_dir = Path("runs") / run_id
    clips_dir = out_dir / "clips"
    clips_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    timing = json.loads((out_dir / "timing.json").read_text(encoding="utf-8"))

    motion_map = {int(s["scene_id"]): s.get("camera_motion", "zoom_in") for s in storyboard.get("scenes", [])}
    motions_cycle = ["zoom_in", "pan_right", "zoom_out", "pan_left"]
    clip_paths: list[Path] = []
    global_cut_idx = 1

    for idx, item in enumerate(timing.get("scenes", [])):
        scene_id = int(item["scene_id"])
        scene_duration = float(item["duration_sec"])
        scene_audio_path = Path(item["audio_file"])
        img_path = out_dir / "assets" / f"scene_{scene_id:02d}.png"

        base_motion = motion_map.get(scene_id) or motions_cycle[idx % len(motions_cycle)]
        sub_durations = split_duration(scene_duration, max_subcut_sec)
        cursor_sec = 0.0

        for sub_i, sub_dur in enumerate(sub_durations):
            cut_motion = motions_cycle[(idx + sub_i) % len(motions_cycle)] if len(sub_durations) > 1 else base_motion
            sub_audio = clips_dir / f"cut_audio_{global_cut_idx:02d}.mp3"
            extract_audio_slice(scene_audio_path, cursor_sec, sub_dur, sub_audio)

            clip_out = clips_dir / f"clip_{global_cut_idx:02d}.mp4"
            vf = build_motion_filter(cut_motion, sub_dur, global_cut_idx)
            subprocess.run(
                [
                    "ffmpeg",
                    "-y",
                    "-loop",
                    "1",
                    "-i",
                    str(img_path),
                    "-i",
                    str(sub_audio),
                    "-vf",
                    vf,
                    "-c:v",
                    "libx264",
                    "-preset",
                    "medium",
                    "-crf",
                    "19",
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
            cursor_sec = round(cursor_sec + sub_dur, 3)
            global_cut_idx += 1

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
    print(f"Assembled final Shorts video ({style_name}) with {len(clip_paths)} cuts at {final_video}")
    print(f"Separate subtitles file available at {out_dir / 'subtitles.srt'}")


if __name__ == "__main__":
    main()
