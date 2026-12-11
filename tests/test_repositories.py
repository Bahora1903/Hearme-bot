"""Async tests for SQLite repositories, playlists, subscriptions, and gifts."""

from __future__ import annotations

from datetime import datetime, timezone

import pytest

from bot.db import Database, DatabaseRepository


@pytest.fixture
async def repo() -> DatabaseRepository:
    db = Database(":memory:")
    await db.connect()
    try:
        yield DatabaseRepository(db)
    finally:
        await db.close()


async def test_user_upsert_and_settings(repo: DatabaseRepository) -> None:
    user, settings = await repo.upsert_user(101, "Alice", "Alice Wonder", "uz-UZ")
    assert user.user_id == 101
    assert user.username == "alice"
    assert settings.language == "uz"

    updated = await repo.update_user_settings(
        101, language="en", video_quality="720", auto_audio=True
    )
    assert updated.language == "en"
    assert updated.video_quality == "720"
    assert updated.auto_audio is True


async def test_plus_activation_and_extension(repo: DatabaseRepository) -> None:
    await repo.upsert_user(201, "bob", "Bob", "ru")
    sub0 = await repo.get_subscription(201)
    assert sub0.is_plus is False

    sub1 = await repo.activate_plus(201, 30)
    assert sub1.is_plus is True
    assert sub1.expires_at is not None
    exp1 = datetime.fromisoformat(sub1.expires_at)

    sub2 = await repo.activate_plus(201, 30)
    assert sub2.expires_at is not None
    exp2 = datetime.fromisoformat(sub2.expires_at)
    assert (exp2 - exp1).days == 30
    assert exp2 > datetime.now(timezone.utc)


async def test_gift_link_claim_is_single_use(repo: DatabaseRepository) -> None:
    await repo.upsert_user(301, "sender", "Sender", "ru")
    await repo.upsert_user(302, "receiver", "Receiver", "ru")

    gift = await repo.create_gift(from_user_id=301, days=90)
    assert gift.status == "pending"

    ok1, claimed = await repo.claim_gift(gift.token, 302)
    assert ok1 is True
    assert claimed is not None
    assert claimed.status == "activated"

    sub = await repo.get_subscription(302)
    assert sub.is_plus is True

    # Second claim attempt must fail
    ok2, _ = await repo.claim_gift(gift.token, 301)
    assert ok2 is False


async def test_audio_and_video_playlists(repo: DatabaseRepository) -> None:
    await repo.upsert_user(401, "carol", "Carol", "en")

    aud = await repo.add_audio_track(
        401, "trk_1", "Blinding Lights", "The Weeknd", duration=200, file_id="fid_1"
    )
    assert await repo.count_audio_playlist(401) == 1
    items = await repo.list_audio_playlist(401)
    assert len(items) == 1
    assert items[0].title == "Blinding Lights"

    assert await repo.delete_audio_track(aud.id, 401) is True
    assert await repo.count_audio_playlist(401) == 0

    vid = await repo.add_video_item(
        401, "TikTok", "Cool Dance", "https://vm.tiktok.com/abc", file_id="vfid_1"
    )
    assert await repo.count_video_playlist(401) == 1
    assert await repo.delete_video_item(vid.id, 401) is True
    assert await repo.count_video_playlist(401) == 0


async def test_daily_usage_and_group_settings(repo: DatabaseRepository) -> None:
    await repo.upsert_user(501, "dan", "Dan", "ru")
    usage = await repo.increment_usage(501, downloads=2, shazam=1)
    assert usage.downloads_count == 2
    assert usage.shazam_count == 1

    gs = await repo.update_group_settings(-100123456, auto_download=False, auto_shazam=True)
    assert gs.auto_download is False
    assert gs.auto_shazam is True
