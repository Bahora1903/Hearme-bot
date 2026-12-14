"""Plus subscription (/plus), gifting (/gift), and Telegram Stars payments."""

from __future__ import annotations

import logging
from contextlib import suppress
from datetime import datetime

from aiogram import Bot, F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.fsm.state import State, StatesGroup
from aiogram.types import CallbackQuery, LabeledPrice, Message, PreCheckoutQuery

from bot.config import Settings
from bot.db.models import Subscription
from bot.db.repositories import DatabaseRepository
from bot.keyboards import (
    GiftActionCb,
    PlusPlanCb,
    gift_link_keyboard,
    gift_recipient_keyboard,
    menu_back_keyboard,
    plus_plans_keyboard,
)
from bot.locales import t
from bot.services.payments import build_gift_link, get_plus_plans
from bot.utils.loading import safe_edit_or_answer
from bot.utils.text import escape_html

logger = logging.getLogger(__name__)
router = Router(name="subscription")


class GiftState(StatesGroup):
    choosing_plan = State()
    waiting_recipient = State()


def _format_expiry(expires_at: str | None) -> str:
    if not expires_at:
        return "-"
    try:
        return datetime.fromisoformat(expires_at).strftime("%Y-%m-%d %H:%M UTC")
    except ValueError:
        return expires_at


async def send_plus_menu(
    message: Message,
    repo: DatabaseRepository,
    settings: Settings,
    subscription: Subscription,
    user_id: int,
    lang: str,
    *,
    edit: bool = False,
) -> None:
    if subscription.is_plus:
        status_text = t(
            lang, "plus_status_active", expires=_format_expiry(subscription.expires_at)
        )
    else:
        usage = await repo.get_daily_usage(user_id)
        status_text = t(
            lang,
            "plus_status_free",
            dl=usage.downloads_count,
            dl_limit=settings.free_daily_downloads,
            sh=usage.shazam_count,
            sh_limit=settings.free_daily_shazam,
        )
    await safe_edit_or_answer(
        message,
        t(lang, "plus_description", status=status_text),
        reply_markup=plus_plans_keyboard(lang, settings, mode="self"),
        edit=edit,
    )


async def send_gift_menu(
    message: Message,
    state: FSMContext,
    settings: Settings,
    lang: str,
    *,
    edit: bool = False,
) -> None:
    await state.set_state(GiftState.choosing_plan)
    await safe_edit_or_answer(
        message,
        t(lang, "gift_choose_plan"),
        reply_markup=plus_plans_keyboard(lang, settings, mode="gift"),
        edit=edit,
    )


@router.message(Command("plus"))
async def cmd_plus(
    message: Message,
    state: FSMContext,
    repo: DatabaseRepository,
    settings: Settings,
    subscription: Subscription,
    lang: str = "ru",
) -> None:
    if message.from_user is None:
        return
    await state.clear()
    await send_plus_menu(
        message, repo, settings, subscription, message.from_user.id, lang
    )


@router.message(Command("gift"))
async def cmd_gift(
    message: Message, state: FSMContext, settings: Settings, lang: str = "ru"
) -> None:
    await send_gift_menu(message, state, settings, lang)


async def _fulfill_gift(
    bot: Bot,
    message: Message,
    repo: DatabaseRepository,
    settings: Settings,
    from_user_id: int,
    days: int,
    lang: str,
    *,
    to_user_id: int | None = None,
    to_username: str | None = None,
) -> None:
    if to_user_id is None and to_username:
        existing = await repo.get_user_by_username(to_username)
        if existing is not None:
            to_user_id = existing.user_id

    if to_user_id is not None:
        await repo.create_gift(
            from_user_id=from_user_id,
            days=days,
            to_user_id=to_user_id,
            to_username=to_username,
            activate_immediately=True,
        )
        sub = await repo.get_subscription(to_user_id)
        expiry = _format_expiry(sub.expires_at)
        label = f"@{to_username}" if to_username else str(to_user_id)
        await message.answer(
            t(lang, "gift_sent_direct", recipient=escape_html(label), days=days),
            reply_markup=menu_back_keyboard(lang),
            parse_mode="HTML",
        )
        try:
            rec_settings = await repo.get_user_settings(to_user_id)
            await bot.send_message(
                to_user_id,
                t(rec_settings.language, "gift_received_notify", days=days, expires=expiry),
                parse_mode="HTML",
            )
        except Exception as exc:
            logger.debug("Could not notify gift recipient %s: %s", to_user_id, exc)
    else:
        gift = await repo.create_gift(
            from_user_id=from_user_id,
            days=days,
            to_username=to_username,
            activate_immediately=False,
        )
        link = build_gift_link(settings.bot_username, gift.token)
        await message.answer(
            t(lang, "gift_link_created", days=days, link=link),
            reply_markup=gift_link_keyboard(lang, link),
            parse_mode="HTML",
        )


@router.callback_query(PlusPlanCb.filter())
async def on_plan_selected(
    callback: CallbackQuery,
    callback_data: PlusPlanCb,
    state: FSMContext,
    repo: DatabaseRepository,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    plans = get_plus_plans(settings)
    plan = plans.get(callback_data.plan)
    if plan is None:
        await callback.answer()
        return

    if callback_data.mode == "gift":
        await state.update_data(gift_plan=plan.code, gift_days=plan.days, gift_stars=plan.stars)
        await state.set_state(GiftState.waiting_recipient)
        await safe_edit_or_answer(
            callback.message,
            t(lang, "gift_ask_recipient"),
            reply_markup=gift_recipient_keyboard(lang),
            edit=True,
        )
        await callback.answer()
        return

    if settings.enable_test_payments:
        sub = await repo.activate_plus(callback.from_user.id, plan.days)
        await safe_edit_or_answer(
            callback.message,
            t(
                lang,
                "plus_activated",
                days=plan.days,
                expires=_format_expiry(sub.expires_at),
            ),
            reply_markup=menu_back_keyboard(lang),
            edit=True,
        )
        await callback.answer()
        return

    await callback.message.answer_invoice(
        title=t(lang, "invoice_title", days=plan.days),
        description=t(lang, "invoice_desc", days=plan.days),
        payload=f"plus:{plan.code}:{callback.from_user.id}",
        currency="XTR",
        prices=[LabeledPrice(label=f"Plus {plan.days}d", amount=plan.stars)],
    )
    await callback.answer()


@router.callback_query(GiftActionCb.filter())
async def on_gift_action(
    callback: CallbackQuery,
    callback_data: GiftActionCb,
    state: FSMContext,
    bot: Bot,
    repo: DatabaseRepository,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if callback.message is None or callback.from_user is None:
        await callback.answer()
        return

    if callback_data.action == "cancel":
        await state.clear()
        with suppress(Exception):
            await callback.message.delete()
        await callback.answer()
        return

    data = await state.get_data()
    days = int(data.get("gift_days") or 30)
    stars = int(data.get("gift_stars") or settings.plus_price_1m_stars)
    plan_code = str(data.get("gift_plan") or "1m")

    if settings.enable_test_payments:
        await state.clear()
        await _fulfill_gift(
            bot,
            callback.message,
            repo,
            settings,
            callback.from_user.id,
            days,
            lang,
        )
        await callback.answer()
        return

    await state.clear()
    await callback.message.answer_invoice(
        title=t(lang, "invoice_title", days=days),
        description=t(lang, "invoice_gift_desc", days=days),
        payload=f"gift:{plan_code}:{callback.from_user.id}:link:",
        currency="XTR",
        prices=[LabeledPrice(label=f"Gift Plus {days}d", amount=stars)],
    )
    await callback.answer()


@router.message(GiftState.waiting_recipient)
async def on_gift_recipient_input(
    message: Message,
    state: FSMContext,
    bot: Bot,
    repo: DatabaseRepository,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if message.from_user is None:
        return

    data = await state.get_data()
    days = int(data.get("gift_days") or 30)
    stars = int(data.get("gift_stars") or settings.plus_price_1m_stars)
    plan_code = str(data.get("gift_plan") or "1m")

    to_user_id: int | None = None
    to_username: str | None = None

    if message.forward_from is not None and not message.forward_from.is_bot:
        to_user_id = message.forward_from.id
        to_username = message.forward_from.username
    elif message.text:
        raw = message.text.strip()
        if raw.startswith("@") and len(raw) > 2:
            to_username = raw.lstrip("@")
        elif raw.isdigit():
            to_user_id = int(raw)

    if to_user_id is None and not to_username:
        await message.answer(t(lang, "gift_invalid_recipient"), parse_mode="HTML")
        return

    await state.clear()
    if settings.enable_test_payments:
        await _fulfill_gift(
            bot,
            message,
            repo,
            settings,
            message.from_user.id,
            days,
            lang,
            to_user_id=to_user_id,
            to_username=to_username,
        )
        return

    uid_str = str(to_user_id or "")
    uname_str = to_username or ""
    await message.answer_invoice(
        title=t(lang, "invoice_title", days=days),
        description=t(lang, "invoice_gift_desc", days=days),
        payload=f"gift:{plan_code}:{message.from_user.id}:{uid_str}:{uname_str}",
        currency="XTR",
        prices=[LabeledPrice(label=f"Gift Plus {days}d", amount=stars)],
    )


@router.pre_checkout_query()
async def on_pre_checkout(query: PreCheckoutQuery) -> None:
    await query.answer(ok=True)


@router.message(F.successful_payment)
async def on_successful_payment(
    message: Message,
    bot: Bot,
    repo: DatabaseRepository,
    settings: Settings,
    lang: str = "ru",
) -> None:
    if message.successful_payment is None or message.from_user is None:
        return
    payload = message.successful_payment.invoice_payload
    parts = payload.split(":")
    plans = get_plus_plans(settings)

    if parts[0] == "plus" and len(parts) >= 3:
        plan = plans.get(parts[1])
        if plan is None:
            return
        sub = await repo.activate_plus(message.from_user.id, plan.days)
        await message.answer(
            t(
                lang,
                "plus_activated",
                days=plan.days,
                expires=_format_expiry(sub.expires_at),
            ),
            reply_markup=menu_back_keyboard(lang),
            parse_mode="HTML",
        )
    elif parts[0] == "gift" and len(parts) >= 5:
        plan = plans.get(parts[1])
        if plan is None:
            return
        to_user_id = int(parts[3]) if parts[3].isdigit() else None
        to_username = parts[4] or None
        await _fulfill_gift(
            bot,
            message,
            repo,
            settings,
            message.from_user.id,
            plan.days,
            lang,
            to_user_id=to_user_id,
            to_username=to_username,
        )
