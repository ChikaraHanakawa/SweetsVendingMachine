"""空の Notion ページに，説明文と「メンバー」「利用記録」「退室チャイムの曲」の表を作り，.env に書く ID を表示する．

使う Notion を替えるときも，新しいページに対してこれを実行する．

使い方:
    uv run python tools/setup_notion.py "<表を置く Notion ページの URL>"
    uv run python tools/setup_notion.py --chime "<ページの URL>"   # 「退室チャイムの曲」の表だけを作る

先に .env に NOTION_TOKEN を書き，そのページをインテグレーションに接続しておく．
"""
import re
import sys

from dotenv import dotenv_values
from notion_client import Client
from notion_client.helpers import collect_paginated_api
from setup_notion_views import add_views

from vending.config import PROJECT_ROOT
from vending.notion_sync import (
    CHIME_TITLE, CHIME_URL, CHIME_USE, MEMBER_ADMIN, MEMBER_NAME,
    USAGE_DAY, USAGE_LANE, USAGE_NAME, USAGE_TIME,
)

CHIME_INTRO = (
    "「退室チャイムの曲」に YouTube の URL を貼って「使う」にチェックすると，退室チャイムの時刻に，"
    "その中から日替わりで 1 曲（最初の 60 秒）を流す（反映は 5 分ほどで．曲が無ければずんだもんの声）"
)

INTRO = [
    "メンバーを足すときは「自販機メンバー」に 1 行 1 人で氏名を書き，自販機の管理画面の「カード」で学生証を登録する",
    "学籍番号はここに書かない（自販機の中だけに保存する）",
    "「管理者」にチェックを入れた人がかざすと，お菓子を受け取るか管理画面を開くかを選べる",
    "「自販機の利用記録」は自販機が自動で書き込む",
    CHIME_INTRO,
    "表の列名は変えない（プログラムが列名で読み書きするため）",
]

# (.env の項目名，見出し，表の名前，列)
TABLES = [
    ("NOTION_MEMBERS_ID", "メンバー", "自販機メンバー", {
        MEMBER_NAME: {"title": {}},
        MEMBER_ADMIN: {"checkbox": {}},
    }),
    ("NOTION_USAGE_ID", "利用記録", "自販機の利用記録", {
        USAGE_NAME: {"title": {}},
        USAGE_DAY: {"date": {}},
        USAGE_TIME: {"date": {}},
        USAGE_LANE: {"number": {}},
    }),
    ("NOTION_CHIME_ID", "退室チャイム", "退室チャイムの曲", {
        CHIME_TITLE: {"title": {}},
        CHIME_URL: {"url": {}},
        CHIME_USE: {"checkbox": {}},
    }),
]


def rich_text(text: str) -> list[dict]:
    return [{"type": "text", "text": {"content": text}}]


def block(kind: str, text: str) -> dict:
    """見出し・箇条書きなどのブロック．"""
    return {"type": kind, kind: {"rich_text": rich_text(text)}}


def page_id(url: str) -> str:
    """URL の ? より前の，末尾 32 桁の 16 進数がページの ID．"""
    found = re.search(r"[0-9a-f]{32}$", url.split("?")[0].replace("-", ""))
    if not found:
        sys.exit(f"ページの URL ではないようです: {url}")
    return found.group()


def main() -> None:
    args = sys.argv[1:]
    only_chime = "--chime" in args
    args = [a for a in args if a != "--chime"]
    if len(args) != 1:
        sys.exit(__doc__)
    parent = page_id(args[0])
    token = dotenv_values(PROJECT_ROOT / ".env").get("NOTION_TOKEN")
    if not token:
        sys.exit(".env に NOTION_TOKEN がありません")
    client = Client(auth=token)

    existing = collect_paginated_api(client.blocks.children.list, block_id=parent)
    if only_chime:
        tables = [table for table in TABLES if table[0] == "NOTION_CHIME_ID"]
        if any(b["type"] == "child_database" and b["child_database"]["title"] == tables[0][2]
               for b in existing):
            sys.exit("このページにはもう「退室チャイムの曲」があります")
        intro = [CHIME_INTRO]
    else:
        if any(b["type"] == "child_database" for b in existing):
            sys.exit("このページにはもう表があります．空のページの URL を指定してください")
        tables, intro = TABLES, INTRO

    client.blocks.children.append(parent, children=[block("bulleted_list_item", t) for t in intro])
    ids = {}
    for key, heading, title, properties in tables:
        client.blocks.children.append(parent, children=[block("heading_2", heading)])
        db = client.databases.create(
            parent={"type": "page_id", "page_id": parent},
            title=rich_text(title),
            is_inline=True,
            initial_data_source={"properties": properties},
        )
        ids[key] = db["data_sources"][0]["id"]
    print("表を作りました．次の行を .env に書いてください:")
    for key, value in ids.items():
        print(f"{key}={value}")
    if "NOTION_USAGE_ID" in ids:
        add_views(token, ids["NOTION_USAGE_ID"])


if __name__ == "__main__":
    main()
