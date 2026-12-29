![Agentic IME for Ubuntu — Space で Mozc 変換、Ctrl + Space で AI 変換](docs/images/agentic-ime.png)

# Agentic IME

**いつもの入力欄で、かな漢字変換から文章の推敲まで。**

Agentic IME は Ubuntu 向けの日本語入力ソフトです。普段は端末内の Mozc で変換し、文章を整えたいときは入力中の文や選択した下書きを AI に渡せます。自分の `SKILL.md` を登録すれば、よく使う編集ルールを変換メニューから呼び出せます。

[セットアップ](docs/setup.md) · [操作ガイド](docs/usage.md) · [サンプル Skill](examples/skills/concise/SKILL.md) · [開発ガイド](docs/development.md)

## 入力欄で文章を整える

たとえば、会議を欠席する連絡を書くとき。下書きを選択して <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd> を押し、「丁寧な文章」を選びます。

| 下書き | 提案例 |
| --- | --- |
| あした会議出れない、ごめん | 申し訳ありませんが、明日の会議には出席できません。 |

提案を読んで、<kbd>Enter</kbd> で選択した文を置き換えます。元の文を残すなら <kbd>Esc</kbd> で取り消せます。

### 自分の編集ルールをメニューに追加する

設定画面の「Skills」で [サンプルの SKILL.md](examples/skills/concise/SKILL.md) を「添削」として登録すると、日時や数字を残しながら下書きを短くできます。文章の評価だけを別ウィンドウで読むこともできます。

| AI 変換メニュー | Skills サブメニュー |
| :---: | :---: |
| ![選択文に対して丁寧な文章、英訳、続きを補うなどを選べる変換メニュー](docs/images/menu.png) | ![登録した X 投稿作成を選んだ状態。指示書と入力を送信する旨が表示されている](docs/images/skills.png) |

Ubuntu の GTK 入力欄で撮影した実際の画面です。「X投稿作成」は登録例で、表示項目は設定によって変わります。投稿の公開は行いません。

## はじめる

対象は **Ubuntu 24.04 / IBus / Linux 版 Mozc** です。通常のかな漢字変換は API キーなしで使えます。

1. [セットアップガイド](docs/setup.md) に沿って必要なパッケージと `uv` を準備し、リポジトリ直下で `bash setup.sh` を実行します。
2. 生成された設定を IBus に登録し、再ログイン後に Ubuntu の入力ソースで「日本語」から「Agentic IME」を追加します。
3. AI を使う場合は `./preferences.py` で送信先とモデルを設定し、[AI サービスを起動](docs/setup.md#4-任意で-ai-を有効にする)します。

> [!IMPORTANT]
> AI 変換では対象の文章を、Skills では指示書の本文も設定先の API に送信します。文脈送信は初期設定でオフです。有効にすると AI ON の欄で AI 変換・精密変換に直前の確定文を最大 80 文字追加します。自動補完を有効にすると、確定した文章も直近 150 文字まで送ります。送信済みの内容は取り消せないため、機密情報には使わないでください。

## キーボード操作

| キー | 動作 |
| --- | --- |
| <kbd>Shift</kbd> + <kbd>Space</kbd> | 日本語入力と直接入力を切り替える。Mozc の候補一覧では前の候補に移動 |
| <kbd>Space</kbd> | Mozc でかな漢字変換。[ユーザー辞書と技術用語を優先](docs/usage.md#space-と辞書の優先順位) |
| <kbd>Ctrl</kbd> + <kbd>Space</kbd> | 未確定文字または選択文を AI で変換 |
| <kbd>Ctrl</kbd> + <kbd>Shift</kbd> + <kbd>Space</kbd> | 変換メニューを開く。開くだけでは送信しない |
| <kbd>Enter</kbd> / <kbd>Esc</kbd> | AI 提案を採用 / 取り消し |

## さらに詳しく

- [操作ガイド](docs/usage.md) — 選択文の再変換、Skills、自動補完、利用量
- [AI サービスの設定](docs/provider.md) — OpenCode Go、1Password、systemd
- [開発ガイド](docs/development.md) — コードの配置、テスト、Mozc との通信
- [仕組みを図で読む](docs/architecture.html) — HTML をダウンロードしてブラウザで開くと、オフラインで読めます。

現在は試作段階です。Mozc の内部通信を利用しているため、バージョンによっては動作しません。選択文の置き換えにはアプリ側の対応が必要です。Windows と macOS には対応していません。
