import os
import time
import random
import json
import uuid
import threading
from pathlib import Path
from flask import Flask, render_template, request, jsonify, session
from dotenv import load_dotenv
from instagrapi import Client
from instagrapi.mixins.challenge import ChallengeChoice
from instagrapi.exceptions import LoginRequired, MediaNotFound

load_dotenv()

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "irs-secret-key-change-me")

DELAY_BETWEEN_SENDS = 6
REELS_PER_HASHTAG = 100
# Per-user sessions: sid -> user_state
sessions = {}
sessions_lock = threading.Lock()


def get_sid():
    if "sid" not in session:
        session["sid"] = str(uuid.uuid4())
    return session["sid"]


def get_user_state():
    sid = get_sid()
    with sessions_lock:
        if sid not in sessions:
            sessions[sid] = {
                "logged_in": False,
                "username": "",
                "targets": [],
                "sending": False,
                "logs": [],
                "total_sent": 0,
                "current_batch_sent": 0,
                "current_batch_total": 0,
                "sent_ids": set(),
                "challenge_pending": False,
                "cl": None,
                "challenge_code": None,
                "challenge_event": threading.Event(),
            }
        return sessions[sid]


def add_log(st, msg):
    st["logs"].append(msg)
    if len(st["logs"]) > 200:
        st["logs"] = st["logs"][-200:]


def challenge_code_handler_for(st):
    def handler(username, choice):
        st["challenge_code"] = None
        st["challenge_pending"] = True
        add_log(st, "📩 Instagram баталгаажуулах код илгээлээ! Кодоо оруулна уу.")
        st["challenge_event"].clear()
        st["challenge_event"].wait(timeout=120)
        st["challenge_pending"] = False
        return st["challenge_code"] or ""
    return handler


def do_login(st, username, password, proxy=None):
    cl = Client()
    cl.delay_range = [2, 5]
    cl.challenge_code_handler = challenge_code_handler_for(st)

    if proxy:
        cl.set_proxy(proxy)
        add_log(st, "🌐 Proxy тохируулав")

    session_file = Path(f"session_{username}.json")

    if session_file.exists():
        try:
            raw = session_file.read_text().strip()
            if raw:
                session_data = json.loads(raw)
                cl.set_settings(session_data)
                cl.login(username, password)
                cl.get_timeline_feed()
                add_log(st, "✅ Session ашиглан нэвтэрлээ!")
                st["cl"] = cl
                st["logged_in"] = True
                st["username"] = username
                return True
        except Exception as e:
            add_log(st, f"⚠️ Session алдаа: {e}")
            session_file.unlink(missing_ok=True)

    try:
        add_log(st, f"🔐 @{username} нэвтэрч байна...")
        cl.login(username, password)
        session_file.write_text(json.dumps(cl.get_settings()))
        add_log(st, f"✅ @{username} амжилттай нэвтэрлээ!")
        st["cl"] = cl
        st["logged_in"] = True
        st["username"] = username
        return True
    except Exception as e:
        add_log(st, f"❌ Нэвтрэх алдаа: {e}")
        return False


def add_target(st, target):
    for t in st["targets"]:
        if t["username"].lower() == target.lower():
            add_log(st, f"⚠️ @{target} аль хэдийн нэмэгдсэн!")
            return False
    try:
        cl = st["cl"]
        user_id = cl.user_id_from_username(target)
        user_info = cl.user_info(user_id)
        st["targets"].append({
            "username": target,
            "fullname": user_info.full_name,
            "user_id": user_id,
        })
        add_log(st, f"🎯 Нэмлээ: @{target} ({user_info.full_name})")
        return True
    except Exception as e:
        add_log(st, f"❌ Хэрэглэгч олдсонгүй: @{target} - {e}")
        return False


def remove_target(st, target):
    st["targets"] = [t for t in st["targets"] if t["username"].lower() != target.lower()]
    add_log(st, f"🗑️ @{target} хаслаа!")


def send_reels_worker(st, hashtags):
    st["sending"] = True
    st["current_batch_sent"] = 0
    cl = st["cl"]

    try:
        all_candidates = {}
        for tag in hashtags:
            add_log(st, f"🔍 #{tag} hashtag-аар reels хайж байна...")
            try:
                medias = cl.hashtag_medias_recent(tag, amount=REELS_PER_HASHTAG)
                reels = [m for m in medias if m.media_type == 2 and m.product_type == "clips"]
                for r in reels:
                    all_candidates[r.pk] = r
                add_log(st, f"   #{tag} → {len(reels)} reel олдлоо")
            except Exception as e:
                add_log(st, f"   ⚠️ #{tag} алдаа: {e}")

        candidates = list(all_candidates.values())
        add_log(st, f"📊 Нийт: {len(candidates)} reel")

        if len(hashtags) > 1:
            matched = [r for r in candidates if all(
                f"#{t.lower()}" in (r.caption_text or "").lower() for t in hashtags
            )]
            tags_str = " ".join(f"#{t}" for t in hashtags)
            add_log(st, f"🎯 {tags_str} бүгдийг агуулсан: {len(matched)}/{len(candidates)}")
            candidates = matched

        new_reels = [r for r in candidates if r.pk not in st["sent_ids"]]
        if not new_reels:
            add_log(st, "😕 Илгээх шинэ reel олдсонгүй.")
            st["sending"] = False
            return

        random.shuffle(new_reels)
        st["current_batch_total"] = len(new_reels)
        add_log(st, f"💌 {len(new_reels)} reel илгээж эхэлж байна...")

        user_ids = [t["user_id"] for t in st["targets"]]
        if not user_ids:
            add_log(st, "❌ Илгээх хүн нэмээгүй байна!")
            st["sending"] = False
            return

        target_names = ", ".join(f"@{t['username']}" for t in st["targets"])
        add_log(st, f"👥 Илгээх хүмүүс: {target_names}")

        for i, reel in enumerate(new_reels):
            if not st["sending"]:
                add_log(st, "🛑 Хэрэглэгч зогсоосон.")
                break

            add_log(st, f"💌 [{i+1}/{len(new_reels)}] ID: {reel.pk}")
            try:
                cl.direct_media_share(media_id=str(reel.pk), user_ids=user_ids)
                st["sent_ids"].add(reel.pk)
                st["total_sent"] += 1
                st["current_batch_sent"] += 1
                caption = (reel.caption_text or "")[:50]
                add_log(st, f"   ✅ Илгээлээ! ({caption})")
            except MediaNotFound:
                add_log(st, "   ⚠️ Reel олдсонгүй, алгасав.")
            except Exception as e:
                add_log(st, f"   ⚠️ Алдаа: {e}")

            if i < len(new_reels) - 1 and st["sending"]:
                time.sleep(DELAY_BETWEEN_SENDS)

        add_log(st, f"🏁 Дууслаа! Энэ удаад {st['current_batch_sent']} илгээлээ.")
    except Exception as e:
        add_log(st, f"❌ Алдаа: {e}")
    finally:
        st["sending"] = False


# Routes
@app.route("/")
def index():
    return render_template("index.html")


@app.route("/api/status")
def api_status():
    st = get_user_state()
    return jsonify({
        "logged_in": st["logged_in"],
        "username": st["username"],
        "targets": st["targets"],
        "sending": st["sending"],
        "total_sent": st["total_sent"],
        "current_batch_sent": st["current_batch_sent"],
        "current_batch_total": st["current_batch_total"],
        "challenge_pending": st["challenge_pending"],
    })


@app.route("/api/logs")
def api_logs():
    st = get_user_state()
    after = int(request.args.get("after", 0))
    return jsonify({"logs": st["logs"][after:]})


@app.route("/api/send", methods=["POST"])
def api_send():
    st = get_user_state()
    if st["sending"]:
        return jsonify({"error": "Аль хэдийн илгээж байна!"}), 400

    data = request.json
    raw = data.get("hashtags", "").strip()
    if not raw:
        return jsonify({"error": "Hashtag оруулна уу!"}), 400

    tags = [t.strip().lstrip("#") for t in raw.replace(" ", ",").split(",") if t.strip()]
    tags_str = " ".join(f"#{t}" for t in tags)
    add_log(st, f"🏷️ Хайх: {tags_str}")

    threading.Thread(target=send_reels_worker, args=(st, tags), daemon=True).start()
    return jsonify({"ok": True, "hashtags": tags})


def login_worker(st, username, password, proxy=None):
    if do_login(st, username, password, proxy):
        add_log(st, "🚀 Нэвтэрлээ! Илгээх хүн нэмээд hashtag оруулаарай.")


@app.route("/api/login", methods=["POST"])
def api_login():
    st = get_user_state()
    data = request.json
    username = (data.get("username") or "").strip()
    password = (data.get("password") or "").strip()
    proxy = (data.get("proxy") or "").strip() or None

    if not username or not password:
        return jsonify({"error": "Хаяг болон нууц үг оруулна үү!"}), 400

    # Reset state
    st["logged_in"] = False
    st["username"] = ""
    st["targets"] = []
    st["logs"] = []
    st["total_sent"] = 0
    st["current_batch_sent"] = 0
    st["current_batch_total"] = 0
    st["sent_ids"] = set()
    st["challenge_pending"] = False
    st["cl"] = None

    threading.Thread(target=login_worker, args=(st, username, password, proxy), daemon=True).start()
    return jsonify({"ok": True, "async": True})


@app.route("/api/challenge", methods=["POST"])
def api_challenge():
    st = get_user_state()
    data = request.json
    code = (data.get("code") or "").strip()
    if not code:
        return jsonify({"error": "Код оруулна уу!"}), 400
    st["challenge_code"] = code
    st["challenge_event"].set()
    add_log(st, f"🔑 Код орууллаа: {code}")
    return jsonify({"ok": True})


@app.route("/api/add_target", methods=["POST"])
def api_add_target():
    st = get_user_state()
    data = request.json
    target = (data.get("target") or "").strip().lstrip("@")
    if not target:
        return jsonify({"error": "Хэрэглэгчийн нэр оруулна үү!"}), 400
    if add_target(st, target):
        return jsonify({"ok": True})
    return jsonify({"error": f"@{target} нэмж чадсангүй!"}), 400


@app.route("/api/remove_target", methods=["POST"])
def api_remove_target():
    st = get_user_state()
    data = request.json
    target = (data.get("target") or "").strip().lstrip("@")
    remove_target(st, target)
    return jsonify({"ok": True})


@app.route("/api/logout", methods=["POST"])
def api_logout():
    st = get_user_state()
    st["logged_in"] = False
    st["sending"] = False
    st["username"] = ""
    st["targets"] = []
    st["logs"] = []
    st["cl"] = None
    add_log(st, "👋 Гарлаа!")
    return jsonify({"ok": True})


@app.route("/api/stop", methods=["POST"])
def api_stop():
    st = get_user_state()
    st["sending"] = False
    add_log(st, "🛑 Зогсоох хүсэлт илгээлээ...")
    return jsonify({"ok": True})


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(debug=False, host="0.0.0.0", port=port)
