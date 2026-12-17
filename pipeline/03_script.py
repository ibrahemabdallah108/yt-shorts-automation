import json
import os
import time
from pathlib import Path
from google import genai
from google.genai import types


def generate_with_fallback(client: genai.Client, prompt: str) -> str:
    env_model = os.environ.get("GEMINI_TEXT_MODEL", "").strip()
    candidates = []
    if env_model:
        candidates.append(env_model)
    for m in ["gemini-3.5-flash-lite", "gemini-2.5-flash-lite", "gemini-2.5-flash"]:
        if m not in candidates:
            candidates.append(m)

    last_error: Exception | None = None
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
                raise RuntimeError("Empty response received from model.")
            except Exception as exc:
                last_error = exc
                err_str = str(exc)
                print(f"Model '{model_name}' attempt {attempt} failed: {err_str}")
                # إذا كان الموديل غير متاح (404) ننتقل مباشرة للموديل التالي
                if "404" in err_str or "NOT_FOUND" in err_str:
                    break
                # في حالة الضغط المؤقت (503 / 429 / UNAVAILABLE) ننتظر قليلاً ثم نعيد المحاولة
                if attempt < 3:
                    time.sleep(3 * attempt)

    raise RuntimeError(f"All model attempts failed. Last error: {last_error}")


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

    prompt = f"""
أنت كاتب سيناريو ومخرج أنيميشن محترف لفيديوهات YouTube Shorts بالعامية المصرية الطبيعية والسلسة.
اكتب سكريبتاً مشوقاً ومتقناً جداً بالعامية المصرية دون أي أخطاء لغوية أو إملائية، وبجمل قصيرة واضحة يسهل نطقها صوتياً بدون تعثر.

بيانات العمل:
- المجال: {config["niche"]}
- الفكرة: {config["topic"]}
- المدة المستهدفة بالثواني: {config["target_duration_sec"]}
- وصف الشخصية الثابتة في كل المشاهد: {config["character_bible"]}
- خلاصة نجاح المنافسين: {config["competitor_insight"]}
- أخطاء يجب تفاديها تماماً: {json.dumps(config["avoided_mistakes"], ensure_ascii=False)}

قواعد صارمة:
1. اجعل أول مشهد (الـ Hook) يخطف الانتباه في أول 3 ثوانٍ بمفارقة أو سؤال مباشر بالعامية المصرية.
2. قسّم السكريبت إلى مشاهد مدة كل مشهد من 4 إلى 7 ثوانٍ بحيث يتناسب مجموعها مع المدة المستهدفة.
3. اجعل حقل `narration` مكتوباً بعامية مصرية متقنة ومريحة للنطق (تجنب الرموز الغريبة والإيموجي والاختصارات الإنجليزية غير المنطوقة).
4. اجعل حقل `visual_prompt` باللغة الإنجليزية ويبدأ دائماً بنفس الهوية والشخصية الموصوفة في `character_bible` مع وصف حركة أو تعبير مختلف لكل مشهد.
5. أخرج النتيجة بصيغة JSON صالحة فقط.

البنية المطلوبة:
{{
  "run_id": "{run_id}",
  "video_title": "عنوان جذاب قصير",
  "hook_summary": "ملخص فكرة أول 3 ثوانٍ",
  "scenes": [
    {{
      "scene_id": 1,
      "duration_target_sec": 5,
      "narration": "نص التعليق الصوتي بالعامية المصرية",
      "visual_prompt": "English prompt for the scene with consistent character",
      "camera_motion": "zoom_in",
      "on_screen_text": "كلمات قليلة جداً على الشاشة"
    }}
  ]
}}
"""

    raw_text = generate_with_fallback(client, prompt)
    storyboard = json.loads(raw_text)

    storyboard_path = out_dir / "storyboard.json"
    storyboard_path.write_text(
        json.dumps(storyboard, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"Saved storyboard to {storyboard_path} with {len(storyboard.get('scenes', []))} scenes.")


if __name__ == "__main__":
    main()
