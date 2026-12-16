"""VOICEVOX（ずんだもん）で database/wav/ の音声をまとめて作る．

使い方:
    docker run -d --rm --name voicevox -p 127.0.0.1:50021:50021 voicevox/voicevox_engine:cpu-latest
    uv run python tools/make_voices.py            # 全部作る
    uv run python tools/make_voices.py dispensed  # 1 つだけ作り直す

音声: VOICEVOX:ずんだもん
"""
import json
import sys
import urllib.parse
import urllib.request
from pathlib import Path

ENGINE = "http://127.0.0.1:50021"
OUT_DIR = Path(__file__).resolve().parent.parent / "database" / "wav"

# ずんだもんのスタイル ID（ENGINE/speakers で一覧が見られる）
NORMAL, AMAAMA, NAMIDAME = 3, 1, 76

# ファイル名: (セリフ, スタイル)．ファイル名はアプリが決めているので変えない
LINES = {
    "reg_student":     ("いらっしゃいなのだ！お菓子を選んでね", AMAAMA),
    "not_reg_student": ("登録されていないのだ", NORMAL),
    "error_student":   ("もう一度かざしてほしいのだ", NORMAL),
    "already_used":    ("今日はもう受け取ったのだ", NORMAL),
    "sold_out":        ("ぜんぶ売り切れなのだ", NAMIDAME),
    "dispensed":       ("どうぞなのだ！", AMAAMA),
    "dispense_error":  ("うまく出せなかったのだ。もう一度かざしてね", NAMIDAME),
    "good_children":   ("良い子は帰る時間なのだ。気をつけて帰るのだ", NORMAL),
}


def post(path: str, params: dict, body: bytes = b"") -> bytes:
    url = f"{ENGINE}{path}?{urllib.parse.urlencode(params)}"
    req = urllib.request.Request(url, data=body, method="POST",
                                 headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=60) as res:
        return res.read()


def make(name: str) -> None:
    text, style = LINES[name]
    query = json.loads(post("/audio_query", {"text": text, "speaker": style}))
    query["outputSamplingRate"] = 48000   # Pi のスピーカー（48 kHz）に合わせる
    query["prePhonemeLength"] = 0.6       # 頭の無音（秒）．Pi で音の出だしが欠けるのを防ぐ
    wav = post("/synthesis", {"speaker": style}, json.dumps(query).encode())
    path = OUT_DIR / f"{name}.wav"
    path.write_bytes(wav)
    print(f"{path.relative_to(OUT_DIR.parent.parent)}  「{text}」")


def main() -> None:
    names = sys.argv[1:] or list(LINES)
    unknown = [n for n in names if n not in LINES]
    if unknown:
        sys.exit(f"知らない名前です: {unknown}（使える名前: {list(LINES)}）")
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for name in names:
        make(name)


if __name__ == "__main__":
    main()
