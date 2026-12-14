"""Russian localization strings."""

STRINGS: dict[str, str] = {
    "welcome": (
        "✨ <b>Добро пожаловать в @{bot_username}</b>\n"
        "<i>Быстрая загрузка видео, аудио и распознавание музыки в одном боте.</i>\n\n"
        "<b>📥 Загрузка без водяных знаков</b>\n"
        "• <b>Instagram</b> — посты, Reels, IGTV + аудио\n"
        "• <b>TikTok</b>, <b>Snapchat</b>, <b>Likee</b> — видео + аудио\n"
        "• <b>YouTube</b> — видео, Shorts + аудио\n"
        "• <b>Pinterest</b> &amp; <b>Threads</b> — видео и фото\n"
        "• <b>X, VK, Reddit, Vimeo</b> &amp; прямые ссылки на видео (<code>.mp4</code>)\n\n"
        "<b>🎧 Умный Shazam и инструменты</b>\n"
        "• Поиск по названию, исполнителю или тексту\n"
        "• Распознавание по голосовому, аудио, видео и кружку\n"
        "• Конвертер видео в кружок — <code>/round</code>\n\n"
        "<blockquote>🚀 Просто отправьте ссылку, трек, голосовое или текст песни.\n"
        "😎 Бот также работает в групповых чатах!</blockquote>"
    ),
    "btn_top": "🔥 TOP чарт",
    "btn_new": "🆕 Новинки",
    "btn_my_music": "🎵 Моя музыка",
    "btn_my_videos": "🎬 Мои видео",
    "btn_settings": "⚙️ Настройки",
    "btn_plus": "⭐️ Plus подписка",
    "btn_gift": "🎁 Подарить Plus",
    "btn_add_group": "➕ Добавить в группу",
    "btn_movies": "🎬 Фильмы (КП / IMDb)",
    "btn_movies_inline": "🔍 Искать фильмы инлайн",
    "btn_movies_exit": "◀️ Выйти из фильмов",
    "btn_movie_trailer": "🎬 Смотреть / найти трейлер",
    "btn_movie_kp": "🔗 Кинопоиск",
    "btn_movie_imdb": "🔗 IMDb",
    "btn_movie_another": "🔍 Искать другой фильм",
    "btn_download_trailer": "⬇️ Скачать трейлер (MP4)",
    "btn_open_youtube": "▶️ Открыть на YouTube",
    "btn_cancel": "❌ Отмена",
    "btn_close": "✖️ Закрыть",
    "btn_back": "⬅️ Назад",
    "btn_menu": "🏠 Меню",
    "btn_prev": "⬅️",
    "btn_next": "➡️",
    "btn_extract_audio": "🎵 Аудио MP3",
    "btn_shazam_video": "🔍 Найти трек",
    "btn_save_video": "➕ В видео",
    "btn_save_media": "➕ Сохранить",
    "btn_save_audio": "➕ В плейлист",
    "btn_lyrics": "📝 Текст песни",
    "btn_download_track": "⬇️ Скачать MP3",
    "btn_make_round": "⭕️ В кружок",
    "btn_delete": "🗑 Удалить",
    "btn_copy_link": "📋 Скопировать ссылку",
    "btn_share_link": "📤 Поделиться",
    "downloading": "Скачиваю с {platform}",
    "loading_step_fetching": "Загружаю медиафайл",
    "loading_step_processing": "Обрабатываю медиа",
    "loading_step_uploading": "Отправляю в чат",
    "extracting_audio": "Извлекаю аудиодорожку",
    "recognizing": "Распознаю музыку",
    "loading_step_snippet": "Готовлю аудиофрагмент",
    "loading_step_shazam": "Ищу совпадение в Shazam",
    "searching_music": "Ищу треки",
    "loading_step_catalog": "Подбираю лучшие результаты",
    "downloading_track": "Скачиваю трек",
    "loading_lyrics": "Ищу текст песни",
    "converting_round": "Создаю видеокружок",
    "loading_step_round_encode": "Обрезаю видео в формат 1:1",
    "download_error_private": "❌ <b>Не удалось скачать</b>\nПубликация приватная, удалена или требует авторизации.",
    "download_error_too_large": "❌ <b>Файл слишком большой</b> ({size_mb:.1f} МБ)\nЛимит отправки Telegram — {limit_mb} МБ.",
    "download_error_generic": "❌ <b>Ошибка загрузки</b> с {platform}\nПроверьте ссылку и попробуйте ещё раз.",
    "daily_limit_reached": "⚠️ <b>Дневной лимит ({limit}) исчерпан</b> на бесплатном тарифе.\nПодключите /plus для безлимита!",
    "rate_limit": "⏳ Слишком часто! Подождите пару секунд.",
    "saved_to_video_playlist": "✅ Сохранено в видео-плейлист (/playlist)",
    "saved_to_audio_playlist": "✅ Трек добавлен в плейлист (/my)",
    "already_in_playlist": "ℹ️ Уже в вашем плейлисте",
    "track_not_found": "😔 <b>Трек не найден</b>\nПопробуйте более чёткий фрагмент или уточните название.",
    "shazam_result": "🎵 <b>{artist} — {title}</b>{extra}",
    "shazam_choose": "🔎 <b>Результаты поиска:</b> «{query}»\n<i>Выберите подходящий трек ниже:</i>",
    "lyrics_not_found": "😔 Текст песни для <b>{artist} — {title}</b> не найден.",
    "lyrics_header": "📝 <b>{artist} — {title}</b>\n\n",
    "round_prompt": (
        "⭕️ <b>Конвертер в видеокружок</b>\n\n"
        "Отправьте видео или <b>ссылку на видео</b>, чтобы превратить его в круглое видеосообщение, "
        "либо ответьте <code>/round</code> на уже отправленное видео.\n\n"
        "<blockquote>• Длительность: до 60 сек\n"
        "• Кадрирование 1:1 выполняется автоматически</blockquote>"
    ),
    "round_cancelled": "✅ Конвертация в кружок отменена.",
    "round_no_video": "❌ В сообщении нет видео. Отправьте видео или ответьте <code>/round</code> на ролик.",
    "round_ffmpeg_missing": "❌ На сервере не найден <code>ffmpeg</code>. Обратитесь к администратору.",
    "round_failed": "❌ Не удалось сконвертировать видео в кружок. Убедитесь, что файл не повреждён.",
    "charts_top_title": "🔥 <b>TOP Popular Songs</b>\n<i>Нажмите на трек, чтобы получить MP3</i>",
    "charts_new_title": "🆕 <b>NEW Popular Songs</b>\n<i>Свежие релизы — нажмите на трек для скачивания</i>",
    "charts_empty": "😔 Список чартов временно пуст. Попробуйте позже.",
    "my_playlist_title": "🎵 <b>Мой музыкальный плейлист</b> • {total} трек(ов)",
    "my_playlist_empty": (
        "🎵 <b>Ваш музыкальный плейлист пуст</b>\n\n"
        "Найдите трек через Shazam или загляните в чарты, затем нажмите «➕ В плейлист»."
    ),
    "video_playlist_title": "🎬 <b>Мой видео-плейлист</b> • {total} видео",
    "video_playlist_empty": (
        "🎬 <b>Ваш видео-плейлист пуст</b>\n\n"
        "Отправьте боту ссылку на любое видео и нажмите «➕ В видео»."
    ),
    "deleted_ok": "🗑 Удалено из плейлиста",
    "item_not_found": "❌ Элемент не найден или кнопка устарела.",
    "settings_title": (
        "⚙️ <b>Настройки аккаунта</b>\n\n"
        "• Язык интерфейса: <b>{lang_label}</b>\n"
        "• Качество видео: <b>{quality}</b>\n"
        "• Авто-аудио при загрузке: <b>{auto_audio}</b>\n"
        "• Уведомления: <b>{notifications}</b>\n\n"
        "<i>Нажмите на параметр ниже, чтобы изменить:</i>"
    ),
    "settings_saved": "✅ Настройка обновлена",
    "quality_best": "Макс. (Best)",
    "quality_pill_best": "🔥 Макс",
    "on": "Вкл ✅",
    "off": "Выкл ❌",
    "btn_lang": "🌐 Язык: {lang}",
    "btn_quality": "🎞 Качество: {quality}",
    "btn_auto_audio": "🎧 Авто-аудио: {state}",
    "btn_notifications": "🔔 Уведомления: {state}",
    "plus_status_active": "✅ Подписка <b>Plus</b> активна до <b>{expires}</b>.",
    "plus_status_free": (
        "ℹ️ Тариф: <b>Free</b>\n"
        "Сегодня использовано: скачиваний <b>{dl}/{dl_limit}</b> • Shazam <b>{sh}/{sh_limit}</b>"
    ),
    "plus_description": (
        "⭐️ <b>TinglaBot Plus</b>\n\n"
        "<blockquote>{status}</blockquote>\n\n"
        "<b>Что даёт Plus:</b>\n"
        "• Безлимитные скачивания из всех 7 соцсетей\n"
        "• Безлимитное распознавание музыки (Shazam)\n"
        "• Приоритетная обработка видео и кружков (/round)\n"
        "• Максимальное качество видео и аудио\n\n"
        "<b>Выберите тариф:</b>"
    ),
    "plus_plan_1m": "⭐️ 1 месяц — {stars} Stars",
    "plus_plan_3m": "🔥 3 месяца — {stars} Stars (выгодно)",
    "plus_plan_12m": "👑 12 месяцев — {stars} Stars",
    "plus_activated": "🎉 Подписка <b>TinglaBot Plus</b> активирована на {days} дн.! Действует до <b>{expires}</b>.",
    "gift_choose_plan": (
        "🎁 <b>Подарить Plus подписку</b>\n\n"
        "Выберите срок подарка, затем укажите получателя или создайте ссылку:"
    ),
    "gift_ask_recipient": (
        "🎁 <b>Кому подарить Plus?</b>\n\n"
        "Отправьте <b>@username</b>, <b>Telegram ID</b> получателя "
        "или <b>перешлите любое его сообщение</b> сюда.\n\n"
        "<i>Или создайте универсальную подарочную ссылку кнопкой ниже:</i>"
    ),
    "btn_gift_link": "🔗 Создать подарочную ссылку",
    "gift_invalid_recipient": "❌ Не удалось определить получателя. Укажите @username, числовой ID или перешлите сообщение.",
    "gift_sent_direct": "🎁 Подарок отправлен пользователю <b>{recipient}</b>! Plus активирован на {days} дн.",
    "gift_link_created": (
        "🎁 <b>Подарочная ссылка на {days} дн. TinglaBot Plus готова!</b>\n\n"
        "<code>{link}</code>\n\n"
        "<i>Нажмите кнопку ниже, чтобы скопировать или отправить другу.</i>"
    ),
    "gift_received_notify": "🎉 Вам подарили подписку <b>TinglaBot Plus</b> на {days} дн.! Действует до <b>{expires}</b>.",
    "gift_claimed_ok": "🎉 Подарок успешно активирован! Вы получили <b>TinglaBot Plus</b> на {days} дн. (до {expires}).",
    "gift_claim_failed": "❌ Эта подарочная ссылка недействительна или уже использована.",
    "invoice_title": "TinglaBot Plus ({days} дн.)",
    "invoice_desc": "Подписка TinglaBot Plus на {days} дней: безлимитные загрузки и Shazam.",
    "invoice_gift_desc": "Подарок подписки TinglaBot Plus на {days} дней.",
    "group_shazam_hint": "ℹ️ В группе используйте <code>/shazam название</code> или ответьте на аудио/видео с упоминанием бота.",
    "video_link_hint": "🎬 Отправьте ссылку после команды или ответьте <code>/video</code> на сообщение со ссылкой.",
    "movies_prompt": (
        "🎬 <b>Поиск фильмов и сериалов (Кинопоиск / IMDb)</b>\n\n"
        "Введите название фильма или сериала (например: <code>Интерстеллар</code> или <code>Inception</code>).\n"
        "<i>Также можно искать в любом чате через инлайн-кнопку ниже.</i>"
    ),
    "movies_searching": "Ищу фильмы",
    "movies_loading_card": "Загружаю карточку фильма",
    "movies_results_header": "🍿 <b>Найденные фильмы по запросу:</b> {query}\n<i>Выберите карточку:</i>",
    "movies_not_found": "😔 По запросу «{query}» фильмы не найдены. Попробуйте уточнить название.",
    "movies_trailer_searching": "Ищу трейлер на YouTube",
    "movies_trailer_not_found": "😔 Не удалось найти трейлер на YouTube для этого фильма.",
    "movies_trailer_downloading": "Скачиваю трейлер с YouTube",
    "movies_exited": "✅ Вы вышли из режима поиска фильмов.",
    "movies_admin_hint": "\n\n🧩 <i>Для полных описаний и рейтингов РФ добавьте KINOPOISK_API_KEY / TMDB_API_KEY в /admin_movies.</i>",
    "movies_lbl_ratings": "Оценки",
    "movies_lbl_genres": "Жанр",
    "movies_lbl_director": "Режиссёр",
    "movies_lbl_cast": "В главных ролях",
    "movies_lbl_duration": "Длительность",
    "movies_lbl_min": "мин",
    "movies_admin_denied": "⛔️ Команда доступна только администраторам.",
    "movies_admin_title": (
        "🎬 <b>Настройка API-ключей фильмов</b>\n\n"
        "• Kinopoisk API: <b>{kp_status}</b>\n"
        "• TMDB API: <b>{tmdb_status}</b>\n"
        "• OMDb API: <b>{omdb_status}</b>\n\n"
        "<i>Выберите ключ ниже, чтобы задать или очистить его:</i>"
    ),
    "movies_admin_enter_key": "🔑 Отправьте новое значение ключа <b>{provider}</b> следующим сообщением (или /cancel):",
    "movies_admin_saved": "✅ Ключ <b>{provider}</b> сохранён.",
    "movies_admin_cleared": "🗑 Ключ <b>{provider}</b> удалён.",
}
