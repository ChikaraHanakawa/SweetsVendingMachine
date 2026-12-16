"""Notion に「メンバー」と「利用記録」の表を作り，.env に書く ID を表示する（最初に 1 回だけ使う）．

使い方:
    uv run python tools/setup_notion.py "<表を置く Notion ページの URL>"

先に .env に NOTION_TOKEN を書き，そのページをインテグレーションに接続しておく．
"""
import re
import sys

from dotenv import dotenv_values
from notion_client import Client

from vending.config import PROJECT_ROOT
from vending.notion_sync import (
    MEMBER_ID, MEMBER_NAME, USAGE_DAY, USAGE_ID, USAGE_LANE, USAGE_TIME,
)

TABLES = {
    "NOTION_MEMBERS_ID": ("自販機メンバー", {MEMBER_NAME: {"title": {}}, MEMBER_ID: {"rich_text": {}}}),
    "NOTION_USAGE_ID": ("自販機の利用記録", {
        USAGE_ID: {"title": {}},
        USAGE_DAY: {"date": {}},
        USAGE_TIME: {"date": {}},
        USAGE_LANE: {"number": {}},
    }),
}


def page_id(url: str) -> str:
    """URL の ? より前の，末尾 32 桁の 16 進数がページの ID．"""
    found = re.search(r"[0-9a-f]{32}$", url.split("?")[0].replace("-", ""))
    if not found:
        sys.exit(f"ページの URL ではないようです: {url}")
    return found.group()


def main() -> None:
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    parent = page_id(sys.argv[1])
    token = dotenv_values(PROJECT_ROOT / ".env").get("NOTION_TOKEN")
    if not token:
        sys.exit(".env に NOTION_TOKEN がありません")
    client = Client(auth=token)
    print("次の 2 行を .env に追記してください:")
    for key, (title, properties) in TABLES.items():
        db = client.databases.create(
            parent={"type": "page_id", "page_id": parent},
            title=[{"type": "text", "text": {"content": title}}],
            initial_data_source={"properties": properties},
        )
        print(f"{key}={db['data_sources'][0]['id']}")


if __name__ == "__main__":
    main()
