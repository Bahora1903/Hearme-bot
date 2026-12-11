"""Unified loading indicators (top chat action + bottom progress card) and safe message editing."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager, suppress

from aiogram import Bot
from aiogram.enums import ChatAction
from aiogram.exceptions import TelegramBadRequest, TelegramRetryAfter
from aiogram.types import InlineKeyboardMarkup, Message


async def safe_edit_or_answer(
    message: Message,
    text: str,
    *,
    reply_markup: InlineKeyboardMarkup | None = None,
    parse_mode: str | None = "HTML",
    edit: bool = True,
    disable_web_page_preview: bool = True,
) -> Message:
    """Edit a message in-place when possible; fall back to sending a new message."""
    if edit:
        try:
            edited = await message.edit_text(
                text,
                reply_markup=reply_markup,
                parse_mode=parse_mode,
                disable_web_page_preview=disable_web_page_preview,
            )
            if isinstance(edited, Message):
                return edited
            return message
        except TelegramBadRequest as exc:
            low = str(exc).lower()
            if "message is not modified" in low:
                return message
            # Message might be a media caption or too old to edit as text -> send new message
        except Exception:
            pass

    return await message.answer(
        text,
        reply_markup=reply_markup,
        parse_mode=parse_mode,
        disable_web_page_preview=disable_web_page_preview,
    )


class LoadingIndicator:
    """Displays both a top Telegram chat action and a bottom live status message."""

    _STAGE_BARS: dict[int, str] = {
        1: "▰▱▱",
        2: "▰▰▱",
        3: "▰▰▰",
    }
    _PULSE_ICONS: tuple[str, ...] = ("⏳", "⌛️")
    _DOTS: tuple[str, ...] = ("…", ".", "..", "...")

    def __init__(
        self,
        *,
        bot: Bot | None,
        chat_id: int,
        title: str,
        subtitle: str = "",
        chat_action: ChatAction | str = ChatAction.TYPING,
        reply_to_message: Message | None = None,
        message_thread_id: int | None = None,
        show_status_message: bool = True,
        animate: bool = True,
    ) -> None:
        self._bot = bot or (reply_to_message.bot if reply_to_message else None)
        self._chat_id = chat_id
        self._title = title
        self._subtitle = subtitle
        self._chat_action = str(chat_action.value if isinstance(chat_action, ChatAction) else chat_action)
        self._reply_to = reply_to_message
        self._thread_id = message_thread_id or (
            reply_to_message.message_thread_id if reply_to_message else None
        )
        self._show_status = show_status_message
        self._animate = animate

        self._stage = 1
        self._tick = 0
        self._status_msg: Message | None = None
        self._closed = False
        self._resolved = False
        self._lock = asyncio.Lock()
        self._action_task: asyncio.Task[None] | None = None
        self._anim_task: asyncio.Task[None] | None = None

    def _render(self, *, frame: int = 0) -> str:
        icon = self._PULSE_ICONS[frame % len(self._PULSE_ICONS)]
        bar = self._STAGE_BARS.get(self._stage, "▰▱▱")
        if self._subtitle:
            dots = self._DOTS[frame % len(self._DOTS)] if frame > 0 else ""
            sub_clean = self._subtitle.rstrip(".…")
            return f"{icon} <b>{self._title}</b>\n<code>{bar}</code> <i>{sub_clean}{dots}</i>"
        return f"{icon} <b>{self._title}</b>\n<code>{bar}</code>"

    async def start(self) -> None:
        if self._bot is not None:
            with suppress(Exception):
                await self._bot.send_chat_action(
                    chat_id=self._chat_id,
                    action=self._chat_action,
                    message_thread_id=self._thread_id,
                )
            self._action_task = asyncio.create_task(self._chat_action_loop())

        if self._show_status:
            text = self._render(frame=0)
            with suppress(Exception):
                if self._reply_to is not None:
                    self._status_msg = await self._reply_to.reply(text, parse_mode="HTML")
                elif self._bot is not None:
                    self._status_msg = await self._bot.send_message(
                        chat_id=self._chat_id,
                        text=text,
                        parse_mode="HTML",
                        message_thread_id=self._thread_id,
                    )
            if self._animate and self._status_msg is not None:
                self._anim_task = asyncio.create_task(self._animation_loop())

    async def _chat_action_loop(self) -> None:
        while not self._closed:
            try:
                await asyncio.sleep(4.5)
            except asyncio.CancelledError:
                break
            if self._closed:
                break
            if self._bot is not None:
                with suppress(Exception):
                    await self._bot.send_chat_action(
                        chat_id=self._chat_id,
                        action=self._chat_action,
                        message_thread_id=self._thread_id,
                    )

    async def _animation_loop(self) -> None:
        # Cap idle animation edits to avoid FloodWait on long downloads.
        max_ticks = 4
        while not self._closed and not self._resolved and self._tick < max_ticks:
            try:
                await asyncio.sleep(3.0)
            except asyncio.CancelledError:
                break
            if self._closed or self._resolved:
                break
            self._tick += 1
            async with self._lock:
                if self._closed or self._resolved or self._status_msg is None:
                    break
                try:
                    await self._status_msg.edit_text(
                        self._render(frame=self._tick),
                        parse_mode="HTML",
                    )
                except TelegramRetryAfter:
                    break
                except TelegramBadRequest as exc:
                    if "message is not modified" not in str(exc).lower():
                        break
                except Exception:
                    break

    async def set_stage(
        self,
        stage: int,
        subtitle: str | None = None,
        *,
        title: str | None = None,
        chat_action: ChatAction | str | None = None,
    ) -> None:
        """Advance progress stage (1..3) and optionally switch top chat action."""
        if chat_action is not None:
            self._chat_action = str(
                chat_action.value if isinstance(chat_action, ChatAction) else chat_action
            )
            if self._bot is not None and not self._closed:
                with suppress(Exception):
                    await self._bot.send_chat_action(
                        chat_id=self._chat_id,
                        action=self._chat_action,
                        message_thread_id=self._thread_id,
                    )

        async with self._lock:
            if self._closed or self._resolved:
                return
            self._stage = max(1, min(3, stage))
            if title is not None:
                self._title = title
            if subtitle is not None:
                self._subtitle = subtitle
            if self._status_msg is not None:
                with suppress(Exception):
                    await self._status_msg.edit_text(
                        self._render(frame=0),
                        parse_mode="HTML",
                    )

    async def finish_with_text(
        self,
        text: str,
        *,
        reply_markup: InlineKeyboardMarkup | None = None,
        parse_mode: str | None = "HTML",
        disable_web_page_preview: bool = True,
    ) -> Message | None:
        """Replace the bottom status message in-place with the final response."""
        await self._stop_background_tasks()
        async with self._lock:
            self._resolved = True
            if self._status_msg is not None:
                try:
                    edited = await self._status_msg.edit_text(
                        text,
                        reply_markup=reply_markup,
                        parse_mode=parse_mode,
                        disable_web_page_preview=disable_web_page_preview,
                    )
                    return edited if isinstance(edited, Message) else self._status_msg
                except Exception:
                    with suppress(Exception):
                        await self._status_msg.delete()
                    self._status_msg = None

            if self._reply_to is not None:
                return await self._reply_to.reply(
                    text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode,
                    disable_web_page_preview=disable_web_page_preview,
                )
            if self._bot is not None:
                return await self._bot.send_message(
                    chat_id=self._chat_id,
                    text=text,
                    reply_markup=reply_markup,
                    parse_mode=parse_mode,
                    message_thread_id=self._thread_id,
                    disable_web_page_preview=disable_web_page_preview,
                )
            return None

    async def fail(
        self,
        text: str,
        *,
        reply_markup: InlineKeyboardMarkup | None = None,
        parse_mode: str | None = "HTML",
    ) -> Message | None:
        """Edit the status message into an error message and keep it visible."""
        return await self.finish_with_text(
            text,
            reply_markup=reply_markup,
            parse_mode=parse_mode,
        )

    async def dismiss(self) -> None:
        """Stop tasks and delete the temporary status message (e.g. after sending media)."""
        await self._stop_background_tasks()
        async with self._lock:
            if self._resolved:
                return
            self._resolved = True
            if self._status_msg is not None:
                with suppress(Exception):
                    await self._status_msg.delete()
                self._status_msg = None

    async def _stop_background_tasks(self) -> None:
        self._closed = True
        for task in (self._anim_task, self._action_task):
            if task is not None and not task.done():
                task.cancel()
                with suppress(asyncio.CancelledError, Exception):
                    await task
        self._anim_task = None
        self._action_task = None


@asynccontextmanager
async def loading_indicator(
    *,
    chat_id: int,
    title: str,
    subtitle: str = "",
    chat_action: ChatAction | str = ChatAction.TYPING,
    bot: Bot | None = None,
    reply_to_message: Message | None = None,
    message_thread_id: int | None = None,
    show_status_message: bool = True,
    animate: bool = True,
) -> AsyncIterator[LoadingIndicator]:
    """Context manager showing top chat action + bottom live status card."""
    loader = LoadingIndicator(
        bot=bot,
        chat_id=chat_id,
        title=title,
        subtitle=subtitle,
        chat_action=chat_action,
        reply_to_message=reply_to_message,
        message_thread_id=message_thread_id,
        show_status_message=show_status_message,
        animate=animate,
    )
    await loader.start()
    try:
        yield loader
    finally:
        await loader.dismiss()
