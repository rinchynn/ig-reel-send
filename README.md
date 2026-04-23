# Instagram Reel Sender

Instagram reel/post хайж, сонгосон хэрэглэгч рүү DM-ээр илгээх Python tool. Энэ төсөл нь terminal болон web interface гэсэн 2 үндсэн хэлбэрээр ажиллана.

> `instagrapi`, `Flask`, `python-dotenv` ашигласан.

## Онцлогууд

- Hashtag-аар reel хайх
- Keyword-аар хайлт хийх
- Тодорхой username-ийн reel/post контентыг илгээх
- Web interface ашиглан browser-оос ажиллуулах
- Proxy болон challenge verification дэмжих

## Repository татах

```bash
git clone https://github.com/rinchynn/ig-reel-send.git
cd ig-reel-send
```

## Шаардлага

- Python 3.10+
- pip
- Instagram account

## Суулгах

```bash
python3 -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

## Тохиргоо

`.env.example` файлыг `.env` болгон хуулна:

```bash
cp .env.example .env
```

Дараа нь `.env` файлдаа дараах утгуудыг тохируулна:

```env
IG_USERNAME=your_instagram_username
IG_PASSWORD=your_instagram_password
TARGET_USERNAME=target_username
```

### Тайлбар

- `IG_USERNAME` — өөрийн Instagram username
- `IG_PASSWORD` — өөрийн Instagram password
- `TARGET_USERNAME` — reel/post илгээх хэрэглэгчийн username

> `main.py` болон `app.py` нь `.env` ашиглана.
>
> `blast.py` нь `.env` ашиглахгүй, terminal дээрээс мэдээлэл асууна.

## Ашиглах арга

### 1. Terminal tool (`main.py`)

```bash
python main.py
```

Нэвтэрсний дараа дараах 3 горимоос сонгоно:

1. **Hashtag mode** — hashtag оруулж reel хайна  
   Жишээ: `cute,love`
2. **Keyword mode** — хайх түлхүүр үгээр search хийнэ
3. **Username mode** — тодорхой хэрэглэгчийн контентоос илгээнэ

`Username mode` дотор:
- зөвхөн Reel илгээх
- зөвхөн Post илгээх
- бүгдийг илгээх

Илгээх хэрэглэгч нь `.env` доторх `TARGET_USERNAME` байна.

### 2. Web interface (`app.py`)

```bash
python app.py
```

Дараа нь browser дээрээ дараах хаягаар орно:

```text
http://localhost:5000
```

Web хувилбарын боломжууд:

- Instagram username/password оруулах
- Нэгээс олон хэрэглэгч нэмэх
- Hashtag-аар reel хайж илгээх
- Proxy ашиглах
- Challenge код оруулах

### 3. Blast script (`blast.py`)

```bash
python blast.py
```

Энэ script нь terminal дээрээс:

- Instagram username
- password
- target username

зэрэг мэдээллийг авч, preset hashtag-уудаар reel хайж илгээдэг.

## Файлын бүтэц

```text
ig-reel-send/
├── main.py
├── app.py
├── blast.py
├── templates/
│   └── index.html
├── .env.example
├── requirements.txt
└── .gitignore
```

## Ашиглагдсан технологи

- `instagrapi`
- `Flask`
- `python-dotenv`
- `gunicorn`
- `Pillow`

## Анхаарах зүйлс

- Хэт олон DM эсвэл reel илгээвэл Instagram талаас хязгаарлалт тавигдаж болзошгүй.
- `session*.json` зэрэг session файлуудыг GitHub руу push хийж болохгүй.
- `.env` файл дотор нууц мэдээлэл хадгалагдах тул git-д оруулахгүй байх хэрэгтэй.
- Энэ төсөл нь unofficial API ашиглаж байгаа тул account дээр эрсдэл үүсэх боломжтой.

## GitHub дээр push хийхээс өмнө шалгах зүйлс

- `.env` файл commit-д ороогүй эсэх
- `session*.json` файл push хийгдээгүй эсэх
- `__pycache__/` болон virtual environment (`venv/`) gitignore-д орсон эсэх

## License

Хэрэгцээндээ тааруулан license нэмнэ.
