import logging
import re
from io import BytesIO
from telegram import Update, ForceReply
from telegram.ext import Application, CommandHandler, MessageHandler, filters
from PIL import Image, ImageDraw, ImageFont

# Настройка логирования
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# --- НАСТРОЙКИ БОТА ---
TOKEN = "8169053682:AAG1X3FsayX3NATkAcyvBQpg1XP9UR54Qu4"


# --------------------

def wrap_text(text, font, max_width):
    """Переносит текст на несколько строк, если он превышает максимальную ширину."""
    lines = []

    # Если текст уже помещается в одну строку
    if font.getbbox(text)[2] <= max_width:
        return [text]

    words = text.split()
    current_line = words[0] if words else ''

    for word in words[1:]:
        # Проверяем ширину строки с добавлением следующего слова
        test_line = f"{current_line} {word}"
        if font.getbbox(test_line)[2] <= max_width:
            current_line = test_line
        else:
            lines.append(current_line)
            current_line = word

    lines.append(current_line)
    return lines


async def start(update: Update, context):
    """Обработчик команды /start."""
    user = update.effective_user
    await update.message.reply_html(
        rf"Привет, {user.mention_html()}! Я готов генерировать этикетки. Отправьте мне сообщение, содержащее информацию о поставке.",
        reply_markup=ForceReply(selective=True)
    )


async def help_command(update: Update, context):
    """Обработчик команды /help."""
    await update.message.reply_text(
        "Я генерирую этикетки для поставок. Отправьте мне сообщение в формате:\n\n"
        "Поставка по заказу [название поставки]\n"
        "Номер заказа [номер]\n"
        "Менеджер проекта [имя]\n"
        "Место встречи курьера: [место]\n"
        "Номер машины: [номер]\n"
        "Потребность в тележке: [информация]\n"
        "[ссылка]")


async def generate_label(update: Update, context):
    """
    Генерирует этикетку на основе сообщения, содержащего информацию о поставке.
    """
    # Логируем все входящие сообщения для отладки
    logger.info(f"Получено сообщение от @{update.message.from_user.username}")

    message_text = update.message.text

    # Фильтрация по содержанию сообщения - проверяем наличие "Поставка по заказу"
    logger.info(f"=== НОВОЕ СООБЩЕНИЕ ===")
    logger.info(f"Отправитель: @{update.message.from_user.username}")
    logger.info(f"Текст: {message_text[:100]}...")

    # Проверяем, содержит ли сообщение ключевую фразу "Поставка по заказу"
    if "Поставка по заказу" not in message_text:
        logger.info(f"Игнорируем сообщение: не содержит 'Поставка по заказу'")
        return

    # --- Парсинг данных из сообщения ---
    patterns = {
        'postavka': r"Поставка по заказу\s*(.*?)\n",
        'order': r"Номер заказа\s*(?:№\s*)?(\S+)",
        'manager': r"Менеджер проекта\s*(.*?)(?:\n|$)",
        'meeting_place': r"Место встречи курьера:\s*(.*?)(?:\n|$)",
        'car_number': r"Номер машины:\s*(.*?)(?:\n|$)",
        'trolley_need': r"Потребность в тележке:\s*(.*?)(?:\n|$)",
        'url': r"(https?://\S+)"
    }

    extracted = {}
    for key, pattern in patterns.items():
        match = re.search(pattern, message_text, re.IGNORECASE)
        extracted[key] = match.group(1).strip() if match else None

    postavka_info = extracted['postavka']
    order_number = extracted['order']
    manager_name = extracted['manager']
    meeting_place = extracted['meeting_place']
    car_number = extracted['car_number']
    trolley_need = extracted['trolley_need']
    url = extracted['url']

    # Логируем извлеченные данные для отладки
    logger.info(f"Извлечено: поставка='{postavka_info}', номер заказа='{order_number}', менеджер='{manager_name}'")
    logger.info(
        f"Дополнительно: место='{meeting_place}', машина='{car_number}', тележка='{trolley_need}', ссылка='{url}'")

    # Проверяем, что все необходимые данные найдены
    if not all([postavka_info, order_number, manager_name]):
        missing = []
        if not postavka_info: missing.append("'Поставка по заказу'")
        if not order_number: missing.append("'Номер заказа'")
        if not manager_name: missing.append("'Менеджер проекта'")

        await update.message.reply_text(
            f"❌ Не удалось найти: {', '.join(missing)}.\nПроверьте формат сообщения."
        )
        return

    try:
        # --- Создание изображения этикетки (40x60 мм при 300 DPI) - ПОРТРЕТНАЯ ОРИЕНТАЦИЯ ---
        # 1 дюйм = 25.4 мм
        # Ширина: 40 мм / 25.4 мм/дюйм * 300 DPI ≈ 472 пикселя
        # Высота: 60 мм / 25.4 мм/дюйм * 300 DPI ≈ 709 пикселей
        width_px, height_px = 472, 709  # НОВЫЙ РАЗМЕР: 40x60 мм

        # Создаем изображение с белым фоном
        img = Image.new('RGB', (width_px, height_px), color='white')
        draw = ImageDraw.Draw(img)

        # --- Настройка шрифтов ---
        try:
            # Пробуем разные возможные пути к стандартным шрифтам
            font_paths = [
                "arial.ttf",
                "arialbd.ttf",
                "C:/Windows/Fonts/arial.ttf",
                "C:/Windows/Fonts/tahoma.ttf",
                "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
            ]

            title_font = None
            info_font = None
            field_font = None
            underline_font = None

            for path in font_paths:
                try:
                    # Размеры шрифтов оставляем прежними (как в последней версии)
                    title_font = ImageFont.truetype(path, 32)  # Заголовок
                    info_font = ImageFont.truetype(path, 31)  # Основная информация
                    field_font = ImageFont.truetype(path, 29)  # Поля для заполнения
                    underline_font = ImageFont.truetype(path, 24)  # Шрифт для подчеркиваний
                    logger.info(f"Шрифт загружен: {path}")
                    break
                except (IOError, OSError):
                    continue

            # Если шрифты не найдены, используем стандартные
            if title_font is None:
                logger.warning("Шрифты не найдены, использую стандартные")
                title_font = ImageFont.load_default(32)
                info_font = ImageFont.load_default(31)
                field_font = ImageFont.load_default(29)
                underline_font = ImageFont.load_default(24)

        except Exception as font_error:
            logger.error(f"Ошибка загрузки шрифта: {font_error}")
            title_font = ImageFont.load_default(32)
            info_font = ImageFont.load_default(31)
            field_font = ImageFont.load_default(29)
            underline_font = ImageFont.load_default(24)

        # --- Рисуем рамку этикетки ---
        border_color = (200, 200, 200)  # Светло-серый
        draw.rectangle([8, 8, width_px - 8, height_px - 8], outline=border_color, width=3)

        # --- Размещаем текст на этикетке ---
        y_position = 25  # Начальный отступ сверху
        x_margin = 25  # Отступ слева и справа

        # Заголовок (по центру вверху)
        title_text = "ЭТИКЕТКА ПОСТАВКИ"
        title_width = draw.textlength(title_text, font=title_font)
        draw.text(((width_px - title_width) // 2, y_position), title_text, fill=(0, 0, 0), font=title_font)
        y_position += 50  # Отступ после заголовка

        # Разделительная линия под заголовком
        draw.line([x_margin, y_position, width_px - x_margin, y_position],
                  fill=(150, 150, 150), width=3)
        y_position += 25

        # Верхняя часть: информация о поставке
        # Максимальная ширина для текста
        max_text_width = width_px - 2 * x_margin - 10

        # Обрабатываем каждое поле с возможным переносом
        fields_to_draw = []

        # Поле "ПОСТАВКА:" с переносом
        postavka_lines = wrap_text(f"ПОСТАВКА: {postavka_info}", info_font, max_text_width)
        fields_to_draw.extend(postavka_lines)
        fields_to_draw.append("")  # Пустая строка для отступа

        # Поле "ЗАКАЗ №:"
        fields_to_draw.append(f"ЗАКАЗ №: {order_number}")

        # Поле "МЕНЕДЖЕР:" с возможным переносом
        manager_lines = wrap_text(f"МЕНЕДЖЕР: {manager_name}", info_font, max_text_width)
        fields_to_draw.extend(manager_lines)

        # Рисуем все строки
        for line in fields_to_draw:
            if line:
                draw.text((x_margin, y_position), line, fill=(0, 0, 0), font=info_font)
                y_position += 42
            else:
                y_position += 20

        y_position += 20

        # Горизонтальная разделительная линия между информацией и полями для заполнения
        draw.line([x_margin, y_position, width_px - x_margin, y_position],
                  fill=(180, 180, 180), width=2)
        y_position += 30

        # Нижняя часть: поля для заполнения
        fields = [
            ("ОБЩЕЕ КОЛ-ВО:", "_________________________"),
            ("", ""),
            ("КОЛ-ВО МЕСТ:", "_________________________"),
            ("", ""),
            ("ДАТА ПРИЁМКИ:", "")  # Без черточки
        ]

        for label, underline in fields:
            if label:
                draw.text((x_margin, y_position), label, fill=(0, 0, 0), font=field_font)
                y_position += 38
            if underline:
                draw.text((x_margin, y_position), underline, fill=(0, 0, 0), font=underline_font)
                y_position += 43
            elif label and not underline:
                y_position += 22

        # --- Сохраняем изображение в память ---
        bio = BytesIO()
        img.save(bio, 'PNG', quality=95, optimize=True)
        bio.seek(0)

        # --- Формируем информационную подпись ---
        caption_lines = [
            f"📦 Поставка: {postavka_info}",
            f"📋 Заказ: {order_number}"
        ]

        # Добавляем дополнительные поля, если они есть
        if meeting_place:
            caption_lines.append(f"📍 Место встречи курьера: {meeting_place}")
        if car_number:
            caption_lines.append(f"🚚 Номер машины: {car_number}")
        if trolley_need:
            caption_lines.append(f"🛒 Потребность в тележке: {trolley_need}")

        # Добавляем 2 пустые строки для лучшего визуального разделения перед ссылкой
        caption_lines.append("")  # Первая пустая строка
        caption_lines.append("")  # Вторая пустая строка

        if url:
            caption_lines.append(f"🔗 {url}")

        caption = "\n".join(caption_lines)

        # --- Отправляем результат ---
        await update.message.reply_photo(
            photo=bio,
            caption=caption
        )

        logger.info(f"Этикетка успешно создана для заказа {order_number}")

    except Exception as e:
        logger.error(f"Ошибка при создании этикетки: {e}", exc_info=True)
        error_msg = str(e)[:150]  # Ограничиваем длину сообщения об ошибке
        await update.message.reply_text(f"❌ Произошла ошибка: {error_msg}")


def main():
    """Запуск бота."""
    application = Application.builder().token(TOKEN).build()

    # Регистрация обработчиков
    application.add_handler(CommandHandler("start", start))
    application.add_handler(CommandHandler("help", help_command))

    # Обработчик текстовых сообщений (кроме команд)
    application.add_handler(
        MessageHandler(filters.TEXT & ~filters.COMMAND, generate_label)
    )

    logger.info("Бот запущен и ожидает сообщений...")
    application.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()