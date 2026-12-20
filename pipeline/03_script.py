import json
import os
import time
from pathlib import Path
from google import genai
from google.genai import types


def build_local_fallback_storyboard(config: dict, run_id: str) -> dict:
    return {
        "run_id": run_id,
        "source": "local_fallback_due_to_503",
        "video_title": "ليه بنأجل الحاجات المهمة رغم إننا عارفين إنها بتأذينا؟",
        "hook_summary": "سؤال مباشر يبدأ من أول ثانية عن التاجيل والراحة المؤقتة",
        "scenes": [
            {
                "scene_id": 1,
                "duration_target_sec": 5,
                "narration": "عارف ليه بتأجل الحاجة المهمة مع إنك عارف إن تأجيلها هيتعبك بعدين؟",
                "visual_prompt": "Close-up reaction shot with wide surprised eyes looking at a glowing clock, dramatic lighting",
                "camera_motion": "zoom_in",
                "on_screen_text": "ليه بنأجل المهم؟",
            },
            {
                "scene_id": 2,
                "duration_target_sec": 5,
                "narration": "الموضوع مش كسل وبس، عقلك بيدور على راحة سريعة دلوقتي ويهرب من الضغط.",
                "visual_prompt": "Medium shot of character holding phone while glowing task papers float away in background",
                "camera_motion": "pan_right",
                "on_screen_text": "راحة سريعة ولا ضغط؟",
            },
            {
                "scene_id": 3,
                "duration_target_sec": 5,
                "narration": "كل ما تأجل أكتر، المهمة بتكبر في دماغك وبتحس إنها أصعب مما هي عليه.",
                "visual_prompt": "Dynamic angle of a giant heavy task cube looming behind a stressed character",
                "camera_motion": "zoom_out",
                "on_screen_text": "التأجيل بيكبّر المشكلة",
            },
            {
                "scene_id": 4,
                "duration_target_sec": 5,
                "narration": "الحل مش إنك تخلص كل حاجة مرة واحدة، الحل إنك تبدأ بخطوة صغيرة لمدة دقيقتين.",
                "visual_prompt": "Energetic shot of character stepping onto a bright illuminated path with spark particles",
                "camera_motion": "pan_left",
                "on_screen_text": "ابدأ بخطوة صغيرة",
            },
        ],
    }


def build_prompt(config: dict, run_id: str) -> str:
    niche = config.get("niche", "")
    topic = config.get("topic", "")
    duration = config.get("target_duration_sec", 55)
    char_bible = config.get("character_bible", "")
    insight = config.get("competitor_insight", "")
    mistakes = json.dumps(config.get("avoided_mistakes", []), ensure_ascii=False)

    schema_example = json.dumps(
        {
            "run_id": run_id,
            "video_title": "عنوان جذاب قصير",
            "hook_summary": "ملخص فكرة أول 3 ثوانٍ",
            "scenes": [
                {
                    "scene_id": 1,
                    "duration_target_sec": 5,
                    "narration": "نص التعليق الصوتي بالعامية المصرية",
                    "visual_prompt": "English prompt for the scene with camera angle and character action",
                    "camera_motion": "zoom_in",
                    "on_screen_text": "كلمات قليلة جداً على الشاشة",
                }
            ],
        },
        ensure_ascii=False,
        indent=2,
    )

    return (
        "أنت كاتب سيناريو ومخرج أنيميشن محترف لفيديوهات YouTube Shorts بالعامية المصرية الطبيعية والسلسة.\n"
        "اكتب سكريبتاً مشوقاً ومتقناً جداً بالعامية المصرية دون أي أخطاء لغوية أو إملائية، وبجمل قصيرة واضحة يسهل نطقها صوتياً بدون تعثر.\n\n"
        "بيانات العمل:\n"
        f"- المجال: {niche}\n"
        f"- الفكرة: {topic}\n"
        f"- المدة المستهدفة بالثواني: {duration}\n"
        f"- وصف الشخصية الثابتة في كل المشاهد: {char_bible}\n"
        f"- خلاصة نجاح المنافسين: {insight}\n"
        f"- أخطاء يجب تفاديها تماماً: {mistakes}\n\n"
        "قواعد صارمة:\n"
        "1. اجعل أول مشهد (الـ Hook) يخطف الانتباه في أول 3 ثوانٍ بمفارقة أو سؤال مباشر بالعامية المصرية.\n"
        "2. قسّم السكريبت إلى مشاهد مدة كل مشهد من 4 إلى 6 ثوانٍ بحيث يتناسب مجموعها مع المدة المستهدفة.\n"
        "3. اجعل حقل narration مكتوباً بعامية مصرية متقنة ومريحة للنطق (تجنب الرموز الغريبة والإيموجي والاختصارات الإنجليزية غير المنطوقة).\n"
        "4. اجعل حقل visual_prompt باللغة الإنجليزية ويركز على زاوية الكاميرا (close-up, medium shot, dramatic angle) وتعبير الشخصية وحركة المشهد دون تكرار نصي داخل الصورة.\n"
        "5. نوّع حقل camera_motion بين zoom_in و zoom_out و pan_right و pan_left.\n"
        "6. أخرج النتيجة بصيغة JSON صالحة فقط.\n\n"
        f"البنية المطلوبة:\n{schema_example}\n"
    )


def generate_script_text(client: genai.Client, prompt: str) -> str | None:
    env_model = os.environ.get("GEMINI_TEXT_MODEL", "").strip()
    candidates: list[str] = []
    if env_model:
        candidates.append(env_model)
    if "gemini-3.5-flash-lite" not in candidates:
        candidates.append("gemini-3.5-flash-lite")

    for model_name in candidates:
        for attempt in range(1, 4):
            try:
                response = client.models.generate_content(
                    model=model_name,
                    contents=prompt,
                    config=types.GenerateContentConfig(
                        response_mime_type="application/json",
                        temperature=0.6,
                    ),
                )
                text = (response.text or "").strip()
                if text:
                    print(f"Succeeded using model '{model_name}' on attempt {attempt}.")
                    return text
            except Exception as exc:
                err_str = str(exc)
                print(f"Model '{model_name}' attempt {attempt} failed: {err_str}")
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                if attempt < 3:
                    time.sleep(2 * attempt)

    return None


def main() -> None:
    api_key = os.environ.get("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError("GEMINI_API_KEY environment variable is missing.")

    config_path = Path("config/topic_input.json")
    config = json.loads(config_path.read_text(encoding="utf-8"))

    run_id = config.get("run_id", "video_001")
    out_dir = Path("runs") / run_id
    out_dir.mkdir(parents=True, exist_ok=True)

    client = genai.Client(api_key=api_key)
    prompt = build_prompt(config, run_id)

    raw_text = generate_script_text(client, prompt)
    if raw_text:
        storyboard = json.loads(raw_text)
    else:
        print("All live API attempts unavailable; using local fallback storyboard so pipeline continues.")
        storyboard = build_local_fallback_storyboard(config, run_id)

    storyboard_path = out_dir / "storyboard.json"
    storyboard_path.write_text(
        json.dumps(storyboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved storyboard to {storyboard_path} with {len(storyboard.get('scenes', []))} scenes.")


if __name__ == "__main__":
    main()
