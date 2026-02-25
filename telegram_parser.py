"""
Парсер постов из открытого Telegram канала.
Использует публичный веб-превью t.me/s/<channel> без API ключей.
"""

import requests
import re
import time
import sys
from datetime import datetime
from bs4 import BeautifulSoup


def parse_channel(channel_name: str, output_file: str = "posts.txt", delay: float = 1.0):
    """
    Парсит все посты из открытого Telegram канала и сохраняет в txt файл.

    Args:
        channel_name: Имя канала (без @), например 'denpleada'
        output_file: Путь к выходному файлу
        delay: Задержка между запросами в секундах
    """
    base_url = f"https://t.me/s/{channel_name}"
    headers = {
        "User-Agent": (
            "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
            "AppleWebKit/537.36 (KHTML, like Gecko) "
            "Chrome/120.0.0.0 Safari/537.36"
        )
    }

    all_posts = []
    before_id = None
    page = 1

    print(f"Начинаю парсинг канала: @{channel_name}")
    print(f"URL: {base_url}")
    print("-" * 60)

    while True:
        url = base_url
        if before_id is not None:
            url = f"{base_url}?before={before_id}"

        try:
            response = requests.get(url, headers=headers, timeout=15)
            response.raise_for_status()
        except requests.RequestException as e:
            print(f"Ошибка запроса: {e}")
            break

        soup = BeautifulSoup(response.text, "html.parser")

        # Находим все посты на странице
        messages = soup.find_all("div", class_="tgme_widget_message_wrap")

        if not messages:
            print("Посты не найдены или канал недоступен.")
            break

        page_posts = []
        oldest_id = None

        for msg in messages:
            post = extract_post(msg)
            if post:
                page_posts.append(post)
                # Отслеживаем минимальный ID для пагинации
                if oldest_id is None or post["id"] < oldest_id:
                    oldest_id = post["id"]

        if not page_posts:
            break

        # Добавляем посты в начало общего списка (идём от новых к старым)
        all_posts = page_posts + all_posts

        print(f"Страница {page}: загружено {len(page_posts)} постов "
              f"(ID: {oldest_id} - {page_posts[-1]['id']})")

        # Проверяем, есть ли кнопка "загрузить ещё"
        load_more = soup.find("a", class_="tgme_widget_message_load_more")
        if not load_more or oldest_id is None or oldest_id == before_id:
            print(f"\nДостигнуто начало канала.")
            break

        before_id = oldest_id
        page += 1
        time.sleep(delay)

    # Сохраняем в файл
    if all_posts:
        save_posts(all_posts, output_file, channel_name)
    else:
        print("Нет постов для сохранения.")

    return all_posts


def extract_post(msg_wrap) -> dict | None:
    """Извлекает данные из HTML-блока одного поста."""
    # Находим основной контейнер поста
    msg = msg_wrap.find("div", class_="tgme_widget_message")
    if not msg:
        return None

    # ID поста
    post_id = None
    data_post = msg.get("data-post", "")
    if "/" in data_post:
        try:
            post_id = int(data_post.split("/")[-1])
        except ValueError:
            pass

    if post_id is None:
        return None

    # Текст поста
    text_div = msg.find("div", class_="tgme_widget_message_text")
    text = ""
    if text_div:
        # Заменяем <br> на перенос строки
        for br in text_div.find_all("br"):
            br.replace_with("\n")
        text = text_div.get_text(separator="")

    # Дата публикации
    date_str = ""
    time_tag = msg.find("time", class_="time")
    if time_tag:
        date_str = time_tag.get("datetime", "")

    # Медиа (фото/видео/документы)
    media_info = []
    if msg.find("div", class_="tgme_widget_message_photo_wrap"):
        media_info.append("[Фото]")
    if msg.find("div", class_="tgme_widget_message_video_wrap"):
        media_info.append("[Видео]")
    if msg.find("div", class_="tgme_widget_message_document_wrap"):
        media_info.append("[Документ]")
    if msg.find("div", class_="tgme_widget_message_sticker_wrap"):
        media_info.append("[Стикер]")
    if msg.find("div", class_="tgme_widget_message_poll"):
        media_info.append("[Опрос]")

    # Количество просмотров
    views = ""
    views_span = msg.find("span", class_="tgme_widget_message_views")
    if views_span:
        views = views_span.get_text(strip=True)

    return {
        "id": post_id,
        "date": date_str,
        "text": text.strip(),
        "media": media_info,
        "views": views,
    }


def save_posts(posts: list, output_file: str, channel_name: str):
    """Сохраняет список постов в txt файл."""
    # Сортируем по ID (от старых к новым)
    posts.sort(key=lambda p: p["id"])

    with open(output_file, "w", encoding="utf-8") as f:
        # Заголовок файла
        f.write(f"Телеграм канал: @{channel_name}\n")
        f.write(f"Дата парсинга: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
        f.write(f"Всего постов: {len(posts)}\n")
        f.write("=" * 60 + "\n\n")

        for post in posts:
            # Заголовок поста
            f.write(f"[Пост #{post['id']}]")
            if post["date"]:
                f.write(f"  Дата: {post['date']}")
            if post["views"]:
                f.write(f"  Просмотры: {post['views']}")
            f.write("\n")

            # Медиа
            if post["media"]:
                f.write("  " + " ".join(post["media"]) + "\n")

            # Текст
            if post["text"]:
                # Добавляем отступ к каждой строке текста
                indented = "\n".join("  " + line for line in post["text"].splitlines())
                f.write(indented + "\n")
            elif not post["media"]:
                f.write("  [Нет текста]\n")

            f.write("\n" + "-" * 60 + "\n\n")

    print(f"\nСохранено {len(posts)} постов в файл: {output_file}")


if __name__ == "__main__":
    # Настройки
    CHANNEL = "denpleada"
    OUTPUT_FILE = "denpleada_posts.txt"
    REQUEST_DELAY = 1.5  # секунды между запросами

    # Можно передать имя канала через аргумент командной строки
    if len(sys.argv) > 1:
        CHANNEL = sys.argv[1].lstrip("@")
    if len(sys.argv) > 2:
        OUTPUT_FILE = sys.argv[2]

    posts = parse_channel(CHANNEL, OUTPUT_FILE, REQUEST_DELAY)
    print(f"\nГотово! Всего загружено постов: {len(posts)}")
