"""Synthetic paired Japanese examples. Only --online contacts the configured endpoint."""

import asyncio
import sys

from agentic_ime.service import httpx, predict, preview

cases = """kaku 書く 手紙を 名前を コードを 仕様を 原稿を
kaku 描く 風景を 絵を 曲線を 肖像画を イラストを
kousei 構成 システムの 文章の ネットワークの 家族の チームの
kousei 校正 原稿の 誤字の 印刷前の 文字の ゲラの
sanka 参加 イベントに 会議に 研修に 交流会に 大会に
sanka 酸化 鉄の 金属の 脂質の 銅の 油の
henkan 変換 文字を 形式を 単位を 画像を 音声を
henkan 返還 土地を 領土を 保証金を 敷金を 借地を
kikan 期間 募集の 契約の 保証の 開催の 有効な
kikan 機関 公共の交通 政府の行政 国際的な研究 専門の医療 民間の金融
taishou 対象 調査の 割引の 課税の 補助の 検査の
taishou 対称 左右 上下 点 線 原点について
kaitou 回答 ご質問への アンケートに 問い合わせに 質問に メールで
kaitou 解凍 冷凍肉を 冷凍食品を 圧縮ファイルを ZIPを 自然に
hoshou 保証 品質を 製品の 動作を 身元を 債務を
hoshou 補償 損害を 休業の 被害を 損失を 事故の
kouka 効果 薬の 宣伝の 治療の 節約の 学習の
kouka 硬貨 一円の 五円の 百円の 外国の 珍しい記念
seika 成果 研究の 努力の 練習の 仕事の 研修の
seika 生花 花瓶に飾る 毎朝仕入れる 造花より 祭壇に供える 水を吸う"""


async def run(online):
    total = base = hits = ai = responses = 0
    async with httpx.AsyncClient(trust_env=False) as client:
        for line in cases.splitlines():
            word, target, *contexts = line.split()
            keys = [dict(key_code=ord(c)) for c in word]
            rows = preview(keys)
            for ctx in contexts:
                total += 1
                base += rows[0] == target
                hits += target in rows
                first = rows[0]
                if online:
                    try:
                        result = await asyncio.wait_for(
                            predict(
                                client,
                                dict(
                                    task="rerank", keys=keys, reading=word, context=ctx
                                ),
                            ),
                            1.5,
                        )
                        first = result["candidates"][result["value"][0]]
                        responses += 1
                    except Exception:
                        pass
                    await asyncio.sleep(2.1)
                ai += first == target
    print("total", total, "Mozc top1", base, "top10", hits)
    if online:
        print("AI responses", responses, "top1 including fallback", ai)


if __name__ == "__main__":
    asyncio.run(run("--online" in sys.argv))
