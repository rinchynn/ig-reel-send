"""1000 reel-г 1 хүнд хамгийн хурдаар илгээх script."""
import os
import json
import random
from pathlib import Path
from dotenv import load_dotenv
from instagrapi import Client
from instagrapi.mixins.challenge import ChallengeChoice
from instagrapi.exceptions import MediaNotFound

load_dotenv()

SESSION_FILE = Path("session.json")
GOAL = 1000


def challenge_code_handler(username, choice):
    if choice == ChallengeChoice.EMAIL:
        print("📧 Email рүү код илгээлээ.")
    elif choice == ChallengeChoice.SMS:
        print("📱 Утас руу код илгээлээ.")
    else:
        print("🔑 Баталгаажуулах код шаардаж байна.")
    return input("🔢 Кодоо оруулна уу: ").strip()


def login(cl):
    username = input("📱 Instagram хаяг: ").strip()
    password = input("🔑 Нууц үг: ").strip()

    session_file = Path(f"session_{username}.json")
    if session_file.exists():
        try:
            raw = session_file.read_text().strip()
            if raw:
                cl.set_settings(json.loads(raw))
                cl.login(username, password)
                cl.get_timeline_feed()
                print("✅ Session ашиглан нэвтэрлээ!")
                return username
        except Exception as e:
            print(f"⚠️ Session алдаа: {e}")
            session_file.unlink(missing_ok=True)

    print(f"🔐 @{username} нэвтэрч байна...")
    cl.login(username, password)
    session_file.write_text(json.dumps(cl.get_settings()))
    print(f"✅ @{username} нэвтэрлээ!")
    return username


def main():
    print("=" * 50)
    print("  🚀 1000 REEL BLAST - Хамгийн хурдан илгээгч")
    print("=" * 50)

    cl = Client()
    cl.delay_range = [1, 2]
    cl.challenge_code_handler = challenge_code_handler

    username = login(cl)

    target = input("🎯 Илгээх хүний username: @").strip().lstrip("@")
    user_id = cl.user_id_from_username(target)
    user_info = cl.user_info(user_id)
    print(f"🎯 @{target} ({user_info.full_name})")

    sent_ids = set()
    total_sent = 0

    print(f"\n🔥 {GOAL} reel илгээж эхэлж байна... (Ctrl+C = зогсоох)")
    print("📡 Explore feed-ээс reel татаж илгээнэ\n")

    try:
        round_num = 0
        while total_sent < GOAL:
            round_num += 1
            print(f"\n━━━ Round {round_num} | Илгээсэн: {total_sent}/{GOAL} ━━━")

            # Grab reels from multiple sources
            all_reels = {}

            # Олон түгээмэл hashtag-аар автомат хайлт
            auto_tags = ["reels", "viral", "trending", "funny", "love", "cute", "fyp", "explore", "memes", "comedy"]
            random.shuffle(auto_tags)
            for tag in auto_tags[:4]:
                print(f"🔍 #{tag} хайж байна...")
                try:
                    medias = cl.hashtag_medias_recent(tag, amount=100)
                    for m in medias:
                        if m.media_type == 2 and m.product_type == "clips":
                            all_reels[m.pk] = m
                    print(f"   #{tag} → нийт {len(all_reels)} reel")
                except Exception as e:
                    print(f"   ⚠️ {e}")
                if len(all_reels) >= 100:
                    break

            new_reels = [r for r in all_reels.values() if r.pk not in sent_ids]
            if not new_reels:
                print("😕 Шинэ reel олдсонгүй, 5 сек дараа дахин оролдоно...")
                import time
                time.sleep(5)
                continue

            random.shuffle(new_reels)
            remaining = GOAL - total_sent
            batch = new_reels[:remaining]

            print(f"💌 {len(batch)} reel илгээж байна... (delay-гүй)")

            for i, reel in enumerate(batch):
                try:
                    cl.direct_media_share(media_id=str(reel.pk), user_ids=[user_id])
                    sent_ids.add(reel.pk)
                    total_sent += 1
                    print(f"   ✅ [{total_sent}/{GOAL}]")
                except MediaNotFound:
                    print(f"   ⚠️ Олдсонгүй, алгасав")
                except Exception as e:
                    err = str(e)
                    print(f"   ❌ {err[:80]}")
                    if "flood" in err.lower() or "wait" in err.lower() or "limit" in err.lower():
                        print("   ⏳ Instagram хязгаарлалт! 30 сек хүлээж байна...")
                        import time
                        time.sleep(30)

                if total_sent >= GOAL:
                    break

    except KeyboardInterrupt:
        pass

    print(f"\n{'='*50}")
    print(f"  🏁 Дууслаа! Нийт {total_sent} reel илгээлээ!")
    print(f"{'='*50}")


if __name__ == "__main__":
    main()
