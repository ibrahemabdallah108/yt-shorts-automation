import json
import os
import time
from pathlib import Path
from PIL import Image, ImageDraw
from google import genai
from google.genai import types

WIDTH = 1080
HEIGHT = 1920


def generate_fallback_scene_card(out_path: Path, index: int) -> None:
    palettes = [
        ((20, 24, 42), (250, 204, 21)),
        ((38, 20, 46), (56, 189, 248)),
        ((15, 42, 44), (251, 146, 60)),
        ((44, 24, 20), (74, 222, 128)),
    ]
    bg, accent = palettes[index % len(palettes)]
    img = Image.new("RGB", (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    draw.ellipse((WIDTH // 2 - 360, HEIGHT // 2 - 360, WIDTH // 2 + 360, HEIGHT // 2 + 360), fill=accent)
    draw.ellipse((WIDTH // 2 - 335, HEIGHT // 2 - 335, WIDTH // 2 + 335, HEIGHT // 2 + 335), fill=bg)

    cx, cy = WIDTH // 2, HEIGHT // 2 + 60
    draw.ellipse((cx - 195, cy - 225, cx + 195, cy + 265), fill=(242, 198, 160), outline=(18, 18, 24), width=8)
    draw.pieslice((cx - 210, cy - 250, cx + 210, cy - 40), start=180, end=360, fill=(30, 34, 48), outline=(18, 18, 24), width=8)
    draw.ellipse((cx - 90, cy - 60, cx - 32, cy - 4), fill=(255, 255, 255), outline=(18, 18, 24), width=6)
    draw.ellipse((cx + 32, cy - 60, cx + 90, cy - 4), fill=(255, 255, 255), outline=(18, 18, 24), width=6)
    draw.ellipse((cx - 72, cy - 42, cx - 46, cy - 16), fill=(20, 20, 26))
    draw.ellipse((cx + 46, cy - 42, cx + 72, cy - 16), fill=(20, 20, 26))
    draw.arc((cx - 58, cy + 35, cx + 58, cy + 98), start=15, end=165, fill=(60, 35, 30), width=9)
    draw.rounded_rectangle((cx - 235, cy + 250, cx + 235, cy + 565), radius=65, fill=accent, outline=(18, 18, 24), width=8)

    img.save(out_path, format="PNG")


def generate_ai_scene_image(client: genai.Client, prompt: str, out_path: Path, scene_id: int, idx: int) -> None:
    image_models = ["gemini-2.5-flash-image"]
    for model_name in image_models:
        for attempt in range(1, 3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_modalities=["IMAGE"],
                        image_config=types.ImageConfig(aspect_ratio="9:16"),
                    ),
                )
                for part in response.parts or []:
                    if getattr(part, "inline_data", None) and part.inline_data.data:
                        raw_path = out_path.with_suffix(".raw")
                        raw_path.write_bytes(part.inline_data.data)
                        with Image.open(raw_path) as im:
                            resized = im.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
                            resized.save(out_path, format="PNG")
                        raw_path.unlink(missing_ok=True)
                        return
                raise RuntimeError("No image inline_data returned.")
            except Exception as exc:
                print(f"Warning: AI image attempt {attempt} failed for scene {scene_id}: {exc}")
                if attempt < 2:
                    time.sleep(2 * attempt)

    generate_fallback_scene_card(out_path, idx)


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is missing.")

    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    style_name = config.get("style_profile", "fantasy_parable")
    style_path = Path("config/styles") / f"{style_name}.json"
    style_cfg = json.loads(style_path.read_text(encoding="utf-8")) if style_path.exists() else {}

    run_id = config.get("run_id", "video_001")
    character_bible = config.get("character_bible", "")
    visual_style = style_cfg.get(
        "visual_style",
        "expressive 3D stylized cartoon characters, dramatic lighting, 9:16 vertical framing, no text",
    )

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
            f"{visual_style}. Character identity: {character_bible}. "
            f"Scene framing and action: {scene_prompt}. "
            "Vertical 9:16 composition, no text, no captions, no watermarks."
        )
        target_png = assets_dir / f"scene_{scene_id:02d}.png"
        generate_ai_scene_image(client, full_prompt, target_png, scene_id, idx)
        print(f"Generated visual asset: {target_png}")


if __name__ == "__main__":
    main()
