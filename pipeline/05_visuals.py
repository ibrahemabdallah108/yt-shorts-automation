import json
import os
from pathlib import Path
from PIL import Image, ImageDraw
from google import genai
from google.genai import types

WIDTH = 1080
HEIGHT = 1920


def generate_fallback_character_card(out_path: Path, scene_id: int, index: int) -> None:
    palette = [
        (20, 28, 46),
        (32, 24, 48),
        (18, 42, 44),
        (44, 28, 24),
    ]
    bg = palette[index % len(palette)]
    img = Image.new("RGB", (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    cx, cy = WIDTH // 2, HEIGHT // 2 + 60
    draw.ellipse((cx - 190, cy - 220, cx + 190, cy + 260), fill=(242, 198, 160))
    draw.pieslice((cx - 205, cy - 245, cx + 205, cy - 40), start=180, end=360, fill=(35, 39, 54))
    draw.ellipse((cx - 85, cy - 55, cx - 35, cy - 5), fill=(255, 255, 255))
    draw.ellipse((cx + 35, cy - 55, cx + 85, cy - 5), fill=(255, 255, 255))
    draw.ellipse((cx - 70, cy - 40, cx - 45, cy - 15), fill=(24, 24, 24))
    draw.ellipse((cx + 45, cy - 40, cx + 70, cy - 15), fill=(24, 24, 24))
    draw.arc((cx - 55, cy + 35, cx + 55, cy + 95), start=15, end=165, fill=(60, 40, 35), width=8)
    draw.rounded_rectangle((cx - 230, cy + 250, cx + 230, cy + 560), radius=60, fill=(230, 126, 34))

    img.save(out_path, format="PNG")


def generate_ai_scene_image(client: genai.Client, prompt: str, out_path: Path, scene_id: int, idx: int) -> None:
    try:
        response = client.models.generate_content(
            model="gemini-2.5-flash-image",
            contents=prompt,
            config=types.GenerateContentConfig(
                response_modalities=["IMAGE"],
                image_config=types.ImageConfig(aspect_ratio="9:16"),
            ),
        )
        for part in response.parts or []:
            if getattr(part, "inline_data", None) and part.inline_data.data:
                img_path = out_path.with_suffix(".raw")
                img_path.write_bytes(part.inline_data.data)
                with Image.open(img_path) as im:
                    resized = im.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
                    resized.save(out_path, format="PNG")
                img_path.unlink(missing_ok=True)
                return
        raise RuntimeError("No image inline_data returned.")
    except Exception as exc:
        print(f"Warning: AI image fallback for scene {scene_id}: {exc}")
        generate_fallback_character_card(out_path, scene_id, idx)


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is missing.")

    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    run_id = config.get("run_id", "video_001")
    character_bible = config.get("character_bible", "")

    out_dir = Path("runs") / run_id
    assets_dir = out_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    storyboard = json.loads((out_dir / "storyboard.json").read_text(encoding="utf-8"))
    scenes = storyboard.get("scenes", [])
    client = genai.Client(api_key=api_key)

    for idx, scene in enumerate(scenes):
        scene_id = int(scene["scene_id"])
        scene_prompt = scene.get("visual_prompt", "").strip()
        full_prompt = (
            f"{character_bible}. {scene_prompt}. "
            "Vertical 9:16 composition, high clarity, clean focal character, no watermarks, no text."
        )
        target_png = assets_dir / f"scene_{scene_id:02d}.png"
        generate_ai_scene_image(client, full_prompt, target_png, scene_id, idx)
        print(f"Generated visual asset: {target_png}")


if __name__ == "__main__":
    main()
