import asyncio
import json
import os
import re
import subprocess
from pathlib import Path
import edge_tts
from google import genai
from google.genai import types

PRONUNCIATION_FIXES: dict[str, str] = {
    "دوبامين": "دُبامين",
    "سوشيال ميديا": "سوشيال ميديا",
    "يوتيوب": "يوتيوب",
    "تيك توك": "تيك توك",
    "أونلاين": "أونلاين",
    "بزنس": "بِزنس",
    "اللى": "اللي",
    "دلوقتى": "دلوقتي",
}


def normalize_egyptian_text(text: str) -> str:
    cleaned = text.strip()
    cleaned = re.sub(r"[\u064B-\u065F\u0670]", "", cleaned)
    cleaned = re.sub(r"[^\w\s\u0600-\u06FF،.؟!؛:-]", "", cleaned)
    for wrong, fixed in PRONUNCIATION_FIXES.items():
        cleaned = cleaned.replace(wrong, fixed)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()
    return cleaned


def split_into_short_phrases(text: str) -> list[str]:
    parts = re.split(r"(?<=[،.؟!؛:])\s+", text)
    phrases: list[str] = []
    for part in parts:
        part = part.strip()
        if not part:
            continue
        words = part.split()
        if len(words) <= 8:
            phrases.append(part)
        else:
            for i in range(0, len(words), 7):
                chunk = " ".join(words[i : i + 7]).strip()
                if chunk:
                    phrases.append(chunk)
    return phrases or [text]


def is_valid_audio_file(audio_path: Path) -> bool:
    if not audio_path.exists() or audio_path.stat().st_size < 200:
        return False
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        return False
    try:
        return float(res.stdout.strip()) >= 0.25
    except ValueError:
        return False


def get_audio_duration_sec(audio_path: Path) -> float:
    cmd = [
        "ffprobe",
        "-v",
        "error",
        "-show_entries",
        "format=duration",
        "-of",
        "default=noprint_wrappers=1:nokey=1",
        str(audio_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, check=True)
    return max(0.4, float(result.stdout.strip()))


def pcm_or_audio_to_mp3(raw_bytes: bytes, mime_type: str, mp3_path: Path) -> bool:
    tmp_in = mp3_path.with_suffix(".raw_audio")
    tmp_in.write_bytes(raw_bytes)
    try:
        if "pcm" in mime_type.lower() or "l16" in mime_type.lower():
            cmd = [
                "ffmpeg",
                "-y",
                "-f",
                "s16le",
                "-ar",
                "24000",
                "-ac",
                "1",
                "-i",
                str(tmp_in),
                "-c:a",
                "libmp3lame",
                "-q:a",
                "2",
                str(mp3_path),
            ]
        else:
            cmd = [
                "ffmpeg",
                "-y",
                "-i",
                str(tmp_in),
                "-c:a",
                "libmp3lame",
                "-q:a",
                "2",
                str(mp3_path),
            ]
        subprocess.run(cmd, capture_output=True, text=True, check=True)
        return is_valid_audio_file(mp3_path)
    except Exception as exc:
        print(f"Audio conversion warning: {exc}")
        return False
    finally:
        tmp_in.unlink(missing_ok=True)


def try_gemini_tts(client: genai.Client | None, text: str, mp3_path: Path) -> bool:
    if client is None:
        return False
    audio_model = os.environ.get("GEMINI_AUDIO_MODEL", "gemini-2.5-flash").strip()
    voice_name = os.environ.get("GEMINI_VOICE_NAME", "Puck").strip()
    prompt = (
        "انطق النص التالي بصوت مصري عامي طبيعي وواضح وحيوي ومناسب لقصص يوتيوب شورتس، "
        "بدون أي مقدمات أو إضافات:\n\n"
        f"{text}"
    )
    try:
        response = client.models.generate_content(
            model=audio_model,
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["AUDIO"],
                speech_config=types.SpeechConfig(
                    voice_config=types.VoiceConfig(
                        prebuilt_voice_config=types.PrebuiltVoiceConfig(voice_name=voice_name)
                    )
                ),
            ),
        )
        for part in response.parts or []:
            inline = getattr(part, "inline_data", None)
            if inline and inline.data:
                mime = getattr(inline, "mime_type", "") or ""
                if pcm_or_audio_to_mp3(inline.data, mime, mp3_path):
                    return True
    except Exception as exc:
        print(f"[Voice Fallback 1->2] Gemini TTS failed: {exc}")
    return False


async def try_edge_tts(text: str, voice: str, rate: str, mp3_path: Path) -> bool:
    if not voice:
        return False
    try:
        communicate = edge_tts.Communicate(text=text, voice=voice, rate=rate)
        with mp3_path.open("wb") as audio_file:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    audio_file.write(chunk["data"])
        return is_valid_audio_file(mp3_path)
    except Exception as exc:
        print(f"[Voice Fallback] edge-tts ({voice}) failed: {exc}")
        return False


def generate_emergency_silent_mp3(text: str, mp3_path: Path) -> None:
    # تقدير مدة مريحة بناءً على عدد الكلمات كبديل طوارئ أخير
    words_count = max(2, len(text.split()))
    est_sec = min(6.0, max(1.2, words_count * 0.42))
    subprocess.run(
        [
            "ffmpeg",
            "-y",
            "-f",
            "lavfi",
            "-i",
            "anullsrc=r=24000:cl=mono",
            "-t",
            f"{est_sec:.2f}",
            "-c:a",
            "libmp3lame",
            "-q:a",
            "2",
            str(mp3_path),
        ],
        capture_output=True,
        text=True,
        check=True,
    )


async def synthesize_phrase_with_fallbacks(
    phrase: str,
    gemini_client: genai.Client | None,
    primary_voice: str,
    secondary_voice: str,
    rate: str,
    out_mp3: Path,
) -> str:
    # 1) Gemini Audio
    if try_gemini_tts(gemini_client, phrase, out_mp3):
        return "gemini_audio"

    # 2) edge-tts صوت مصري أول
    if await try_edge_tts(phrase, primary_voice, rate, out_mp3):
        return f"edge_tts:{primary_voice}"

    # 3) edge-tts صوت مصري بديل
    if secondary_voice and secondary_voice != primary_voice:
        if await try_edge_tts(phrase, secondary_voice, rate, out_mp3):
            return f"edge_tts:{secondary_voice}"

    # 4) ملف صوتي جاهز إن وُجد، وإلا مسار صامت موقوت لمنع تعطل البايبلاين
    external_fallback = Path("assets/fallback_voice.mp3")
    if is_valid_audio_file(external_fallback):
        subprocess.run(
            ["ffmpeg", "-y", "-i", str(external_fallback), "-c:a", "libmp3lame", "-q:a", "2", str(out_mp3)],
            capture_output=True,
            text=True,
            check=True,
        )
        return "external_fallback_mp3"

    generate_emergency_silent_mp3(phrase, out_mp3)
    return "emergency_timed_fallback"


def format_srt_timestamp(seconds: float) -> str:
    total_ms = max(0, int(round(seconds * 1000)))
    hours = total_ms // 3_600_000
    rem = total_ms % 3_600_000
    minutes = rem // 60_000
    rem %= 60_000
    secs = rem // 1000
    ms = rem % 1000
    return f"{hours:02d}:{minutes:02d}:{secs:02d},{ms:03d}"


async def run_voice_pipeline() -> None:
    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    style_name = config.get("style_profile", "fantasy_parable")
    style_path = Path("config/styles") / f"{style_name}.json"
    style_cfg = json.loads(style_path.read_text(encoding="utf-8")) if style_path.exists() else {}

    run_id = config.get("run_id", "video_001")
    primary_voice = config.get("egyptian_voice", "ar-EG-SalmaNeural")
    secondary_voice = config.get("fallback_egyptian_voice", "ar-EG-ShakirNeural")
    rate = style_cfg.get("pacing_rate", "+7%")

    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    gemini_client = genai.Client(api_key=api_key) if api_key else None

    out_dir = Path("runs") / run_id
    audio_dir = out_dir / "audio"
    audio_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    scenes = storyboard.get("scenes", [])
    if not scenes:
        raise ValueError("No scenes found in storyboard.json")

    timing_scenes: list[dict] = []
    srt_blocks: list[str] = []
    srt_index = 1
    current_offset = 0.0
    all_mp3_paths: list[Path] = []
    engines_used: list[str] = []

    for scene in scenes:
        scene_id = int(scene["scene_id"])
        full_spoken = normalize_egyptian_text(scene["narration"])
        phrases = split_into_short_phrases(full_spoken)

        scene_mp3_parts: list[Path] = []
        scene_start = current_offset

        for p_idx, phrase in enumerate(phrases, start=1):
            part_mp3 = audio_dir / f"scene_{scene_id:02d}_p{p_idx:02d}.mp3"
            engine = await synthesize_phrase_with_fallbacks(
                phrase=phrase,
                gemini_client=gemini_client,
                primary_voice=primary_voice,
                secondary_voice=secondary_voice,
                rate=rate,
                out_mp3=part_mp3,
            )
            engines_used.append(engine)
            part_dur = get_audio_duration_sec(part_mp3)

            start_ts = format_srt_timestamp(current_offset)
            end_ts = format_srt_timestamp(current_offset + part_dur)
            srt_blocks.append(f"{srt_index}\n{start_ts} --> {end_ts}\n{phrase}")
            srt_index += 1

            current_offset += part_dur
            scene_mp3_parts.append(part_mp3)
            all_mp3_paths.append(part_mp3)

        scene_concat_txt = audio_dir / f"scene_{scene_id:02d}_concat.txt"
        scene_concat_txt.write_text(
            "\n".join(f"file '{p.resolve()}'" for p in scene_mp3_parts) + "\n",
            encoding="utf-8",
        )
        scene_merged_mp3 = audio_dir / f"scene_{scene_id:02d}.mp3"
        subprocess.run(
            [
                "ffmpeg",
                "-y",
                "-f",
                "concat",
                "-safe",
                "0",
                "-i",
                str(scene_concat_txt),
                "-c:a",
                "libmp3lame",
                "-q:a",
                "2",
                str(scene_merged_mp3),
            ],
            check=True,
        )
        scene_duration = round(current_offset - scene_start, 3)

        timing_scenes.append(
            {
                "scene_id": scene_id,
                "spoken_text": full_spoken,
                "audio_file": str(scene_merged_mp3),
                "duration_sec": scene_duration,
                "start_sec": round(scene_start, 3),
                "end_sec": round(current_offset, 3),
            }
        )

    concat_list_path = audio_dir / "concat_list.txt"
    concat_list_path.write_text(
        "\n".join(f"file '{p.resolve()}'" for p in all_mp3_paths) + "\n",
        encoding="utf-8",
    )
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
    merged_srt.write_text("\n\n".join(srt_blocks) + ("\n" if srt_blocks else ""), encoding="utf-8")

    timing_data = {
        "run_id": run_id,
        "style_profile": style_name,
        "engines_used": sorted(set(engines_used)),
        "total_duration_sec": round(current_offset, 3),
        "voiceover_file": str(merged_mp3),
        "subtitles_file": str(merged_srt),
        "scenes": timing_scenes,
    }
    (out_dir / "timing.json").write_text(
        json.dumps(timing_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Generated voiceover ({current_offset:.2f}s) using {set(engines_used)} and SRT at {merged_srt}")


if __name__ == "__main__":
    asyncio.run(run_voice_pipeline())
