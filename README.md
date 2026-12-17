# SweetsVendingMachine-研究室菓子自販機システム

PaSoRi（RC-S380）で学生証（FeliCa）を読み取って利用者を認証し，研究室の菓子を払い出す自動販売機です．
利用は一人一日一個．払い出しにあわせてずんだもんの音声を再生し，21:30 に退室を促すチャイムを鳴らします．

Raspberry Pi 側は Python（GUI は PySide6 + QML），モータの制御は Arduino が行います．

## 構成

### 全体構成

![全体構成](assets/SystemConfigurationDiagram.png)

### ソフトウェア構成（`vending/`）

![ソフトウェア構成](docs/diagrams/software.svg)

### 画面の状態遷移

![画面の状態遷移](docs/diagrams/state.svg)

## 動作環境

- Raspberry Pi 5 + Ubuntu 24.04，タッチパネル，スピーカー，PaSoRi RC-S380，Arduino
- Python 3.12（[uv](https://docs.astral.sh/uv/) で管理）
- 筐体は [`hardware/`](hardware/) を参照

## セットアップ

```bash
pip install uv
uv sync
sudo apt install ffmpeg   # 退室チャイムの曲を wav にする

# USB の権限（PaSoRi・Arduino）．反映には再ログインが必要
echo 'SUBSYSTEM=="usb", ATTRS{idVendor}=="054c", ATTRS{idProduct}=="06c1", MODE="0666", GROUP="plugdev"' \
    | sudo tee /etc/udev/rules.d/99-pasori.rules
sudo udevadm control --reload-rules && sudo udevadm trigger
sudo usermod -aG plugdev,dialout $USER

# 設定ファイル
cp config.example.toml config.toml
```

`config.toml` の主な項目:

| 項目 | 内容 |
|---|---|
| `[app] admin_ids` | 管理者の学籍番号．Notion と同期するときは，メンバー表の「管理者」にチェックした人も管理者になる（かざすと管理画面．在庫の調整，今日の受け取りの取り消し，カードの登録，音声・状態・ログの確認．メンバーでもある人は，お菓子を受け取るか管理画面を開くかを選ぶ） |
| `[serial] enabled` | `true`: Arduino で払い出す / `false`: ダミー |
| `[chime] time` | 退室チャイムの時刻．Notion の「退室チャイムの曲」で「使う」にした曲から，日替わりで 1 曲の最初の 60 秒を流す（曲が無ければずんだもんの声） |
| `[notion] enabled` | `true`: メンバーと利用記録を Notion と同期する |
| `[[lanes]]` | レーンごとの番号・名前・容量 |

Notion と同期するときは，`.env` に `NOTION_TOKEN`・`NOTION_MEMBERS_ID`・`NOTION_USAGE_ID`（退室チャイムの曲も使うなら `NOTION_CHIME_ID`）を書きます（表は `tools/setup_notion.py` で作ります）．
退室チャイムの曲は，Notion に貼った YouTube の URL から [yt-dlp](https://github.com/yt-dlp/yt-dlp) で前もって取得します（研究室内で流すためのもの）．
学籍番号は Notion に置きません．Notion の「自販機メンバー」に氏名を書くと，本人が初めて学生証をかざしたときに，自分の名前を選んで登録できます（管理画面の「カード」で，確認・取り消し・代わりの登録ができます）．「管理者」にチェックした人は自分では選べないので，管理画面の「カード」で登録します．
利用記録は手元の CSV に書いてから Notion に送るので，ネットワークが切れても動きます．

`database/` に置くもの（`wav/` 以外は Git 管理外）:

| ファイル | 内容 |
|---|---|
| `member.csv` | メンバー一覧（`学籍番号,氏名`）．手で作る（Notion と同期しないときだけ使う） |
| `cards.csv` | 学籍番号と Notion のメンバーの対応．カードを登録すると作られる（消えると登録し直しになる） |
| `wav/*.wav` | 音声（VOICEVOX:ずんだもん）．`tools/make_voices.py` で作る．Git 管理 |
| `member_cache.csv`・`usage_pending.csv` | Notion から取り込んだメンバー・Notion に未送信の利用記録．自動で作られる |
| `usage.csv`・`inventory.json`・`vending.log` | 利用記録・在庫・ログ．自動で作られる |
| `chime/` | Notion から取得した退室チャイムの曲（最初の 60 秒の wav）．自動で作られる |

## 実行・テスト

```bash
uv run vending     # 起動（Ctrl+C か，管理画面の「アプリ終了」で終了）
uv run pytest      # テスト
```

## 自動起動（Raspberry Pi）

```bash
mkdir -p ~/.config/systemd/user
cp deploy/vending.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now vending.service
```

## ディレクトリ構成

```
vending/          Raspberry Pi 側のアプリ（uv run vending）
tests/            テスト（uv run pytest）
deploy/           自動起動の設定（systemd）
tools/            音声の生成（make_voices.py），Notion の表の作成（setup_notion.py）
assets/           全体構成の図
docs/diagrams/    ソフトウェア構成・状態遷移の図（.drawio が元データ，.svg は書き出し）
hardware/         筐体（3D プリント部品）
database/         メンバー・記録・ログ（Git 管理外），音声 wav/（Git 管理）
```

## クレジット

音声: VOICEVOX:ずんだもん
