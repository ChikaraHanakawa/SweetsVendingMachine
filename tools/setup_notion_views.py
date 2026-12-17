"""Notion の「自販機の利用記録」に，週ごと・月ごと・カレンダーのビュー（見せ方）を足す．

使い方:
    uv run python tools/setup_notion_views.py

.env の NOTION_TOKEN と NOTION_USAGE_ID を使う．同じ名前のビューがあれば作らないので，何度実行してもよい．
"""
import sys

from dotenv import dotenv_values
from notion_client import Client
from notion_client.helpers import collect_paginated_api

from vending.config import PROJECT_ROOT
from vending.notion_sync import USAGE_DAY, USAGE_LANE, USAGE_NAME, USAGE_TIME

NOTION_VERSION = "2026-03-11"  # ビューの API が使える版


def make_views(ids: dict[str, str]) -> list[dict]:
    """作るビュー．ids は列名 → 列の ID．先頭に 1 つずつ足すので，並べたい順の逆に書く．"""
    def columns(*names: str) -> list[dict]:
        return [{"property_id": ids[name], "visible": name in names}
                for name in (USAGE_NAME, USAGE_TIME, USAGE_LANE, USAGE_DAY)]

    def grouped(name: str, unit: str) -> dict:
        return {
            "name": name,
            "type": "table",
            "sorts": [{"property": USAGE_TIME, "direction": "descending"}],
            "configuration": {
                "type": "table",
                "properties": columns(USAGE_NAME, USAGE_TIME, USAGE_LANE),
                "group_by": {
                    "type": "date",
                    "property_id": ids[USAGE_DAY],
                    "group_by": unit,
                    "sort": {"type": "descending"},  # 新しい週・月が上
                    "hide_empty_groups": True,
                    "start_day_of_week": 1,          # 月曜始まり
                },
            },
        }

    return [
        {
            "name": "カレンダー",
            "type": "calendar",
            "configuration": {
                "type": "calendar",
                "date_property_id": ids[USAGE_DAY],
                "view_range": "month",
                "properties": columns(USAGE_NAME),
            },
        },
        grouped("月ごと", "month"),
        grouped("週ごと", "week"),
    ]


def add_views(token: str, usage_id: str) -> None:
    client = Client(auth=token, notion_version=NOTION_VERSION)
    source = client.data_sources.retrieve(usage_id)
    database_id = source["parent"]["database_id"]
    ids = {name: prop["id"] for name, prop in source["properties"].items()}
    refs = collect_paginated_api(client.views.list, database_id=database_id)
    existing = {client.views.retrieve(ref["id"])["name"] for ref in refs}
    for view in make_views(ids):
        if view["name"] in existing:
            print(f"もうあります: {view['name']}")
            continue
        client.views.create(
            database_id=database_id, data_source_id=usage_id, position={"type": "start"}, **view
        )
        print(f"作りました: {view['name']}")


def main() -> None:
    env = dotenv_values(PROJECT_ROOT / ".env")
    if not env.get("NOTION_TOKEN") or not env.get("NOTION_USAGE_ID"):
        sys.exit(".env に NOTION_TOKEN と NOTION_USAGE_ID を書いてください")
    add_views(env["NOTION_TOKEN"], env["NOTION_USAGE_ID"])


if __name__ == "__main__":
    main()
