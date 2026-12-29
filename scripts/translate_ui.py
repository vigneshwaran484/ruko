"""Translate the interface text with Sarvam 105B. Usage: python scripts/translate_ui.py [language-code ...]"""
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import sarvam  # noqa: E402

sarvam.load_env()
folder = ROOT / "static" / "i18n"
english = json.loads((folder / "en-IN.json").read_text())
texts = {"type": "object", "properties": {k: {"type": "string"} for k in english},
         "required": list(english), "additionalProperties": False}


def translate(code):
    name = sarvam.LANGUAGES[code]
    key = f"app_text_in_{name}"
    system = (
        f"Translate English app text into simple, everyday spoken {name}, written in its native script. The app protects "
        "ordinary people from scams. Speak to the reader politely. Keep button labels to one or two words. Keep the "
        "names Ruko and Sarvam AI, and the terms OTP, PIN and AI, as they are. 'speak' and 'stop' are microphone "
        "buttons. 'check' is a button meaning 'check this message'.")
    user = f"Translate every value into {name}, not English.\n\n" + json.dumps(english, ensure_ascii=False)
    schema = {"type": "object", "properties": {key: texts}, "required": [key], "additionalProperties": False}
    response_format = {"type": "json_schema", "json_schema": {"name": "app_text", "strict": True, "schema": schema}}
    try:
        result = json.loads(sarvam.chat(
            system, user, model="sarvam-105b", max_tokens=12000, response_format=response_format))[key]
        left = sum(not sarvam.in_script(v, code) for v in result.values())
        fixed = sarvam.ensure_language([result[k] if sarvam.in_script(result[k], code) else english[k]
                                        for k in english], code)
    except (sarvam.SarvamError, ValueError, KeyError) as e:
        return f"{code} FAILED, file not changed: {e}"
    result = dict(zip(english, fixed))
    bad = [k for k, v in result.items() if not v.strip() or not sarvam.in_script(v, code)]
    if bad:
        return f"{code} FAILED, file not changed: {bad}"
    (folder / f"{code}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n")
    return f'{code} ok ({left} by Mayura): {result["verdict_scam"]} | {result["check"]} | {result["speak"]}'


codes = sys.argv[1:] or [c for c in sarvam.LANGUAGES if c != "en-IN"]
with ThreadPoolExecutor(5) as pool:
    lines = list(pool.map(translate, codes))
print("\n".join(lines))
sys.exit(any("FAILED" in line for line in lines))
