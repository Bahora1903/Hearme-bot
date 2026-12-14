"""English localization strings."""

STRINGS: dict[str, str] = {
    "welcome": (
        "✨ <b>Welcome to @{bot_username}</b>\n"
        "<i>Fast video &amp; audio downloader with built-in music recognition.</i>\n\n"
        "<b>📥 Watermark-free Downloads</b>\n"
        "• <b>Instagram</b> — posts, Reels, IGTV + audio\n"
        "• <b>TikTok</b>, <b>Snapchat</b>, <b>Likee</b> — video + audio\n"
        "• <b>YouTube</b> — videos, Shorts + audio\n"
        "• <b>Pinterest</b> &amp; <b>Threads</b> — videos &amp; photos\n"
        "• <b>X, VK, Reddit, Vimeo</b> &amp; direct video links (<code>.mp4</code>)\n\n"
        "<b>🎧 Smart Shazam &amp; Tools</b>\n"
        "• Search by song title, artist, or lyrics\n"
        "• Recognize from voice, audio, video, or video note\n"
        "• Convert any video into a round note — <code>/round</code>\n\n"
        "<blockquote>🚀 Just send a link, track name, voice note, or lyrics.\n"
        "😎 Also works inside group chats!</blockquote>"
    ),
    "btn_top": "🔥 TOP Charts",
    "btn_new": "🆕 New Releases",
    "btn_my_music": "🎵 My Music",
    "btn_my_videos": "🎬 My Videos",
    "btn_settings": "⚙️ Settings",
    "btn_plus": "⭐️ Plus Plan",
    "btn_gift": "🎁 Gift Plus",
    "btn_add_group": "➕ Add to Group",
    "btn_movies": "🎬 Movies (KP / IMDb)",
    "btn_movies_inline": "🔍 Search Movies Inline",
    "btn_movies_exit": "◀️ Exit Movies",
    "btn_movie_trailer": "🎬 Watch / Find Trailer",
    "btn_movie_kp": "🔗 Kinopoisk",
    "btn_movie_imdb": "🔗 IMDb",
    "btn_movie_another": "🔍 Search Another Movie",
    "btn_download_trailer": "⬇️ Download Trailer (MP4)",
    "btn_open_youtube": "▶️ Open on YouTube",
    "btn_cancel": "❌ Cancel",
    "btn_close": "✖️ Close",
    "btn_back": "⬅️ Back",
    "btn_menu": "🏠 Menu",
    "btn_prev": "⬅️",
    "btn_next": "➡️",
    "btn_extract_audio": "🎵 Audio MP3",
    "btn_shazam_video": "🔍 Identify Song",
    "btn_save_video": "➕ Save Video",
    "btn_save_media": "➕ Save Media",
    "btn_save_audio": "➕ Save Track",
    "btn_lyrics": "📝 Lyrics",
    "btn_download_track": "⬇️ Download MP3",
    "btn_make_round": "⭕️ Make Round",
    "btn_delete": "🗑 Delete",
    "btn_copy_link": "📋 Copy Link",
    "btn_share_link": "📤 Share",
    "downloading": "Downloading from {platform}",
    "loading_step_fetching": "Fetching media file",
    "loading_step_processing": "Processing media",
    "loading_step_uploading": "Sending to chat",
    "extracting_audio": "Extracting audio track",
    "recognizing": "Recognizing music",
    "loading_step_snippet": "Preparing audio snippet",
    "loading_step_shazam": "Matching audio fingerprint",
    "searching_music": "Searching tracks",
    "loading_step_catalog": "Finding best matches",
    "downloading_track": "Downloading track",
    "loading_lyrics": "Fetching song lyrics",
    "converting_round": "Creating video note",
    "loading_step_round_encode": "Cropping & encoding to 1:1",
    "download_error_private": "❌ <b>Download failed</b>\nPost is private, deleted, or requires authentication.",
    "download_error_too_large": "❌ <b>File is too large</b> ({size_mb:.1f} MB)\nTelegram upload limit is {limit_mb} MB.",
    "download_error_generic": "❌ <b>Download error</b> from {platform}\nPlease check the link and try again.",
    "daily_limit_reached": "⚠️ <b>Free daily limit ({limit}) reached</b>.\nUpgrade to /plus for unlimited access!",
    "rate_limit": "⏳ Too fast! Please wait a couple of seconds.",
    "saved_to_video_playlist": "✅ Saved to your video playlist (/playlist)",
    "saved_to_audio_playlist": "✅ Saved to your music playlist (/my)",
    "already_in_playlist": "ℹ️ Already in your playlist",
    "track_not_found": "😔 <b>Track not found</b>\nTry a clearer audio snippet or exact song title.",
    "shazam_result": "🎵 <b>{artist} — {title}</b>{extra}",
    "shazam_choose": "🔎 <b>Search results:</b> «{query}»\n<i>Pick a matching track below:</i>",
    "lyrics_not_found": "😔 Lyrics for <b>{artist} — {title}</b> were not found.",
    "lyrics_header": "📝 <b>{artist} — {title}</b>\n\n",
    "round_prompt": (
        "⭕️ <b>Round Video Note Converter</b>\n\n"
        "Send a video or a <b>video link</b> to turn it into a circular video note, "
        "or reply <code>/round</code> to an existing video.\n\n"
        "<blockquote>• Max duration: 60 seconds\n"
        "• 1:1 square crop is applied automatically</blockquote>"
    ),
    "round_cancelled": "✅ Round conversion cancelled.",
    "round_no_video": "❌ No video found in the message. Send a video or reply <code>/round</code> to a video.",
    "round_ffmpeg_missing": "❌ <code>ffmpeg</code> is not installed on the server.",
    "round_failed": "❌ Failed to convert video to round note. Make sure the file isn't corrupted.",
    "charts_top_title": "🔥 <b>TOP Popular Songs</b>\n<i>Tap any track to download MP3</i>",
    "charts_new_title": "🆕 <b>NEW Popular Songs</b>\n<i>Fresh releases — tap a track to download</i>",
    "charts_empty": "😔 Charts are temporarily unavailable. Please try again later.",
    "my_playlist_title": "🎵 <b>My Music Playlist</b> • {total} track(s)",
    "my_playlist_empty": (
        "🎵 <b>Your music playlist is empty</b>\n\n"
        "Find a track via Shazam or charts and tap «➕ Save Track»."
    ),
    "video_playlist_title": "🎬 <b>My Video Playlist</b> • {total} video(s)",
    "video_playlist_empty": (
        "🎬 <b>Your video playlist is empty</b>\n\n"
        "Send a video link to the bot and tap «➕ Save Video»."
    ),
    "deleted_ok": "🗑 Removed from playlist",
    "item_not_found": "❌ Item not found or button expired.",
    "settings_title": (
        "⚙️ <b>Account Settings</b>\n\n"
        "• Language: <b>{lang_label}</b>\n"
        "• Video quality: <b>{quality}</b>\n"
        "• Auto-audio on download: <b>{auto_audio}</b>\n"
        "• Notifications: <b>{notifications}</b>\n\n"
        "<i>Tap any option below to update:</i>"
    ),
    "settings_saved": "✅ Setting updated",
    "quality_best": "Max (Best)",
    "quality_pill_best": "🔥 Max",
    "on": "On ✅",
    "off": "Off ❌",
    "btn_lang": "🌐 Language: {lang}",
    "btn_quality": "🎞 Quality: {quality}",
    "btn_auto_audio": "🎧 Auto-audio: {state}",
    "btn_notifications": "🔔 Notifications: {state}",
    "plus_status_active": "✅ <b>Plus</b> subscription is active until <b>{expires}</b>.",
    "plus_status_free": (
        "ℹ️ Current plan: <b>Free</b>\n"
        "Used today: downloads <b>{dl}/{dl_limit}</b> • Shazam <b>{sh}/{sh_limit}</b>"
    ),
    "plus_description": (
        "⭐️ <b>TinglaBot Plus</b>\n\n"
        "<blockquote>{status}</blockquote>\n\n"
        "<b>Plus Benefits:</b>\n"
        "• Unlimited downloads from all 7 platforms\n"
        "• Unlimited music recognition (Shazam)\n"
        "• Priority video &amp; round (/round) processing\n"
        "• Highest video &amp; audio quality\n\n"
        "<b>Choose a plan:</b>"
    ),
    "plus_plan_1m": "⭐️ 1 month — {stars} Stars",
    "plus_plan_3m": "🔥 3 months — {stars} Stars (best value)",
    "plus_plan_12m": "👑 12 months — {stars} Stars",
    "plus_activated": "🎉 <b>TinglaBot Plus</b> activated for {days} days! Valid until <b>{expires}</b>.",
    "gift_choose_plan": (
        "🎁 <b>Gift Plus Subscription</b>\n\n"
        "Choose the gift duration, then specify the recipient or generate a link:"
    ),
    "gift_ask_recipient": (
        "🎁 <b>Who is this Plus gift for?</b>\n\n"
        "Send the recipient's <b>@username</b>, <b>Telegram ID</b>, "
        "or <b>forward any message</b> from them here.\n\n"
        "<i>Or create a shareable gift link below:</i>"
    ),
    "btn_gift_link": "🔗 Create gift link",
    "gift_invalid_recipient": "❌ Could not identify the recipient. Send @username, numeric ID, or forward a message.",
    "gift_sent_direct": "🎁 Gift sent to <b>{recipient}</b>! Plus activated for {days} days.",
    "gift_link_created": (
        "🎁 <b>Your gift link for {days} days of TinglaBot Plus is ready!</b>\n\n"
        "<code>{link}</code>\n\n"
        "<i>Tap below to copy or share it directly with a friend.</i>"
    ),
    "gift_received_notify": "🎉 You received a gift of <b>TinglaBot Plus</b> for {days} days! Active until <b>{expires}</b>.",
    "gift_claimed_ok": "🎉 Gift claimed! You received <b>TinglaBot Plus</b> for {days} days (until {expires}).",
    "gift_claim_failed": "❌ This gift link is invalid or has already been claimed.",
    "invoice_title": "TinglaBot Plus ({days} days)",
    "invoice_desc": "TinglaBot Plus subscription for {days} days: unlimited downloads & Shazam.",
    "invoice_gift_desc": "Gift TinglaBot Plus subscription for {days} days.",
    "group_shazam_hint": "ℹ️ In groups, use <code>/shazam song name</code> or reply to audio/video mentioning the bot.",
    "video_link_hint": "🎬 Send a link after the command or reply <code>/video</code> to a message containing a link.",
    "movies_prompt": (
        "🎬 <b>Movie &amp; Series Search (Kinopoisk / IMDb)</b>\n\n"
        "Enter a movie or series title (e.g. <code>Interstellar</code> or <code>Inception</code>).\n"
        "<i>You can also search from any chat via the inline button below.</i>"
    ),
    "movies_searching": "Searching movies",
    "movies_loading_card": "Loading movie details",
    "movies_results_header": "🍿 <b>Search results for:</b> {query}\n<i>Select a card:</i>",
    "movies_not_found": "😔 No movies found for «{query}». Try refining the title.",
    "movies_trailer_searching": "Finding YouTube trailer",
    "movies_trailer_not_found": "😔 Could not find a YouTube trailer for this movie.",
    "movies_trailer_downloading": "Downloading YouTube trailer",
    "movies_exited": "✅ Exited movie search mode.",
    "movies_admin_hint": "\n\n🧩 <i>For Russian descriptions &amp; KP ratings, add KINOPOISK_API_KEY / TMDB_API_KEY in /admin_movies.</i>",
    "movies_lbl_ratings": "Ratings",
    "movies_lbl_genres": "Genre",
    "movies_lbl_director": "Director",
    "movies_lbl_cast": "Cast",
    "movies_lbl_duration": "Runtime",
    "movies_lbl_min": "min",
    "movies_admin_denied": "⛔️ This command is restricted to administrators.",
    "movies_admin_title": (
        "🎬 <b>Movie API Keys Configuration</b>\n\n"
        "• Kinopoisk API: <b>{kp_status}</b>\n"
        "• TMDB API: <b>{tmdb_status}</b>\n"
        "• OMDb API: <b>{omdb_status}</b>\n\n"
        "<i>Select a key below to set or clear it:</i>"
    ),
    "movies_admin_enter_key": "🔑 Send the new API key for <b>{provider}</b> in your next message (or /cancel):",
    "movies_admin_saved": "✅ <b>{provider}</b> key saved.",
    "movies_admin_cleared": "🗑 <b>{provider}</b> key cleared.",
}
