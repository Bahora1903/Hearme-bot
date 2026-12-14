"""Uzbek localization strings."""

STRINGS: dict[str, str] = {
    "welcome": (
        "✨ <b>@{bot_username} ga xush kelibsiz!</b>\n"
        "<i>Video, audio yuklash va musiqani aniqlash — barchasi bitta botda.</i>\n\n"
        "<b>📥 Suv belgisiz yuklab olish</b>\n"
        "• <b>Instagram</b> — post, Reels, IGTV + audio\n"
        "• <b>TikTok</b>, <b>Snapchat</b>, <b>Likee</b> — video + audio\n"
        "• <b>YouTube</b> — video, Shorts + audio\n"
        "• <b>Pinterest</b> &amp; <b>Threads</b> — video va rasm\n"
        "• <b>X, VK, Reddit, Vimeo</b> &amp; to'g'ridan-to'g'ri video havolalar (<code>.mp4</code>)\n\n"
        "<b>🎧 Aqlli Shazam va vositalar</b>\n"
        "• Qo'shiq nomi, ijrochi yoki matn bo'yicha qidiruv\n"
        "• Ovozli xabar, audio, video va dumaloqdan aniqlash\n"
        "• Videoni dumaloq formatga aylantirish — <code>/round</code>\n\n"
        "<blockquote>🚀 Shunchaki havola, qo'shiq nomi, ovozli xabar yoki matn yuboring.\n"
        "😎 Bot guruhlarda ham ishlay oladi!</blockquote>"
    ),
    "btn_top": "🔥 TOP chart",
    "btn_new": "🆕 Yangilar",
    "btn_my_music": "🎵 Musiqalarim",
    "btn_my_videos": "🎬 Videolarim",
    "btn_settings": "⚙️ Sozlamalar",
    "btn_plus": "⭐️ Plus obuna",
    "btn_gift": "🎁 Plus hadya",
    "btn_add_group": "➕ Guruhga qo'shish",
    "btn_movies": "🎬 Filmlar (KP / IMDb)",
    "btn_movies_inline": "🔍 Filmlarni inlayn qidirish",
    "btn_movies_exit": "◀️ Filmlardan chiqish",
    "btn_movie_trailer": "🎬 Treylerni ko'rish / topish",
    "btn_movie_kp": "🔗 Kinopoisk",
    "btn_movie_imdb": "🔗 IMDb",
    "btn_movie_another": "🔍 Boshqa film qidirish",
    "btn_download_trailer": "⬇️ Treylerni yuklash (MP4)",
    "btn_open_youtube": "▶️ YouTube'da ochish",
    "btn_cancel": "❌ Bekor qilish",
    "btn_close": "✖️ Yopish",
    "btn_back": "⬅️ Orqaga",
    "btn_menu": "🏠 Menyu",
    "btn_prev": "⬅️",
    "btn_next": "➡️",
    "btn_extract_audio": "🎵 Audio MP3",
    "btn_shazam_video": "🔍 Trekni topish",
    "btn_save_video": "➕ Videoga",
    "btn_save_media": "➕ Saqlash",
    "btn_save_audio": "➕ Pleylistga",
    "btn_lyrics": "📝 Qo'shiq matni",
    "btn_download_track": "⬇️ MP3 yuklash",
    "btn_make_round": "⭕️ Dumaloq video",
    "btn_delete": "🗑 O'chirish",
    "btn_copy_link": "📋 Havolani nusxalash",
    "btn_share_link": "📤 Ulashish",
    "downloading": "{platform} dan yuklanmoqda",
    "loading_step_fetching": "Mediafayl yuklab olinmoqda",
    "loading_step_processing": "Media qayta ishlanmoqda",
    "loading_step_uploading": "Chatga yuborilmoqda",
    "extracting_audio": "Audio ajratib olinmoqda",
    "recognizing": "Musiqa aniqlanmoqda",
    "loading_step_snippet": "Audio parcha tayyorlanmoqda",
    "loading_step_shazam": "Shazam bazasidan qidirilmoqda",
    "searching_music": "Treklar qidirilmoqda",
    "loading_step_catalog": "Eng mos natijalar tanlanmoqda",
    "downloading_track": "Trek yuklanmoqda",
    "loading_lyrics": "Qo'shiq matni izlanmoqda",
    "converting_round": "Dumaloq video yaratilmoqda",
    "loading_step_round_encode": "1:1 formatga moslashtirilmoqda",
    "download_error_private": "❌ <b>Yuklab bo'lmadi</b>\nPost yopiq, o'chirilgan yoki avtorizatsiya talab qiladi.",
    "download_error_too_large": "❌ <b>Fayl hajmi juda katta</b> ({size_mb:.1f} MB)\nTelegram limiti — {limit_mb} MB.",
    "download_error_generic": "❌ <b>Yuklashda xatolik</b> ({platform})\nHavolani tekshirib qayta urinib ko'ring.",
    "daily_limit_reached": "⚠️ <b>Kunlik limit ({limit}) tugadi</b>.\nCheksiz foydalanish uchun /plus ulang!",
    "rate_limit": "⏳ Juda tez! Bir necha soniya kuting.",
    "saved_to_video_playlist": "✅ Video pleylistga saqlandi (/playlist)",
    "saved_to_audio_playlist": "✅ Trek pleylistga qo'shildi (/my)",
    "already_in_playlist": "ℹ️ Pleylistingizda allaqachon bor",
    "track_not_found": "😔 <b>Trek topilmadi</b>\nAniqroq parcha yoki qo'shiq nomini yuborib ko'ring.",
    "shazam_result": "🎵 <b>{artist} — {title}</b>{extra}",
    "shazam_choose": "🔎 <b>Qidiruv natijalari:</b> «{query}»\n<i>Quyidan kerakli trekni tanlang:</i>",
    "lyrics_not_found": "😔 <b>{artist} — {title}</b> qo'shig'i matni topilmadi.",
    "lyrics_header": "📝 <b>{artist} — {title}</b>\n\n",
    "round_prompt": (
        "⭕️ <b>Dumaloq video konverteri</b>\n\n"
        "Dumaloq video xabarga aylantirish uchun video yoki <b>video havolasini</b> yuboring, "
        "yoki mavjud videoga <code>/round</code> deb reply qiling.\n\n"
        "<blockquote>• Davomiyligi: 60 soniyagacha\n"
        "• 1:1 kvadrat kadr avtomatik qo'llanadi</blockquote>"
    ),
    "round_cancelled": "✅ Dumaloq videoga aylantirish bekor qilindi.",
    "round_no_video": "❌ Xabarda video topilmadi. Video yuboring yoki videoga <code>/round</code> bilan reply qiling.",
    "round_ffmpeg_missing": "❌ Serverda <code>ffmpeg</code> topilmadi.",
    "round_failed": "❌ Videoni dumaloq formatga aylantirib bo'lmadi. Fayl buzilmaganini tekshiring.",
    "charts_top_title": "🔥 <b>TOP Popular Songs</b>\n<i>MP3 yuklash uchun trekni bosing</i>",
    "charts_new_title": "🆕 <b>NEW Popular Songs</b>\n<i>Yangi relizlar — yuklash uchun trekni tanlang</i>",
    "charts_empty": "😔 Chartlar ro'yxati vaqtincha bo'sh.",
    "my_playlist_title": "🎵 <b>Musiqa pleylistingiz</b> • {total} ta trek",
    "my_playlist_empty": (
        "🎵 <b>Musiqa pleylistingiz bo'sh</b>\n\n"
        "Shazam yoki chartlar orqali trek toping va «➕ Pleylistga» tugmasini bosing."
    ),
    "video_playlist_title": "🎬 <b>Video pleylistingiz</b> • {total} ta video",
    "video_playlist_empty": (
        "🎬 <b>Video pleylistingiz bo'sh</b>\n\n"
        "Botga video havolasini yuboring va «➕ Videoga» tugmasini bosing."
    ),
    "deleted_ok": "🗑 Pleylistdan o'chirildi",
    "item_not_found": "❌ Element topilmadi yoki tugma eskirgan.",
    "settings_title": (
        "⚙️ <b>Hisob sozlamalari</b>\n\n"
        "• Interfeys tili: <b>{lang_label}</b>\n"
        "• Video sifati: <b>{quality}</b>\n"
        "• Avto-audio yuklash: <b>{auto_audio}</b>\n"
        "• Bildirishnomalar: <b>{notifications}</b>\n\n"
        "<i>O'zgartirish uchun quyidagi tugmalarni bosing:</i>"
    ),
    "settings_saved": "✅ Sozlama yangilandi",
    "quality_best": "Maks. (Best)",
    "quality_pill_best": "🔥 Maks",
    "on": "Yoqilgan ✅",
    "off": "O'chirilgan ❌",
    "btn_lang": "🌐 Til: {lang}",
    "btn_quality": "🎞 Sifat: {quality}",
    "btn_auto_audio": "🎧 Avto-audio: {state}",
    "btn_notifications": "🔔 Bildirishnomalar: {state}",
    "plus_status_active": "✅ <b>Plus</b> obuna <b>{expires}</b> gacha faol.",
    "plus_status_free": (
        "ℹ️ Tarif: <b>Free</b>\n"
        "Bugungi limit: yuklashlar <b>{dl}/{dl_limit}</b> • Shazam <b>{sh}/{sh_limit}</b>"
    ),
    "plus_description": (
        "⭐️ <b>TinglaBot Plus</b>\n\n"
        "<blockquote>{status}</blockquote>\n\n"
        "<b>Plus afzalliklari:</b>\n"
        "• Barcha 7 ta tarmoqdan cheksiz yuklash\n"
        "• Cheksiz musiqa aniqlash (Shazam)\n"
        "• Tezkor navbat va /round qayta ishlash\n"
        "• Eng yuqori video va audio sifati\n\n"
        "<b>Tarifni tanlang:</b>"
    ),
    "plus_plan_1m": "⭐️ 1 oy — {stars} Stars",
    "plus_plan_3m": "🔥 3 oy — {stars} Stars (foydali)",
    "plus_plan_12m": "👑 12 oy — {stars} Stars",
    "plus_activated": "🎉 <b>TinglaBot Plus</b> obunasi {days} kunga faollashtirildi! Amal qilish muddati: <b>{expires}</b>.",
    "gift_choose_plan": (
        "🎁 <b>Plus obunani hadya qilish</b>\n\n"
        "Hadya muddatini tanlang, so'ng qabul qiluvchini kiriting yoki havola yarating:"
    ),
    "gift_ask_recipient": (
        "🎁 <b>Kim uchun Plus hadya qilasiz?</b>\n\n"
        "Qabul qiluvchining <b>@username</b>, <b>Telegram ID</b> sini yuboring "
        "yoki uning xabarini shu yerga <b>forward</b> qiling.\n\n"
        "<i>Yoki quyidagi tugma orqali hadya havolasini yarating:</i>"
    ),
    "btn_gift_link": "🔗 Hadya havolasini yaratish",
    "gift_invalid_recipient": "❌ Qabul qiluvchini aniqlab bo'lmadi. @username, ID yuboring yoki xabar forward qiling.",
    "gift_sent_direct": "🎁 Hadya <b>{recipient}</b> ga yuborildi! Plus {days} kunga faollashtirildi.",
    "gift_link_created": (
        "🎁 <b>{days} kunlik TinglaBot Plus hadya havolasi tayyor!</b>\n\n"
        "<code>{link}</code>\n\n"
        "<i>Nusxalash yoki do'stingizga yuborish uchun quyidagi tugmalardan foydalaning.</i>"
    ),
    "gift_received_notify": "🎉 Sizga {days} kunlik <b>TinglaBot Plus</b> obunasi hadya qilindi! <b>{expires}</b> gacha faol.",
    "gift_claimed_ok": "🎉 Hadya faollashtirildi! Siz {days} kunlik <b>TinglaBot Plus</b> oldingiz ({expires} gacha).",
    "gift_claim_failed": "❌ Bu hadya havolasi yaroqsiz yoki allaqachon ishlatilgan.",
    "invoice_title": "TinglaBot Plus ({days} kun)",
    "invoice_desc": "{days} kunlik TinglaBot Plus obunasi: cheksiz yuklash va Shazam.",
    "invoice_gift_desc": "{days} kunlik TinglaBot Plus hadya obunasi.",
    "group_shazam_hint": "ℹ️ Guruhda <code>/shazam qo'shiq nomi</code> dan foydalaning yoki audio/videoga botni belgilab reply qiling.",
    "video_link_hint": "🎬 Buyruqdan keyin havola yuboring yoki havola bor xabarga <code>/video</code> bilan reply qiling.",
    "movies_prompt": (
        "🎬 <b>Film va seriallar qidiruvi (Kinopoisk / IMDb)</b>\n\n"
        "Film yoki serial nomini kiriting (masalan: <code>Interstellar</code> yoki <code>Inception</code>).\n"
        "<i>Shuningdek, quyidagi inlayn tugma orqali istalgan chatda qidirishingiz mumkin.</i>"
    ),
    "movies_searching": "Filmlar qidirilmoqda",
    "movies_loading_card": "Film ma'lumotlari yuklanmoqda",
    "movies_results_header": "🍿 <b>So'rov bo'yicha topilgan filmlar:</b> {query}\n<i>Kartochkani tanlang:</i>",
    "movies_not_found": "😔 «{query}» bo'yicha film topilmadi. Nomini aniqlashtirib ko'ring.",
    "movies_trailer_searching": "YouTube'dan treyler qidirilmoqda",
    "movies_trailer_not_found": "😔 Ushbu film uchun YouTube treyleri topilmadi.",
    "movies_trailer_downloading": "YouTube'dan treyler yuklanmoqda",
    "movies_exited": "✅ Film qidiruv rejimidan chiqdingiz.",
    "movies_admin_hint": "\n\n🧩 <i>To'liq tavsif va reytinglar uchun /admin_movies orqali KINOPOISK_API_KEY / TMDB_API_KEY qo'shing.</i>",
    "movies_lbl_ratings": "Reytinglar",
    "movies_lbl_genres": "Janr",
    "movies_lbl_director": "Rejissyor",
    "movies_lbl_cast": "Bosh rollarda",
    "movies_lbl_duration": "Davomiyligi",
    "movies_lbl_min": "daq",
    "movies_admin_denied": "⛔️ Bu buyruq faqat administratorlar uchun.",
    "movies_admin_title": (
        "🎬 <b>Filmlar API kalitlari sozlamalari</b>\n\n"
        "• Kinopoisk API: <b>{kp_status}</b>\n"
        "• TMDB API: <b>{tmdb_status}</b>\n"
        "• OMDb API: <b>{omdb_status}</b>\n\n"
        "<i>Kalitni o'rnatish yoki o'chirish uchun quyidan tanlang:</i>"
    ),
    "movies_admin_enter_key": "🔑 <b>{provider}</b> uchun yangi API kalitini keyingi xabarda yuboring (yoki /cancel):",
    "movies_admin_saved": "✅ <b>{provider}</b> kaliti saqlandi.",
    "movies_admin_cleared": "🗑 <b>{provider}</b> kaliti o'chirildi.",
}
