import os
import time
import random
import json
from pathlib import Path
from dotenv import load_dotenv
from instagrapi import Client
from instagrapi.mixins.challenge import ChallengeChoice
from instagrapi.exceptions import LoginRequired, MediaNotFound

load_dotenv()

SESSION_FILE = Path("session.json")

LOVE_HASHTAGS = [
    "liloandstitchdisney",
]

DELAY_BETWEEN_SENDS = [0, 0]  # секунд, reel бүрийн хооронд
DELAY_BETWEEN_BATCHES = [0, 0]  # секунд, batch хайлт бүрийн хооронд
REELS_PER_HASHTAG = 100


def challenge_code_handler(username, choice):
    """Instagram challenge баталгаажуулалтын кодыг terminal-аас авна."""
    if choice == ChallengeChoice.EMAIL:
        print("📧 Instagram таны email рүү баталгаажуулалтын код илгээлээ.")
    elif choice == ChallengeChoice.SMS:
        print("📱 Instagram таны утас руу баталгаажуулалтын код илгээлээ.")
    else:
        print("🔑 Instagram баталгаажуулалтын код шаардаж байна.")
    code = input("🔢 Кодоо оруулна уу: ").strip()
    return code


def create_client() -> Client:
    cl = Client()
    cl.delay_range = [2, 5]
    cl.challenge_code_handler = challenge_code_handler
    return cl


def login(cl: Client) -> None:
    username = os.getenv("IG_USERNAME")
    password = os.getenv("IG_PASSWORD")

    if not username or not password:
        print("❌ IG_USERNAME эсвэл IG_PASSWORD .env файлд тохируулаагүй байна!")
        raise SystemExit(1)

    # Try to reuse session
    if SESSION_FILE.exists():
        try:
            raw = SESSION_FILE.read_text().strip()
            if raw:
                session_data = json.loads(raw)
                cl.set_settings(session_data)
                cl.login(username, password)
                cl.get_timeline_feed()
                print("✅ Session ашиглан нэвтэрлээ!")
                return
            else:
                SESSION_FILE.unlink(missing_ok=True)
        except LoginRequired:
            print("⚠️  Session хугацаа дууссан, шинээр нэвтэрч байна...")
            SESSION_FILE.unlink(missing_ok=True)
        except Exception as e:
            print(f"⚠️  Session алдаа: {e}, шинээр нэвтэрч байна...")
            SESSION_FILE.unlink(missing_ok=True)

    # Fresh login
    try:
        print(f"🔐 @{username} нэвтэрч байна...")
        cl.login(username, password)
        # Save session
        settings = cl.get_settings()
        SESSION_FILE.write_text(json.dumps(settings))
        print(f"✅ @{username} амжилттай нэвтэрлээ!")
    except Exception as e:
        print(f"❌ Нэвтрэх алдаа: {e}")
        import traceback
        traceback.print_exc()
        raise SystemExit(1)


def get_target_user_id(cl: Client) -> int:
    target = os.getenv("TARGET_USERNAME")
    if not target:
        print("❌ TARGET_USERNAME .env файлд тохируулаагүй байна!")
        raise SystemExit(1)

    try:
        user_id = cl.user_id_from_username(target)
        user_info = cl.user_info(user_id)
        print(f"🎯 Илгээх хэрэглэгч: @{target} ({user_info.full_name})")
        return user_id
    except Exception as e:
        print(f"❌ Хэрэглэгч олдсонгүй: @{target} - {e}")
        raise SystemExit(1)


def fetch_love_reels(cl: Client) -> list:
    """Бүх hashtag-ийг зэрэг агуулсан reels-үүдийг хайна."""
    all_candidates = {}
    for search_tag in LOVE_HASHTAGS:
        print(f"🔍 #{search_tag} hashtag-аар reels хайж байна...")
        try:
            medias = cl.hashtag_medias_recent(search_tag, amount=REELS_PER_HASHTAG)
            reels = [m for m in medias if m.media_type == 2 and m.product_type == "clips"]
            for r in reels:
                all_candidates[r.pk] = r
            print(f"   #{search_tag} → {len(reels)} reel олдлоо")
        except LoginRequired:
            print("   ⚠️  Session дууссан, дахин нэвтэрч байна...")
            username = os.getenv("IG_USERNAME")
            password = os.getenv("IG_PASSWORD")
            cl.login(username, password)
            try:
                medias = cl.hashtag_medias_recent(search_tag, amount=REELS_PER_HASHTAG)
                reels = [m for m in medias if m.media_type == 2 and m.product_type == "clips"]
                for r in reels:
                    all_candidates[r.pk] = r
                print(f"   #{search_tag} → {len(reels)} reel олдлоо")
            except Exception as e2:
                print(f"   ⚠️  #{search_tag} алдаа: {e2}")
        except Exception as e:
            print(f"   ⚠️  #{search_tag} алдаа: {e}")

    candidates = list(all_candidates.values())
    print(f"📊 Нийт давхардалгүй: {len(candidates)} reel")

    random.shuffle(candidates)
    return candidates


def send_reel(cl: Client, media_id: str, user_id: int) -> bool:
    """Нэг reel-ийг хэрэглэгч рүү DM-ээр илгээнэ."""
    try:
        cl.direct_media_share(media_id=media_id, user_ids=[user_id])
        return True
    except MediaNotFound:
        print("   ⚠️  Reel олдсонгүй, алгасаж байна...")
        return False
    except Exception as e:
        print(f"   ⚠️  Илгээх алдаа: {e}")
        return False


def send_batch(cl: Client, user_id: int, sent_ids: set) -> int:
    """Reels хайж, олдсон бүгдийг шууд илгээнэ. Илгээсэн тоог буцаана."""
    reels = fetch_love_reels(cl)

    if not reels:
        print("😕 Ямар ч reel олдсонгүй, дараагийн batch-д оролдоно...")
        return 0

    # Өмнө илгээсэн reel-үүдийг алгасах
    new_reels = [r for r in reels if r.pk not in sent_ids]
    if not new_reels:
        print("⏭️  Бүх reel өмнө илгээгдсэн, дараагийн hashtag-д шилжинэ...")
        return 0

    sent_count = 0
    for i, reel in enumerate(new_reels):
        print(f"💌 [{i+1}/{len(new_reels)}] Reel илгээж байна (ID: {reel.pk})...")

        if send_reel(cl, str(reel.pk), user_id):
            sent_ids.add(reel.pk)
            sent_count += 1
            caption_preview = (reel.caption_text or "")[:60]
            print(f"   ✅ Илгээлээ! ({caption_preview})")
        else:
            print("   ❌ Алгасав.")


    return sent_count


def main():
    print("=" * 50)
    print("  💕 Instagram Love Reel Auto-Sender")
    print("=" * 50)
    print()

    cl = create_client()
    login(cl)
    user_id = get_target_user_id(cl)

    sent_ids = set()
    total_sent = 0

    print()
    print("📌 Сонголт:")
    print("   1. Hashtag-аар хайх")
    print("   2. Search хайлтаар (keyword)")
    print("   3. Хэрэглэгчийн бүх reel илгээх (username)")
    mode = input("👉 Сонго (1, 2, 3): ").strip()

    all_reels = {}

    if mode == "3":
        source_user = input("📱 Хэрэглэгчийн username: @").strip().lstrip("@")
        if not source_user:
            print("❌ Username оруулаагүй!")
            return

        print("   1. Зөвхөн Reel илгээх")
        print("   2. Зөвхөн Post илгээх")
        print("   3. Бүгдийг илгээх")
        media_mode = input("👉 Сонго (1, 2, 3): ").strip()

        print(f"\n🔍 @{source_user} хэрэглэгчийн медиа татаж байна...")
        try:
            source_id = cl.user_id_from_username(source_user)
            source_info = cl.user_info(source_id)
            print(f"   👤 @{source_user} ({source_info.full_name}) - {source_info.media_count} пост")

            medias = cl.user_medias(source_id, amount=0)
            for m in medias:
                if media_mode == "1":
                    if m.media_type == 2 and m.product_type == "clips":
                        all_reels[m.pk] = m
                elif media_mode == "2":
                    if m.media_type == 1 or m.media_type == 8:
                        all_reels[m.pk] = m
                else:
                    all_reels[m.pk] = m

            label = "reel" if media_mode == "1" else "post" if media_mode == "2" else "медиа"
            print(f"   🎬 {len(all_reels)} {label} олдлоо!")
        except Exception as e:
            print(f"   ⚠️ {e}")

    elif mode == "2":
        search_query = input("🔍 Хайх үг оруул: ").strip()
        if not search_query:
            print("❌ Хайх үг оруулаагүй!")
            return

        print(f"\n🔍 \"{search_query}\" хайж байна...")
        try:
            results = cl.fbsearch_topsearch_flat(search_query)
            for item in results:
                if hasattr(item, 'media_type') and item.media_type == 2:
                    all_reels[item.pk] = item
            print(f"   → {len(all_reels)} reel олдлоо")
        except Exception as e:
            print(f"   ⚠️ {e}")

        try:
            found_tags = cl.search_hashtags(search_query)
            for ht in found_tags[:5]:
                tag_name = ht.name
                print(f"🔍 #{tag_name} хайж байна...")
                try:
                    medias = cl.hashtag_medias_recent(tag_name, amount=REELS_PER_HASHTAG)
                    for m in medias:
                        if m.media_type == 2 and m.product_type == "clips":
                            all_reels[m.pk] = m
                    print(f"   #{tag_name} → нийт {len(all_reels)} reel")
                except Exception as e:
                    print(f"   ⚠️ {e}")
        except Exception as e:
            print(f"   ⚠️ {e}")
    else:
        raw = input("🏷️ Hashtag (жнь: cute,love): ").strip()
        if not raw:
            print("❌ Hashtag оруулаагүй!")
            return
        hashtags = [t.strip().lstrip("#") for t in raw.replace(" ", ",").split(",") if t.strip()]
        LOVE_HASHTAGS.clear()
        LOVE_HASHTAGS.extend(hashtags)
        print(f"🏷️  Хайх: {' '.join(f'#{t}' for t in hashtags)}\n")
        reels = fetch_love_reels(cl)
        for r in reels:
            all_reels[r.pk] = r

    new_reels = [r for r in all_reels.values() if r.pk not in sent_ids]
    if not new_reels:
        print("😕 Reel олдсонгүй.")
        return

    print(f"\n💌 {len(new_reels)} reel олдлоо! Илгээж эхэлж байна... (Ctrl+C = зогсоох)\n")

    try:
        for i, reel in enumerate(new_reels):
            print(f"💌 [{i+1}/{len(new_reels)}] ID: {reel.pk}")
            if send_reel(cl, str(reel.pk), user_id):
                sent_ids.add(reel.pk)
                total_sent += 1
                print(f"   ✅ Илгээлээ!")
            else:
                print("   ❌ Алгасав.")

        print(f"\n🏁 Дууслаа! Нийт {total_sent} reel илгээлээ.")
    except KeyboardInterrupt:
        print(f"\n\n🛑 Зогсоолоо! Нийт {total_sent} reel илгээлээ.")


if __name__ == "__main__":
    main()
