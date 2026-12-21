import json
import os
import time
from pathlib import Path
from google import genai
from google.genai import types


def load_style_config(config: dict) -> dict:
    style_name = config.get("style_profile", "fantasy_parable").strip()
    style_path = Path("config/styles") / f"{style_name}.json"
    if style_path.exists():
        return json.loads(style_path.read_text(encoding="utf-8"))
    return {
        "style_name": style_name,
        "niche": config.get("niche", "قصص بالعامية المصرية"),
        "visual_style": "expressive 3D stylized cartoon characters, dramatic lighting, 9:16 vertical framing, no text",
        "hook_style": "بداية مشوقة ومباشرة في أول 3 ثوانٍ",
        "pacing_rate": "+7%",
        "max_subcut_sec": 2.4,
    }


def build_local_fallback_storyboard(config: dict, style_cfg: dict, run_id: str) -> dict:
    topic = config.get("topic", "قصة قصيرة مشوقة بالعامية المصرية")
    return {
        "run_id": run_id,
        "style_profile": style_cfg.get("style_name", "fantasy_parable"),
        "source": "local_fallback",
        "video_title": "لما الكل يستخف بيك واللحظة تقلب الموازين",
        "hook_summary": "مفارقة سريعة في أول ثواني تشد المشاهد لمتابعة التطور",
        "scenes": [
            {
                "scene_id": 1,
                "duration_target_sec": 5,
                "narration": "الكل كان شايفه ولا حاجة، لحد ما حصل موقف قلب كل الحسابات.",
                "visual_prompt": f"Close-up reaction shot showing surprise and tension, {topic}",
                "camera_motion": "zoom_in",
                "on_screen_text": "اللحظة اللي قلبت كل حاجة",
            },
            {
                "scene_id": 2,
                "duration_target_sec": 5,
                "narration": "كل ما يقرب من الهدف، بيقابل اختبار أصعب من اللي قبله.",
                "visual_prompt": "Medium shot moving forward in a moody environment with dramatic rim light",
                "camera_motion": "pan_right",
                "on_screen_text": "اختبار أصعب",
            },
            {
                "scene_id": 3,
                "duration_target_sec": 5,
                "narration": "اللي استهانوا بيه كانوا مستنيين يقع، بس هو كان لسه بيبدأ.",
                "visual_prompt": "Low-angle dramatic shot looking up at the character as lighting brightens",
                "camera_motion": "zoom_out",
                "on_screen_text": "البداية الحقيقية",
            },
            {
                "scene_id": 4,
                "duration_target_sec": 5,
                "narration": "والنتيجة في الآخر صدمت الكل، واللي جاي أخطر.",
                "visual_prompt": "Dynamic cliffhanger framing with intense eyes and glowing highlights",
                "camera_motion": "pan_left",
                "on_screen_text": "الصدمة في الآخر",
            },
        ],
    }


def build_prompt(config: dict, style_cfg: dict, run_id: str) -> str:
    niche = config.get("niche") or style_cfg.get("niche", "")
    topic = config.get("topic", "")
    duration = config.get("target_duration_sec", 55)
    char_bible = config.get("character_bible", "")
    visual_style = style_cfg.get("visual_style", "")
    hook_style = style_cfg.get("hook_style", "")
    insight = config.get("competitor_insight", "")
    mistakes = json.dumps(config.get("avoided_mistakes", []), ensure_ascii=False)

    schema_example = json.dumps(
        {
            "run_id": run_id,
            "style_profile": style_cfg.get("style_name", "fantasy_parable"),
            "video_title": "عنوان جذاب قصير",
            "hook_summary": "ملخص فكرة أول 3 ثوانٍ",
            "scenes": [
                {
                    "scene_id": 1,
                    "duration_target_sec": 5,
                    "narration": "جملة قصيرة ومباشرة بالعامية المصرية",
                    "visual_prompt": "Detailed English scene description with camera angle, character emotion, and setting",
                    "camera_motion": "zoom_in",
                    "on_screen_text": "كلمات قليلة جداً",
                }
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    return (
        "أنت كاتب سيناريو ومخرج قصص بصرية قصيرة (YouTube Shorts / Reels) بالعامية المصرية الطبيعية.\n"
        "اكتب سكريبتاً مشوقاً بجمل قصيرة وواضحة يسهل نطقها بالعامية المصرية دون تعثر أو رموز غريبة.\n\n"
        "بيانات العمل:\n"
        f"- الستايل: {style_cfg.get('style_name', '')}\n"
        f"- المجال: {niche}\n"
        f"- الفكرة: {topic}\n"
        f"- أسلوب الـ Hook: {hook_style}\n"
        f"- المدة المستهدفة بالثواني: {duration}\n"
        f"- هوية الشخصية الثابتة: {char_bible}\n"
        f"- الطابع البصري للستايل: {visual_style}\n"
        f"- خلاصة نجاح المنافسين: {insight}\n"
        f"- أخطاء يجب تفاديها: {mistakes}\n\n"
        "قواعد صارمة:\n"
        "1. اجعل أول مشهد يبدأ فوراً بالـ Hook دون أي مقدمات.\n"
        "2. اجعل كل مشهد 4 إلى 6 ثوانٍ مع تصاعد واضح في الأحداث ونقاط تحول مشوقة.\n"
        "3. اجعل narration بالعامية المصرية السلسة وبجمل قصيرة مناسبة لملف الترجمة SRT.\n"
        "4. اجعل visual_prompt بالإنجليزية ويصف زاوية الكاميرا وتعبير الشخصية والمكان بدون نصوص مدمجة داخل الصورة.\n"
        "5. نوّع camera_motion بين zoom_in و zoom_out و pan_right و pan_left.\n"
        "6. أخرج JSON صالحاً فقط.\n\n"
        f"البنية المطلوبة:\n{schema_example}\n"
    )


def generate_script_text(client: genai.Client, prompt: str) -> str | None:
    env_model = os.environ.get("GEMINI_TEXT_MODEL", "").strip()
    candidates: list[str] = []
    if env_model:
        candidates.append(env_model)
    for m in ["gemini-2.5-flash", "gemini-3.5-flash-lite"]:
        if m not in candidates:
            candidates.append(m)

    for model_name in candidates:
        for attempt in range(1, 3):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.65,
                    ),
                )
                text = (response.text or "").strip()
                if text:
                    print(f"Script generated via '{model_name}' (attempt {attempt}).")
                    return text
            except Exception as exc:
                err_str = str(exc)
                print(f"Script model '{model_name}' attempt {attempt} failed: {err_str}")
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                time.sleep(2 * attempt)
    return None


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY", "").strip()
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is missing.")

    config = json.loads(Path("config/topic_input.json").read_text(encoding="utf-8"))
    style_cfg = load_style_config(config)
    run_id = config.get("run_id", "video_001")

    out_dir = Path("runs") / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    client = genai.Client(api_key=api_key)
    prompt = build_prompt(config, style_cfg, run_id)

    raw_text = generate_script_text(client, prompt)
    if raw_text:
        storyboard = json.loads(raw_text)
    else:
        print("Using local fallback storyboard.")
        storyboard = build_local_fallback_storyboard(config, style_cfg, run_id)

    storyboard_path = out_dir / "storyboard.json"
    storyboard_path.write_text(
        json.dumps(storyboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved storyboard to {storyboard_path} with {len(storyboard.get('scenes', []))} scenes.")


if __name__ == "__main__":
    main()
