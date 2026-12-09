
 · PY
import html
import logging
import os
import random
import time
from pathlib import Path
 
from telegram import Update
from telegram.ext import (
    Application,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)
 
# ====== НАСТРОЙКИ ======
TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("Не задана переменная BOT_TOKEN")
 
# ID админов через запятую (переменная окружения ADMIN_IDS), например: 123456789,987654321
ADMIN_IDS = {int(x) for x in os.getenv("ADMIN_IDS", "").split(",") if x.strip()}
 
TRIGGER_WORDS = {"карточка", "/card", "брейнрот"}  # слова, на которые бот реагирует
COOLDOWN_SECONDS = 25  # пауза между попытками у одного человека в одном чате
IMAGES_DIR = Path("images")  # сюда кладёшь картинки: images/Tralalero Tralala.png
 
# Редкости: (шанс в «весах», эмодзи). Чем больше число — тем чаще выпадает.
RARITIES = {
    "Common":       (40,  "⚪"),
    "Rare":         (25,  "🔵"),
    "Epic":         (13,  "🟣"),
    "Legendary":    (7,   "🟡"),
    "Mythic":       (3.5, "🔴"),
    "Brainrot God": (2.2, "🌈"),
    "Secret":       (1.5, "⬛"),
    "OG":           (0.3, "👑"),
}
 
# Карточки: редкость -> список персонажей. Добавляй и меняй как хочешь.
CARDS = {
    "Common": ["Noobini Pizzanini", "Lirili Larila", "Tim Cheese", "Fluriflura"],
    "Rare": ["Trippi Troppi", "Los TungTunTungcitos", "Gangster Footera", "Bandito Bobritto"],
    "Epic": ["Cappuccino Assassino", "Brr Brr Patapim", "Trulimero Trulicina", "Bambini Crostini"],
    "Legendary": ["Ballerina Cappuccina", "Chimpanzini Bananini", "Burbaloni Loliloli"],
    "Mythic": ["Bombardiro Crocodilo", "Tralalero Tralala", "Frigo Camelo"],
    "Brainrot God": ["La Vacca Saturno Saturnita", "Los Tralaleritos", "Graipuss Medussi"],
    "Secret": ["La Grande Combinasion", "Garama and Madundung", "Dragon Cannelloni"],
    "OG": ["Strawberry Elephant", "Skibidi Toilet", "Strawberry Headless Horseman"],
}
 
# ========================
 
logging.basicConfig(level=logging.WARNING)
last_try: dict[tuple[int, int], float] = {}
giveaways: dict[int, dict] = {}  # chat_id -> данные розыгрыша
ALL_CARDS = {n.lower(): n for names in CARDS.values() for n in names}
 
 
def roll_card():
    names = list(RARITIES)
    weights = [RARITIES[r][0] for r in names]
    rarity = random.choices(names, weights=weights, k=1)[0]
    return rarity, random.choice(CARDS[rarity])
 
 
def find_image(name: str):
    for ext in ("png", "jpg", "jpeg", "webp"):
        p = IMAGES_DIR / f"{name}.{ext}"
        if p.exists():
            return p
    return None
 
 
async def give_card(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    key = (chat.id, user.id)
 
    now = time.time()
    wait = COOLDOWN_SECONDS - (now - last_try.get(key, 0))
    if wait > 0:
        await msg.reply_text(f"⏳ Подожди ещё {int(wait) + 1} сек.")
        return
    last_try[key] = now
 
    rarity, name = roll_card()
    emoji = RARITIES[rarity][1]
    caption = (
        f"{emoji} {html.escape(user.first_name)} получил карточку!\n\n"
        f"<b>{name}</b>\nРедкость: <b>{rarity}</b>"
    )
 
    img = find_image(name)
    if img:
        with open(img, "rb") as f:
            await msg.reply_photo(f, caption=caption, parse_mode="HTML")
    else:
        await msg.reply_text(caption, parse_mode="HTML")
 
    # Проверка победителя розыгрыша
    gw = giveaways.get(chat.id)
    if gw and gw["card"] == name:
        del giveaways[chat.id]
        await msg.reply_text(
            f"🏆 {user.mention_html()} выбил(а) <b>{html.escape(name)}</b> "
            f"и выигрывает: <b>{html.escape(gw['prize'])}</b>!\n"
            f"Админ свяжется для выдачи приза.",
            parse_mode="HTML",
        )
        try:
            uname = f"@{user.username}" if user.username else "без username"
            await context.bot.send_message(
                gw["admin"],
                f"Победитель розыгрыша в чате «{chat.title}»: "
                f"{user.full_name} ({uname}, id {user.id}). Приз: {gw['prize']}",
            )
        except Exception:
            pass
 
 
async def on_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = (update.effective_message.text or "").strip().lower()
    if text in TRIGGER_WORDS:
        await give_card(update, context)
 
 
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    words = ", ".join(sorted(TRIGGER_WORDS))
    await update.effective_message.reply_text(
        f"Привет! Напиши одно из слов: {words} — или команду /card, и я выдам случайную карточку."
    )
 
 
async def giveaway(update: Update, context: ContextTypes.DEFAULT_TYPE):
    msg = update.effective_message
    user = update.effective_user
    chat = update.effective_chat
    if user.id not in ADMIN_IDS:
        await msg.reply_text("Эта команда только для админа.")
        return
 
    text = (msg.text or "").partition(" ")[2]
    card_part, sep, prize = text.partition("|")
    card_key = card_part.strip().lower()
    prize = prize.strip()
    if not sep or not prize or card_key not in ALL_CARDS:
        await msg.reply_text(
            "Формат: /giveaway Название карточки | Приз\n"
            "Название должно совпадать с карточкой из списка."
        )
        return
 
    name = ALL_CARDS[card_key]
    giveaways[chat.id] = {"card": name, "prize": prize, "admin": user.id}
    await msg.reply_text(
        f"🎁 <b>РОЗЫГРЫШ!</b>\n\n"
        f"Выбей карточку <b>{html.escape(name)}</b> и забери приз: "
        f"<b>{html.escape(prize)}</b>\n\n"
        f"Побеждает первый, кому она выпадет. Пиши «карточка» и пробуй удачу!",
        parse_mode="HTML",
    )
 
 
async def stop_giveaway(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id not in ADMIN_IDS:
        return
    if giveaways.pop(update.effective_chat.id, None):
        await update.effective_message.reply_text("Розыгрыш отменён.")
    else:
        await update.effective_message.reply_text("Активного розыгрыша нет.")
 
 
def main():
    app = Application.builder().token(TOKEN).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("card", give_card))
    app.add_handler(CommandHandler("giveaway", giveaway))
    app.add_handler(CommandHandler("stopgiveaway", stop_giveaway))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.run_polling()
 
 
if __name__ == "__main__":
    main()
