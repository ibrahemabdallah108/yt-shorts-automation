import json
import os
import time
import urllib.parse
import urllib.request
from io import BytesIO
from pathlib import Path
from PIL import Image, ImageDraw
from google import genai
from google.genai import types

WIDTH = 1080
HEIGHT = 1920


def save_resized_rgb(img_bytes: bytes, out_path: Path) -> bool:
    try:
        with Image.open(BytesIO(img_bytes)) as im:
            resized = im.convert("RGB").resize((WIDTH, HEIGHT), Image.Resampling.LANCZOS)
            resized.save(out_path, format="PNG")
        return out_path.exists() and out_path.stat().st_size > 500
    except Exception as exc:
        print(f"Image decode warning: {exc}")
        return False


def try_gemini_image(client: genai.Client | None, prompt: str, out_path: Path, scene_id: int) -> bool:
    if client is None:
        return False

    env_model = os.environ.get("GEMINI_IMAGE_MODEL", "").strip()
    models = [m for m in [env_model, "gemini-2.5-flash-image", "imagen-3.0-generate-002"] if m]

    for model_name in models:
        for attempt in range(1, 3):
            try:
                if "imagen" in model_name.lower():
                    resp = client.models.generate_images(
                        model=model_name,
                        prompt=prompt,
                        config=types.GenerateImagesConfig(
                            number_of_images=1,
                            aspect_ratio="9:16",
                        ),
                    )
                    imgs = getattr(resp, "generated_images", None) or []
                    if imgs and getattr(imgs[0], "image", None) and getattr(imgs[0].image, "image_bytes", None):
                        if save_resized_rgb(imgs[0].image.image_bytes, out_path):
                            return True
                else:
                    response = client.models.generate_content(
                        model=model_name,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            response_modalities=["IMAGE"],
                            image_config=types.ImageConfig(aspect_ratio="9:16"),
                        ),
                    )
                    for part in response.parts or []:
                        inline = getattr(part, "inline_data", None)
                        if inline and inline.data:
                            if save_resized_rgb(inline.data, out_path):
                                return True
            except Exception as exc:
                err_str = str(exc)
                print(f"[Visual Fallback] '{model_name}' attempt {attempt} failed for scene {scene_id}: {err_str}")
                if "limit: 0" in err_str or "404" in err_str or "NOT_FOUND" in err_str:
                    break
                if attempt < 2:
                    time.sleep(2 * attempt)
    return False


def try_pollinations_image(prompt: str, out_path: Path, seed: int) -> bool:
    # بديل مجاني عبر رابط مباشر لرفع جودة المشهد لو حصة Gemini ممتلئة
    try:
        encoded = urllib.parse.quote(prompt[:450])
        url = f"https://image.pollinations.ai/prompt/{encoded}?width={WIDTH}&height={HEIGHT}&seed={seed}&nologo=true"
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        with urllib.request.urlopen(req, timeout=25) as resp:
            data = resp.read()
        return save_resized_rgb(data, out_path)
    except Exception as exc:
        print(f"[Visual Fallback] Free web image source failed: {exc}")
        return False


def generate_varied_local_scene(out_path: Path, index: int, style_name: str, caption_hint: str) -> None:
    # بديل محلي متنوع حسب المشهد والستايل بدل صورة واحدة ثابتة
    scenes_palettes = [
        ((18, 22, 40), (250, 204, 21), (239, 68, 68)),
        ((32, 18, 44), (56, 189, 248), (244, 114, 182)),
        ((14, 38, 42), (74, 222, 128), (250, 204, 21)),
        ((42, 22, 18), (251, 146, 60), (167, 139, 250)),
    ]
    bg, primary, secondary = scenes_palettes[index % len(scenes_palettes)]
    img = Image.new("RGB", (WIDTH, HEIGHT), bg)
    draw = ImageDraw.Draw(img)

    # خطوط إشعاعية أو دوائر متباينة لتغيير التكوين في كل مشهد
    for r in range(160, 720, 110):
        ring_color = primary if (r // 110) % 2 == 0 else secondary
        draw.ellipse((WIDTH // 2 - r, HEIGHT // 2 - 120 - r, WIDTH // 2 + r, HEIGHT // 2 - 120 + r), outline=ring_color, width=3)

    cx = WIDTH // 2 + ((index % 3) - 1) * 90
    cy = HEIGHT // 2 + 40

    # شخصية كرتونية بتعبير يتغير حسب رقم المشهد
    draw.ellipse((cx - 180, cy - 210, cx + 180, cy + 230), fill=(242, 198, 160), outline=(15, 15, 20), width=8)
    draw.pieslice((cx - 195, cy - 235, cx + 195, cy - 45), start=180, end=360, fill=secondary, outline=(15, 15, 20), width=8)

    # العيون
    draw.ellipse((cx - 85, cy - 55, cx - 28, cy + 2), fill=(255, 255, 255), outline=(15, 15, 20), width=6)
    draw.ellipse((cx + 28, cy - 55, cx + 85, cy + 2), fill=(255, 255, 255), outline=(15, 15, 20), width=6)

    pupil_shift_x = ((index % 3) - 1) * 8
    draw.ellipse((cx - 62 + pupil_shift_x, cy - 34, cx - 42 + pupil_shift_x, cy - 14), fill=(15, 15, 20))
    draw.ellipse((cx + 42 + pupil_shift_x, cy - 34, cx + 62 + pupil_shift_x, cy - 14), fill=(15, 15, 20))

    # الحواجب والفم حسب المشهد
    mood = index % 4
    if mood == 0:  # دهشة / مفاجأة
        draw.line((cx - 88, cy - 82, cx - 26, cy - 94), fill=(15, 15, 20), width=7)
        draw.line((cx + 26, cy - 94, cx + 88, cy - 82), fill=(15, 15, 20), width=7)
        draw.ellipse((cx - 32, cy + 45, cx + 32, cy + 105), fill=(180, 45, 55), outline=(15, 15, 20), width=6)
    elif mood == 1:  # تركيز / جدية
        draw.line((cx - 88, cy - 72, cx - 26, cy - 86), fill=(15, 15, 20), width=8)
        draw.line((cx + 26, cy - 86, cx + 88, cy - 72), fill=(15, 15, 20), width=8)
        draw.line((cx - 45, cy + 75, cx + 45, cy + 75), fill=(15, 15, 20), width=8)
    elif mood == 2:  # توتر / تحدي
        draw.line((cx - 88, cy - 92, cx - 26, cy - 68), fill=(15, 15, 20), width=8)
        draw.line((cx + 26, cy - 68, cx + 88, cy - 92), fill=(15, 15, 20), width=8)
        draw.arc((cx - 52, cy + 52, cx + 52, cy + 105), start=190, end=350, fill=(15, 15, 20), width=8)
    else:  # حماس / ثقة
        draw.arc((cx - 90, cy - 95, cx - 25, cy - 65), start=190, end=350, fill=(15, 15, 20), width=8)
        draw.arc((cx + 25, cy - 95, cx + 90, cy - 65), start=190, end=350, fill=(15, 15, 20), width=8)
        draw.arc((cx - 60, cy + 35, cx + 60, cy + 95), start=10, end=170, fill=(15, 15, 20), width=8)

    # الجسم
    draw.rounded_rectangle((cx - 220, cy + 225, cx + 220, cy + 540), radius=60, fill=primary, outline=(15, 15, 20), width=8)

    # شارة صغيرة في أعلى المشهد توضح الستايل ورقم اللقطة
    draw.rounded_rectangle((70, 140, WIDTH - 70, 235), radius=24, fill=(15, 23, 42), outline=primary, width=4)
    _ = (style_name, caption_hint)

    img.save(out_path, format="PNG")


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    gemini_client = genai.Client(api_key=api_key) if api_key else None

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

    for idx, scene in enumerate(scenes):
        scene_id = int(scene["scene_id"])
        scene_prompt = scene.get("visual_prompt", "").strip()
        caption_hint = scene.get("on_screen_text", "").strip()
        full_prompt = (
            f"{visual_style}. Character identity: {character_bible}. "
            f"Scene framing and action: {scene_prompt}. "
            "Vertical 9:16 composition, no text, no captions, no watermarks."
        )
        target_png = assets_dir / f"scene_{scene_id:02d}.png"

        if try_gemini_image(gemini_client, full_prompt, target_png, scene_id):
            source_used = "gemini_image"
        elif try_pollinations_image(full_prompt, target_png, seed=scene_id * 101 + idx):
            source_used = "pollinations_free"
        else:
            generate_varied_local_scene(target_png, idx, style_name, caption_hint)
            source_used = "varied_local_fallback"

        print(f"Generated visual asset ({source_used}): {target_png}")


if __name__ == "__main__":
    main()
