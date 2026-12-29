# Ubuntu 24.04 で使う

[README](../README.md) · [操作ガイド](usage.md)

## 1. パッケージを準備する

デスクトップの一般ユーザーで作業します。リポジトリは長く使う場所に置き、以下はすべてリポジトリ直下で実行してください。登録ファイルには絶対パスが入ります。

```sh
sudo apt update
sudo apt install ibus ibus-mozc python3 python3-gi gir1.2-ibus-1.0 gir1.2-gtk-4.0 gir1.2-adw-1 curl xz-utils dbus-daemon
uv --version
```

`uv` がなければ [uv のインストール手順](https://docs.astral.sh/uv/getting-started/installation/) に従い、シェルで利用できるようにしてください。

## 2. ビルドして確認する

```sh
bash setup.sh
env -u DISPLAY -u WAYLAND_DISPLAY dbus-run-session -- .venv/bin/python -m unittest discover -s tests
```

セットアップは Debian 配布の Mozc ソースを取得して SHA-256 を照合し、Python の通信コードを生成します。専用の仮想環境は Ubuntu の Python とシステムの GI バインディングを使います。セットアップに sudo は使いません。

## 3. IBus に登録する

```sh
sudo install -m 644 .build/agentic.xml /usr/share/ibus/component/agentic.xml
```

ログアウトして再ログインします。Ubuntu の「設定」で「キーボード」を開き、入力ソースの追加から「日本語」「Agentic IME」の順で選びます。従来の Mozc も残しておくと切り戻せます。

テキストエディタで Agentic IME に切り替え、`ashita` を打って Space で「明日」を選び、Enter で確定します。Shift+Space で直接入力になることも確認してください。

## 4. 任意で AI を有効にする

`./preferences.py` で送信先の HTTPS ベース URL とモデル名を確認して保存します。初期値は `https://api.openai.com/v1` と `gpt-4.1-mini` です。サービスが URL に `/chat/completions` を追加します。

初回は別の Bash 端末で以下を実行し、起動したままにします。キーの入力は表示されません。

```bash
(
  read -rsp 'API key: ' AGENTIC_IME_API_KEY
  echo
  export AGENTIC_IME_API_KEY
  .venv/bin/python service.py
)
```

接続テストは「こんにちは」を送信します。API 利用料が発生する場合があります。すでにサービスが動いている場合はそちらが使われます。キー変更時は以前のプロセスを停止してから起動してください。[別の起動方法](provider.md)

## 困ったときは

- **入力ソースに出ない** — `ibus list-engine | grep agentic-ime` で確認します。移動後は新しい場所でセットアップと登録をやり直し、再ログインしてください。
- **Mozc 接続エラー** — `/usr/lib/mozc/mozc_server` の存在と `apt policy mozc-server` でバージョンを確認します。通信定義は 2.28.4715.102 を基準にしています。
- **AI メニューが開かない** — 日本語入力に戻し、未確定文字か選択文を用意します。アプリやデスクトップ側が同じキーを使っていないか確認してください。選択情報を通知しないアプリでは未確定文字を使います。

## 更新と削除

更新時は設定画面を閉じ、コード更新後に手順 2 と 3 を繰り返します。常駐サービスも再起動します。systemd 管理なら `systemctl --user restart agentic-ime.service` を使います。登録先が変わらないコード変更だけなら、入力を確定してから `ibus restart` でエンジンを読み直せます。

削除時は別の入力ソースに切り替え、設定から Agentic IME を外します。手動起動ならその端末で Ctrl+C、systemd 管理なら `systemctl --user disable --now agentic-ime.service` で停止します。登録した `/usr/share/ibus/component/agentic.xml` を削除し、再ログインします。設定と利用量は標準では `~/.config/agentic-ime/` に残ります。

### 端末から設定画面が開かない場合

Ubuntu のデスクトップにログインした状態で `./preferences.py --desktop` を実行すると、systemd のユーザーセッションから設定を開きます。端末を閉じても画面は残ります。端末固有の API キーは引き継がないため、予測サービスを先に起動してください。
