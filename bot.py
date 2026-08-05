import os
import logging
from dotenv import load_dotenv
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.error import Conflict, InvalidToken
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, filters, ContextTypes
)

load_dotenv()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

BOT_TOKEN = os.getenv("BOT_TOKEN")
OWNER_USERNAME = "borkovnew"
OWNER_CHAT_ID = os.getenv("OWNER_CHAT_ID")  # заполните после первого запуска
REGISTRATION_URL = os.getenv("REGISTRATION_URL", "https://example.com/register")
WELCOME_PHOTO_PATH = os.path.join(os.path.dirname(__file__), "assets", "welcome.jpg")
VIDEO_ID_FILE = os.path.join(os.path.dirname(__file__), "video_file_id.txt")


def load_video_file_id():
    """Достаём сохранённый file_id видео: сначала из переменной окружения
    (удобно для Railway/хостинга), затем из локального файла."""
    env_id = os.getenv("VIDEO_FILE_ID")
    if env_id and env_id.strip():
        return env_id.strip()
    if os.path.exists(VIDEO_ID_FILE):
        saved = open(VIDEO_ID_FILE, encoding="utf-8").read().strip()
        return saved or None
    return None

# ─── Тексты ──────────────────────────────────────────────────────────────────

WELCOME_TEXT = (
    "Привет, {name}! 👋\n\n"
    "Меня зовут Александр. Я строю команду в реферальном бизнесе, который даёт "
    "возможность каждому выйти на реальный доход без офиса, графика и потолка.\n\n"
    "Записал для тебя короткое видео — посмотри, это займёт несколько минут. "
    "После него ты поймёшь, о чём вообще речь, как и какие деньги "
    "сможешь зарабатывать в партнёрстве со мной 👇"
)

AFTER_VIDEO_TEXT = (
    "Если тебе откликнулось — жми кнопку ниже и регистрируйся как партнёр.\n\n"
    "Это бесплатно и займёт 1 минуту 🚀"
)

AFTER_REG_TEXT = (
    "Отлично! 🎉\n\n"
    "Теперь нажми кнопку ниже — откроется мой личный диалог. "
    "Там уже будет готовое сообщение, просто отправь его мне 👇"
)

PRE_FILLED_MESSAGE = "Привет! Я зарегистрировался, я в твоей команде. Что делать дальше?"

# ─── Хэндлеры ────────────────────────────────────────────────────────────────

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    name = user.first_name or "друг"

    # Уведомление владельцу
    if OWNER_CHAT_ID:
        try:
            await context.bot.send_message(
                chat_id=OWNER_CHAT_ID,
                text=(
                    f"🔔 Новый лид!\n"
                    f"Имя: {user.full_name}\n"
                    f"Username: @{user.username or '—'}\n"
                    f"ID: {user.id}"
                )
            )
        except Exception as e:
            logger.warning(f"Не удалось уведомить владельца: {e}")

    # Приветствие
    caption = WELCOME_TEXT.format(name=name)
    if os.path.exists(WELCOME_PHOTO_PATH):
        with open(WELCOME_PHOTO_PATH, "rb") as photo:
            await update.message.reply_photo(photo=photo, caption=caption)
    else:
        await update.message.reply_text(caption)

    # Видео — сначала ищем загруженный file_id, иначе просим загрузить
    video_file_id = context.bot_data.get("video_file_id")
    if video_file_id:
        await update.message.reply_video(
            video=video_file_id,
            caption="Смотри видео до конца — а под ним кнопки 👇"
        )
        keyboard = [
            [InlineKeyboardButton("📝 Зарегистрироваться", url=REGISTRATION_URL)],
            [InlineKeyboardButton("✅ Я уже зарегистрировался", callback_data="registered")]
        ]
        await update.message.reply_text(
            AFTER_VIDEO_TEXT,
            reply_markup=InlineKeyboardMarkup(keyboard)
        )
    else:
        await update.message.reply_text(
            "⚠️ Видео ещё не загружено. Владелец бота добавит его в ближайшее время.\n\n"
            "Пока ты можешь зарегистрироваться по кнопке ниже:",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("📝 Зарегистрироваться", url=REGISTRATION_URL)
            ]])
        )


async def registered(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Пользователь нажал 'Я зарегистрировался' — даём ссылку на чат с владельцем."""
    query = update.callback_query
    await query.answer()

    import urllib.parse
    encoded_msg = urllib.parse.quote(PRE_FILLED_MESSAGE)
    chat_link = f"https://t.me/{OWNER_USERNAME}?text={encoded_msg}"

    keyboard = [[InlineKeyboardButton("💬 Написать Александру", url=chat_link)]]
    await query.message.reply_text(
        AFTER_REG_TEXT,
        reply_markup=InlineKeyboardMarkup(keyboard)
    )

    # Уведомление владельцу о регистрации
    if OWNER_CHAT_ID:
        user = update.effective_user
        try:
            await context.bot.send_message(
                chat_id=OWNER_CHAT_ID,
                text=(
                    f"✅ Лид зарегистрировался!\n"
                    f"Имя: {user.full_name}\n"
                    f"Username: @{user.username or '—'}\n"
                    f"ID: {user.id}"
                )
            )
        except Exception as e:
            logger.warning(f"Не удалось уведомить владельца: {e}")


async def save_video(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Владелец присылает видео в бот — сохраняем file_id."""
    user = update.effective_user
    if str(user.id) != str(OWNER_CHAT_ID):
        return  # игнорируем чужие видео

    video = update.message.video or update.message.document
    if video:
        context.bot_data["video_file_id"] = video.file_id
        # Сохраняем на диск, чтобы видео не слетало при перезапуске бота
        try:
            with open(VIDEO_ID_FILE, "w", encoding="utf-8") as f:
                f.write(video.file_id)
        except Exception as e:
            logger.warning(f"Не удалось сохранить file_id на диск: {e}")
        await update.message.reply_text(
            "✅ Видео сохранено! Теперь все новые пользователи будут его получать.\n\n"
            f"file_id:\n<code>{video.file_id}</code>\n\n"
            "Если бот на хостинге (Railway) — добавь этот file_id в переменную "
            "окружения <b>VIDEO_FILE_ID</b>, чтобы видео не слетало при редеплое.",
            parse_mode="HTML"
        )


async def my_id(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Служебная команда — узнать свой chat_id для OWNER_CHAT_ID."""
    await update.message.reply_text(
        f"Твой chat_id: {update.effective_user.id}"
    )


# ─── Диагностика запуска ─────────────────────────────────────────────────────

TOKEN_HELP = (
    "Открой @BotFather → /mybots → свой бот → API Token, скопируй строку целиком "
    "и вставь её в переменную BOT_TOKEN (на Railway: вкладка Variables). "
    "Токен выглядит так: 1234567890:AAxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx"
)


def check_token():
    """Проверяем токен ДО запуска, чтобы в логах была понятная причина,
    а не питоновский трейсбек."""
    if not BOT_TOKEN or not BOT_TOKEN.strip():
        logger.error("❌ НЕТ АВТОРИЗАЦИИ: переменная BOT_TOKEN не задана.")
        logger.error(TOKEN_HELP)
        raise SystemExit(1)

    token = BOT_TOKEN.strip()
    if token != BOT_TOKEN:
        logger.warning("⚠️ В BOT_TOKEN есть лишние пробелы по краям — обрезаю их.")
    if ":" not in token:
        logger.error("❌ НЕТ АВТОРИЗАЦИИ: BOT_TOKEN не похож на токен — в нём нет двоеточия.")
        logger.error(TOKEN_HELP)
        raise SystemExit(1)
    return token


async def on_startup(app: Application):
    """Спрашиваем у Telegram, кто мы. Если токен неверный — узнаем сразу."""
    me = await app.bot.get_me()
    logger.info(f"✅ Авторизация прошла: бот @{me.username} (id {me.id})")


async def on_error(update: object, context: ContextTypes.DEFAULT_TYPE):
    """Ловим ошибки во время работы и переводим их на человеческий язык."""
    error = context.error
    if isinstance(error, Conflict):
        logger.error(
            "❌ КОНФЛИКТ: с этим же токеном уже запущен другой экземпляр бота "
            "(например, локально на компьютере). Оставь работать только один — "
            "иначе Telegram будет отдавать сообщения то одному, то другому."
        )
    elif isinstance(error, InvalidToken):
        logger.error(f"❌ НЕТ АВТОРИЗАЦИИ: Telegram отклонил BOT_TOKEN. {TOKEN_HELP}")
    else:
        logger.exception("Ошибка при обработке обновления", exc_info=error)


# ─── Запуск ──────────────────────────────────────────────────────────────────

def main():
    token = check_token()
    app = (
        Application.builder()
        .token(token)
        .post_init(on_startup)
        .build()
    )
    app.add_error_handler(on_error)

    # Подхватываем ранее сохранённое видео, чтобы оно работало сразу после старта
    saved_video = load_video_file_id()
    if saved_video:
        app.bot_data["video_file_id"] = saved_video
        logger.info("Видео подхвачено из хранилища (file_id загружен)")
    else:
        logger.info("Видео пока не загружено — владельцу нужно отправить его боту")

    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("myid", my_id))
    app.add_handler(CallbackQueryHandler(registered, pattern="^registered$"))
    app.add_handler(MessageHandler(filters.VIDEO | filters.Document.VIDEO, save_video))

    logger.info("Бот запущен")
    try:
        app.run_polling()
    except InvalidToken:
        logger.error(
            "❌ НЕТ АВТОРИЗАЦИИ: Telegram ответил «Unauthorized» — токен неверный "
            "или отозван в @BotFather."
        )
        logger.error(TOKEN_HELP)
        raise SystemExit(1)
    except Conflict:
        logger.error(
            "❌ КОНФЛИКТ: с этим токеном уже работает другой экземпляр бота. "
            "Останови лишний (локальный на ПК или старый деплой) и запусти заново."
        )
        raise SystemExit(1)


if __name__ == "__main__":
    main()
