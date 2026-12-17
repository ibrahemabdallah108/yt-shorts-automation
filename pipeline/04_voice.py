import asyncio
import json
import re
import subprocess
from pathlib import Path
import edge_tts

PRONUNCIATION_FIXES: dict[str, str] = {
    "دوبامين": "دُبامين",
    "سوشيال ميديا": "سوشيال ميديا",
    "يوتيوب": "يوتيوب",
    "تيك توك": "تيك توك",
    "أونلاين": "أونلاين",
    "بزنس": "بِزنس",
    "كوتش": "كوتش",
    "موتيفيشن": "موتيفيشن",
}


def normalize_egyptian_text(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"[^\w\s\u0600-\u06FF،.؟!؛:-]", "", cleaned)
    for wrong, fixed in PRONUNCIATION_FIXES.items():
        cleaned = cleaned.replace(wrong, fixed)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def get_audio_duration_sec(mp3_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(mp3_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(0.5, float(result.stdout.strip()))


async def synthesize_scene(text: str, voice: str, mp3_path: Path, srt_path: Path) -> None:
    communicate = edge_tts.Communicate(text=text, voice=voice, rate="+0%")
    submaker = edge_tts.SubMaker()

    with mp3_path.open("wb") as audio_file:
        async for chunk in communicate.stream():
            if chunk["type"] == "audio":
                audio_file.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)

    srt_content = submaker.get_srt()
    srt_path.write_text(srt_content, encoding="utf-8")


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours = total_ms // 3_600_000
    rem = total_ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


def shift_and_merge_srt(scene_srt_entries: list[tuple[Path, float]], merged_srt_path: Path) -> None:
    index = 1
    blocks: list[str] = []

    for srt_file, offset_sec in scene_srt_entries:
        if not srt_file.exists():
            continue
        content = srt_file.read_text(encoding="utf-8").strip()
        if not content:
            continue

        raw_blocks = re.split(r"\n\s*\n", content)
        for block in raw_blocks:
            lines = [line.strip() for line in block.splitlines() if line.strip()]
            if len(lines) < 2:
                continue
            time_line_idx = 1 if "-->" in lines[1] else 0
            if "-->" not in lines[time_line_idx]:
                continue
            start_str, end_str = [part.strip().split()[0] for part in lines[time_line_idx].split("-->")]

            def to_sec(ts: str) -> float:
                h, m, rest = ts.replace(",", ".").split(":")
                return int(h) * 3600 + int(m) * 60 + float(rest)

            new_start = format_srt_timestamp(to_sec(start_str) + offset_sec)
            new_end = format_srt_timestamp(to_sec(end_str) + offset_sec)
            caption_text = " ".join(lines[time_line_idx + 1 :]).strip()
            if caption_text:
                blocks.append(f"{index}\n{new_start} --> {new_end}\n{caption_text}")
                index += 1

    merged_srt_path.write_text("\n\n".join(blocks) + ("\n" if blocks else ""), encoding="utf-8")


async def run_voice_pipeline() -> None:
    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    run_id = config.get("run_id", "video_001")
    voice = config.get("egyptian_voice", "ar-EG-SalmaNeural")

    out_dir = Path("runs") / run_id
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    scenes = storyboard.get("scenes", [])
    if not scenes:
        raise ValueError("No scenes found in storyboard.json")

    timing_scenes: list[dict] = []
    srt_entries: list[tuple[Path, float]] = []
    current_offset = 0.0
    concat_list_path = audio_dir / "concat_list.txt"
    concat_lines: list[str] = []

    for scene in scenes:
        scene_id = int(scene["scene_id"])
        spoken_text = normalize_egyptian_text(scene["narration"])

        scene_mp3 = audio_dir / f"scene_{scene_id:02d}.mp3"
        scene_srt = audio_dir / f"scene_{scene_id:02d}.srt"

        await synthesize_scene(spoken_text, voice, scene_mp3, scene_srt)
        actual_duration = get_audio_duration_sec(scene_mp3)

        timing_scenes.append(
            {
                "scene_id": scene_id,
                "spoken_text": spoken_text,
                "audio_file": str(scene_mp3),
                "duration_sec": round(actual_duration, 3),
                "start_sec": round(current_offset, 3),
                "end_sec": round(current_offset + actual_duration, 3),
            }
        )
        srt_entries.append((scene_srt, current_offset))
        concat_lines.append(f"file '{scene_mp3.resolve()}'")
        current_offset += actual_duration

    concat_list_path.write_text("\n".join(concat_lines) + "\n", encoding="utf-8")
    merged_mp3 = out_dir / "voiceover.mp3"
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "concat",
            "-safe",
            "0",
            "-i",
            str(concat_list_path),
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(merged_mp3),
        ],
        check=True,
    )

    merged_srt = out_dir / "subtitles.srt"
    shift_and_merge_srt(srt_entries, merged_srt)

    timing_data = {
        "run_id": run_id,
        "voice": voice,
        "total_duration_sec": round(current_offset, 3),
        "voiceover_file": str(merged_mp3),
        "subtitles_file": str(merged_srt),
        "scenes": timing_scenes,
    }
    (out_dir / "timing.json").write_text(
        json.dumps(timing_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Generated voiceover ({current_offset:.2f}s) and separate SRT at {merged_srt}")


if __name__ == "__main__":
    asyncio.run(run_voice_pipeline())
