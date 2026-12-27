# AI サービスの起動と利用量

## 手動起動と systemd

設定画面でHTTPSのAPIベースURL（/v1 等を含む）とモデルを指定。APIキーは AGENTIC_IME_API_KEY で指定する。キーがある環境から設定画面かエンジンを起動するとサービスを自動起動し、すでに動いている場合は再利用する。1Password Environment に同名の変数を用意する場合のフォアグラウンド起動例は以下。systemdとの二重起動は避ける。

```sh
op run --environment YOUR_ENVIRONMENT -- "$PWD/.venv/bin/python" service.py
```

systemdを使う場合はユーザーサービスのExecStartを上記相当の絶対パスで設定し、認証可能なセッションで systemctl --user start agentic-ime を実行する。設定画面の接続テストは保存済みの送信先に「こんにちは」を送る。

OpenCode Go の場合、保存先が https://opencode.ai/inference/go/openai/v1 と完全一致するときだけ、AGENTIC_IME_API_KEY が空なら OPENCODE_API_KEY を使用する。キーがあるシェルで ./preferences.py を起動する。systemd はシェルの環境変数を自動継承しない。

生成したユニットを使う場合のみ、以下を実行します。ユニットにはキーを埋め込まず、起動時に認証情報を渡せるようにしてください。

```sh
systemctl --user link "$PWD/.build/agentic-ime.service"
systemctl --user daemon-reload
systemctl --user start agentic-ime.service
systemctl --user status agentic-ime.service
```

[操作ガイドの利用量と料金](usage.md#利用量と料金) · [セットアップに戻る](setup.md)
