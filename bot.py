import os
from datetime import datetime

# ==========================
# 🔧 FFMPEG SOZLAMALARI
# ==========================

FFMPEG_BIN = r"C:\ffmpeg\bin"

# ffmpeg/ffprobe yo'lini PATH ga qo'shamiz (MUHIM: pydub importidan OLDIN!)
os.environ["PATH"] = FFMPEG_BIN + os.pathsep + os.environ.get("PATH", "")

from aiogram import Bot, Dispatcher, F
from aiogram.types import Message, FSInputFile 
from aiogram.enums import ParseMode
from pydub import AudioSegment
from aiogram.filters import CommandStart, Command
import asyncio

# pydub uchun konkret exe fayllarni ko'rsatamiz
AudioSegment.converter = os.path.join(FFMPEG_BIN, "ffmpeg.exe")
AudioSegment.ffprobe   = os.path.join(FFMPEG_BIN, "ffprobe.exe")

# ==========================
# 🔑 BOT TOKENI
# ==========================

BOT_TOKEN = "8205043805:AAHJUiGX1F_nJ-qPpd68rYefTPZTRqos8P8"

bot = Bot(token=BOT_TOKEN)
dp = Dispatcher()

# Foydalanuvchi audio fayllari ro'yxati
user_audios: dict[int, list[str]] = {}

# Birlashtirilgan fayl nomini kutayotganlar
waiting_for_name: dict[int, str] = {}

# Temp papka
TEMP_DIR = "temp_audios"
os.makedirs(TEMP_DIR, exist_ok=True)



# ======== YORDAMCHI FUNKSIYALAR ==========

def sanitize_filename(name: str) -> str:
    """
    Fayl nomidan notog'ri belgilarni olib tashlaydi.
    """
    bad_chars = r'\/:*?"<>|'
    for ch in bad_chars:
        name = name.replace(ch, "_")
    name = name.strip()
    if not name:
        name = "audio"
    return name


# ======== HANDLERLAR ==========

@dp.message(CommandStart())
async def start_handler(message: Message):
    user_id = message.from_user.id
    user_audios[user_id] = []
    await message.answer(
        "Assalomu alaykum! 😊\n\n"
        "Menga *diktafoningizdagi ovoz fayllarini* yuboring (audio/voice/document).\n"
        "Necha marta bo‘lsa ham yuborishingiz mumkin.\n\n"
        "Tugagach, /done yoki \"tayyor\" deb yozing.\n"
        "Men ularni bitta mp3 qilib birlashtiraman va oxirida fayl nomini so‘rayman. 🎧"
    )


@dp.message(Command("cancel"))
async def cancel_handler(message: Message):
    user_id = message.from_user.id
    user_audios.pop(user_id, None)
    waiting_for_name.pop(user_id, None)
    await message.answer("Jarayon bekor qilindi. Yangi bosqichni /start orqali boshlasangiz bo‘ladi.")


@dp.message(Command("done"))
async def done_handler(message: Message):
    user_id = message.from_user.id
    audio_list = user_audios.get(user_id, [])

    if not audio_list:
        await message.answer("Siz hali menga hech qanday audio yubormadingiz. Avval ovoz fayllarini tashlang.")
        return

    await message.answer("Ovozlarni birlashtiryapman, biroz kuting... ⏳")

    # AudioSegment yordamida barchasini birlashtiramiz
    merged = AudioSegment.empty()
    for path in audio_list:
        seg = AudioSegment.from_file(path)
        merged += seg

    # Birlashtirilgan faylni vaqtincha saqlaymiz
    merged_path = os.path.join(TEMP_DIR, f"merged_{user_id}.mp3")
    merged.export(merged_path, format="mp3")

    # Endi foydalanuvchidan nom so'raymiz
    waiting_for_name[user_id] = merged_path

    # Eski alohida fayllarni o'chiramiz
    for path in audio_list:
        try:
            os.remove(path)
        except:
            pass

    # Ro'yxatni tozalaymiz
    user_audios[user_id] = []

    await message.answer(
        "✅ Hamma ovozlar bitta mp3 ga birlashtirildi.\n"
        "Endi iltimos, *yangi mp3 fayl uchun nom* yozing (masalan: `Dars_1` yoki `Izohlar_0305`)."
    )


@dp.message(F.text.lower() == "tayyor")
async def tayyor_alias(message: Message):
    # "tayyor" so'zini ham /done kabi qabul qilamiz
    await done_handler(message)


@dp.message(F.voice | F.audio | F.document)
async def audio_handler(message: Message):
    user_id = message.from_user.id

    if user_id in waiting_for_name:
        await message.answer("Avval oldingi birlashtirilgan ovoz uchun nom kiriting, keyin davom etamiz 🙂")
        return

    if user_id not in user_audios:
        user_audios[user_id] = []

    # qaysi turdagi audio kelganini aniqlaymiz
    file_id = None
    ext = "ogg"
    size = None

    if message.voice:
        file_id = message.voice.file_id
        size = message.voice.file_size
        ext = "ogg"

    elif message.audio:
        file_id = message.audio.file_id
        size = message.audio.file_size
        # nomdan kengaytmani olamiz, bo'lmasa mp3 deymiz
        if message.audio.file_name and "." in message.audio.file_name:
            ext = message.audio.file_name.rsplit(".", 1)[-1]
        else:
            ext = "mp3"

    elif message.document:
        # faqat audio fayllarni qabul qilamiz
        mime = message.document.mime_type or ""
        if not mime.startswith("audio"):
            await message.answer("❗ Bu fayl audio emas. Iltimos, diktafon audio yoki voice yuboring.")
            return

        file_id = message.document.file_id
        size = message.document.file_size
        if message.document.file_name and "." in message.document.file_name:
            ext = message.document.file_name.rsplit(".", 1)[-1]
        else:
            ext = "mp3"

    # xavfsizlik uchun: agar baribir aniqlanmasa
    if not file_id:
        await message.answer("❗ Bu xabarni audio sifatida o‘qiy olmadim. Voice yoki audio fayl yuboring.")
        return

    # (ixtiyoriy) Hajm cheklovi – juda katta faylni oldindan to‘xtatib qo‘yish
    MAX_FILE_SIZE = 19 * 1024 * 1024  # 19 MB
    if size and size > MAX_FILE_SIZE:
        await message.answer(
            "❗ Bu audio juda katta (≈{:.1f} MB).\n"
            "Iltimos, 20 MB dan kichikroq qismlarga bo‘lib yuboring.".format(size / (1024 * 1024))
        )
        return

    # faylni yuklab olamiz
    file = await bot.get_file(file_id)
    filename = f"{user_id}_{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}.{ext}"
    file_path = os.path.join(TEMP_DIR, filename)
    await bot.download(file, destination=file_path)

    user_audios[user_id].append(file_path)

    await message.answer(
        f"🎙 Ovoz qabul qilindi.\n"
        f"Jami ovozlar soni: *{len(user_audios[user_id])} ta*.\n\n"
        "Yana tashlashingiz mumkin. Tugagach, /done yoki \"tayyor\" deb yozing."
    )


@dp.message(F.text)
async def name_handler(message: Message):
    """
    Agar foydalanuvchi birlashtirilgan fayl uchun nom kiritishi kerak bo'lsa,
    bu handler shu nomni qabul qiladi.
    """
    user_id = message.from_user.id

    if user_id not in waiting_for_name:
        # Oddiy matn – ayni jarayon bilan aloqasi yo'q.
        await message.answer(
            "Agar yangi jarayon boshlamoqchi bo'lsangiz, /start deb yozing.\n"
            "Yoki menga ovoz fayllarini tashlab, /done deb yozishingiz mumkin."
        )
        return

    merged_path = waiting_for_name[user_id]
    if not os.path.exists(merged_path):
        await message.answer("Birlashtirilgan fayl topilmadi. Iltimos, /start dan qayta boshlang.")
        waiting_for_name.pop(user_id, None)
        return

    raw_name = message.text
    clean_name = sanitize_filename(raw_name)
    final_path = os.path.join(TEMP_DIR, f"{clean_name}.mp3")

    try:
        os.replace(merged_path, final_path)
    except Exception as e:
        await message.answer(f"Faylni nomlashda xatolik yuz berdi: {e}\nQayta urinib ko'ring.")
        return

    audio_file = FSInputFile(final_path, filename=f"{clean_name}.mp3")
    await message.answer_audio(
        audio=audio_file,
        caption=f"✅ Tayyor!\nFayl nomi: *{clean_name}.mp3*"
    )

    # Holatni tozalaymiz
    waiting_for_name.pop(user_id, None)


async def main():
    print("Bot ishga tushdi...")
    await dp.start_polling(bot)


if __name__ == "__main__":
    asyncio.run(main())
