"""data/ のJSONファイルを、DMに置いたメッセージへバックアップする。

Render などファイルが再起動で消える場所でも、注文データやAIの学習データが残るようにする。
- 起動時：手元にファイルがなければ、DMの最新バックアップから戻す
- 変更後：少し待ってから、DMのバックアップメッセージを最新の内容に書き換える
"""

import asyncio
import io
import logging
import os

import discord

logger = logging.getLogger(__name__)

FILE_PREFIX = "bot-data-"        # 添付ファイル名の頭（Nuke対策のバックアップと区別する）
HISTORY_LIMIT = 200              # 起動時にさかのぼるDMの件数
SAVE_DELAY_SECONDS = 30          # 変更からバックアップまで待つ時間（まとめて1回にする）


class DataBackup:
    def __init__(self, bot, user_id, files):
        """files: {"orders": "/path/to/orders.json", ...}"""
        self.bot = bot
        self.user_id = user_id
        self.files = files
        self.message = None
        self.enabled = False     # 読み戻しが終わるまで（失敗したときも）バックアップしない
        self._task = None

    def _attachment_name(self, key):
        return f"{FILE_PREFIX}{key}.json"

    async def _dm_channel(self):
        user = self.bot.get_user(self.user_id) or await self.bot.fetch_user(self.user_id)
        return user.dm_channel or await user.create_dm()

    async def restore(self):
        """手元にないファイルを、DMの最新バックアップから戻す。戻したファイルの名前を返す。"""
        restored = []
        try:
            dm = await self._dm_channel()
            names = {self._attachment_name(key): key for key in self.files}
            async for message in dm.history(limit=HISTORY_LIMIT):
                if message.author.id != self.bot.user.id:
                    continue
                found = [a for a in message.attachments if a.filename in names]
                if not found:
                    continue
                # 新しい順に見るので、最初に見つけたものが最新
                self.message = message
                for attachment in found:
                    path = self.files[names[attachment.filename]]
                    if os.path.exists(path):
                        continue
                    data = await attachment.read()
                    os.makedirs(os.path.dirname(path), exist_ok=True)
                    tmp = path + ".tmp"
                    with open(tmp, "wb") as f:
                        f.write(data)
                    os.replace(tmp, path)
                    restored.append(names[attachment.filename])
                break
        except Exception as error:  # 読み戻せないときは、古いバックアップを上書きしないよう止めておく
            logger.error("データのバックアップを読み戻せませんでした（今回はバックアップしません）: %s", error)
            return restored
        self.enabled = True
        if restored:
            logger.info("DMのバックアップからデータを戻しました: %s", ", ".join(restored))
        elif self.message is None:
            logger.info("DMにデータのバックアップはまだありません。")
        return restored

    def schedule(self):
        """データを書き換えたあとに呼ぶ。少し待ってからまとめてバックアップする。"""
        if not self.enabled:
            return
        if self._task is not None and not self._task.done():
            return
        try:
            self._task = asyncio.get_running_loop().create_task(self._delayed_upload())
        except RuntimeError:
            pass  # イベントループの外（起動前）では何もしない

    async def _delayed_upload(self):
        await asyncio.sleep(SAVE_DELAY_SECONDS)
        try:
            await self.upload()
        except Exception as error:
            logger.error("データのバックアップに失敗しました: %s", error)

    def _make_files(self):
        files = []
        for key, path in self.files.items():
            try:
                with open(path, "rb") as f:
                    data = f.read()
            except FileNotFoundError:
                continue
            files.append(discord.File(io.BytesIO(data), filename=self._attachment_name(key)))
        return files

    async def upload(self):
        files = self._make_files()
        if not files:
            return
        content = (
            "💾 **Botのデータのバックアップ**（注文・AIの学習データ）\n"
            "※ このメッセージは消さないでください（Bot再起動後の復元に使います）"
        )
        if self.message is not None:
            try:
                await self.message.edit(content=content, attachments=files)
                return
            except discord.NotFound:
                self.message = None
            files = self._make_files()  # 一度使ったファイルは読み直す
        dm = await self._dm_channel()
        self.message = await dm.send(content, files=files)
