"""Tool registry for the Telegram Super Bot — all 218 tools.

Single source of truth: id, category, key, trilingual names, input kind,
short prompt and what the tool needs. Handlers and keyboards read from here,
so adding/removing a tool means editing this file only.

kind values:
  file_image / file_video / file_audio / file_pdf / file_any — user sends a file
  text   — user sends text
  choice — user picks from inline buttons / sends a short value
  admin  — admin-panel action (ADMIN_ID only)
  group  — group-management action (needs a group context)
"""
from __future__ import annotations

# ---------------------------------------------------------------- categories
CATEGORIES = {
    "image": {"en": "🖼 Image Tools", "ps": "🖼 د انځور وسایل", "fa": "🖼 ابزارهای تصویر"},
    "video": {"en": "🎬 Video Tools", "ps": "🎬 د ویډیو وسایل", "fa": "🎬 ابزارهای ویدیو"},
    "audio": {"en": "🎵 Audio Tools", "ps": "🎵 د غږ وسایل", "fa": "🎵 ابزارهای صوتی"},
    "pdf": {"en": "📕 PDF Tools", "ps": "📕 د PDF وسایل", "fa": "📕 ابزارهای PDF"},
    "file": {"en": "📂 File Tools", "ps": "📂 د فایل وسایل", "fa": "📂 ابزارهای فایل"},
    "text": {"en": "📝 Text Tools", "ps": "📝 د متن وسایل", "fa": "📝 ابزارهای متن"},
    "internet": {"en": "🌐 Internet Tools", "ps": "🌐 د انټرنیټ وسایل", "fa": "🌐 ابزارهای اینترنت"},
    "calculator": {"en": "🔢 Calculator", "ps": "🔢 حساب کوونکی", "fa": "🔢 ماشین حساب"},
    "education": {"en": "📚 Education", "ps": "📚 زده کړه", "fa": "📚 آموزش"},
    "entertainment": {"en": "🎮 Entertainment", "ps": "🎮 ساتیري", "fa": "🎮 سرگرمی"},
    "groups": {"en": "👥 Group Management", "ps": "👥 د ګروپ مدیریت", "fa": "👥 مدیریت گروه"},
    "daily": {"en": "⏰ Daily Tools", "ps": "⏰ ورځني وسایل", "fa": "⏰ ابزارهای روزانه"},
    "security": {"en": "🔐 Security Tools", "ps": "🔐 امنیتي وسایل", "fa": "🔐 ابزارهای امنیتی"},
    "admin": {"en": "⚙️ Admin Panel", "ps": "⚙️ د مدیر پینل", "fa": "⚙️ پنل مدیریت"},
    "social": {"en": "📥 Social Media Download", "ps": "📥 د سوشل میډیا ډاونلوډ", "fa": "📥 دانلود شبکه‌های اجتماعی"},
}

# Prompt templates per kind: {kind: (en, ps, fa)}.
# {name} is replaced with the tool's English name.
_KIND_PROMPTS = {
    "file_image": (
        "Send an image to use with “{name}”.",
        "د “{name}” لپاره یو انځور واستوئ.",
        "برای «{name}» یک تصویر ارسال کنید.",
    ),
    "file_video": (
        "Send a video to use with “{name}”.",
        "د “{name}” لپاره یوه ویډیو واستوئ.",
        "برای «{name}» یک ویدیو ارسال کنید.",
    ),
    "file_audio": (
        "Send an audio file to use with “{name}”.",
        "د “{name}” لپاره یو غږیز فایل واستوئ.",
        "برای «{name}» یک فایل صوتی ارسال کنید.",
    ),
    "file_pdf": (
        "Send a PDF file to use with “{name}”.",
        "د “{name}” لپاره یو PDF فایل واستوئ.",
        "برای «{name}» یک فایل PDF ارسال کنید.",
    ),
    "file_any": (
        "Send a file to use with “{name}”.",
        "د “{name}” لپاره یو فایل واستوئ.",
        "برای «{name}» یک فایل ارسال کنید.",
    ),
    "text": (
        "Send the text for “{name}”.",
        "د “{name}” لپاره متن واستوئ.",
        "متن را برای «{name}» ارسال کنید.",
    ),
    "choice": (
        "Choose an option for “{name}”.",
        "د “{name}” لپاره یو انتخاب وکړئ.",
        "برای «{name}» یک گزینه انتخاب کنید.",
    ),
    "admin": (
        "Admin only. Choose an option for “{name}”.",
        "یوازې مدیر. د “{name}” لپاره یو انتخاب وکړئ.",
        "فقط مدیر. برای «{name}» یک گزینه انتخاب کنید.",
    ),
    "group": (
        "Use “{name}” inside a group where the bot is admin.",
        "“{name}” په هغه ګروپ کې وکاروئ چې بوټ پکې مدیر وي.",
        "«{name}» را در گروهی استفاده کنید که ربات در آن مدیر است.",
    ),
}

# Raw table: (key, name_en, name_ps, name_fa, kind, needs)
# Order is exactly the user's numbered list 1-210, plus 211-218
# (text-to-speech and social media download, added Dec 2026).
_RAW = [
    # ---- A. IMAGE TOOLS (1-22) ----
    ("compress_image", "Compress Image", "انځور کمپریس کړئ", "فشرده‌سازی تصویر", "file_image", "image file (JPG/PNG/WEBP, max 20 MB)"),
    ("resize_image", "Resize Image", "د انځور اندازه بدلول", "تغییر اندازه تصویر", "file_image", "image file + width x height, e.g. 800x600"),
    ("crop_image", "Crop Image", "انځور پرې کول", "برش تصویر", "file_image", "image file + crop box, e.g. 0,0,400,400"),
    ("rotate_image", "Rotate Image", "انځور ګرځول", "چرخاندن تصویر", "file_image", "image file + angle: 90, 180 or 270"),
    ("flip_image", "Flip Image", "انځور اړول", "برگرداندن تصویر", "file_image", "image file + horizontal or vertical"),
    ("black_white_image", "Convert to Black and White", "تور او سپین ته بدلول", "تبدیل به سیاه و سفید", "file_image", "image file"),
    ("blur_image", "Blur Image", "انځور تیاره کول", "تار کردن تصویر", "file_image", "image file + blur radius, e.g. 5"),
    ("sharpen_image", "Sharpen Image", "انځور روښانه کول", "واضح کردن تصویر", "file_image", "image file"),
    ("convert_to_jpg", "Convert to JPG", "JPG ته بدلول", "تبدیل به JPG", "file_image", "image file (PNG/WEBP/BMP)"),
    ("convert_to_png", "Convert to PNG", "PNG ته بدلول", "تبدیل به PNG", "file_image", "image file (JPG/WEBP/BMP)"),
    ("convert_to_webp", "Convert to WEBP", "WEBP ته بدلول", "تبدیل به WEBP", "file_image", "image file (JPG/PNG)"),
    ("convert_to_gif", "Convert to GIF", "GIF ته بدلول", "تبدیل به GIF", "file_image", "image file"),
    ("merge_images", "Merge Images", "انځورونه یوځای کول", "ترکیب تصاویر", "file_image", "2 or more image files"),
    ("split_images", "Split Images", "انځورونه جلا کول", "تقسیم تصاویر", "file_image", "image file + parts: horizontal or vertical, count"),
    ("image_to_pdf", "Convert Image to PDF", "انځور PDF ته بدلول", "تبدیل تصویر به PDF", "file_image", "1 or more image files"),
    ("image_collage", "Create Image Collage", "کولاژ جوړول", "ساخت کولاژ", "file_image", "2-4 image files"),
    ("adjust_colors", "Adjust Image Colors", "د انځور رنګونه تنظیمول", "تنظیم رنگ‌های تصویر", "file_image", "image file + brightness/contrast values"),
    ("add_text_image", "Add Text to Image", "انځور ته متن اضافه کول", "افزودن متن به تصویر", "file_image", "image file + text to add"),
    ("watermark_image", "Add Watermark", "واټر مارک اضافه کول", "افزودن واترمارک", "file_image", "image file + watermark text"),
    ("image_info", "Image Information", "د انځور معلومات", "اطلاعات تصویر", "file_image", "image file"),
    ("ocr_image", "Extract Text from Images (OCR)", "له انځوره متن استخراج (OCR)", "استخراج متن از تصویر (OCR)", "file_image", "image file with clear text; needs tesseract installed"),
    ("change_background", "Change Image Background to a Solid Color", "د انځور شالید بدلول", "تغییر پس‌زمینه تصویر", "file_image", "image file + color, e.g. white or #FF0000"),
    # ---- B. VIDEO TOOLS (23-39) ----
    ("compress_video", "Compress Video", "ویډیو کمپریس کړئ", "فشرده‌سازی ویدیو", "file_video", "video file (max 20 MB Telegram limit); needs FFmpeg"),
    ("cut_video", "Cut Video", "ویډیو پرې کول", "برش ویدیو", "file_video", "video file + start and end time, e.g. 00:00:05-00:00:15"),
    ("merge_videos", "Merge Videos", "ویډیوګانې یوځای کول", "ترکیب ویدیوها", "file_video", "2 or more video files, same codec"),
    ("convert_video_mp4", "Convert Video to MP4", "ویډیو MP4 ته بدلول", "تبدیل ویدیو به MP4", "file_video", "video file"),
    ("video_to_gif", "Convert Video to GIF", "ویډیو GIF ته بدلول", "تبدیل ویدیو به GIF", "file_video", "video file (short clip works best)"),
    ("extract_mp3", "Extract MP3 from Video", "له ویډیو څخه MP3 استخراج", "استخراج MP3 از ویدیو", "file_video", "video file with audio"),
    ("video_screenshots", "Extract Screenshots from Video", "له ویډیو څخه انځورونه اخیستل", "گرفتن تصویر از ویدیو", "file_video", "video file + time, e.g. 00:00:05"),
    ("rotate_video", "Rotate Video", "ویډیو ګرځول", "چرخاندن ویدیو", "file_video", "video file + 90, 180 or 270 degrees"),
    ("increase_video_volume", "Increase Video Volume", "د ویډیو غږ زیاتول", "افزایش صدای ویدیو", "file_video", "video file + volume %, e.g. 150"),
    ("decrease_video_volume", "Decrease Video Volume", "د ویډیو غږ کمول", "کاهش صدای ویدیو", "file_video", "video file + volume %, e.g. 50"),
    ("mute_video", "Mute Video", "ویډیو بې غږه کول", "بی‌صدا کردن ویدیو", "file_video", "video file"),
    ("change_video_resolution", "Change Video Resolution", "د ویډیو ریزولوشن بدلول", "تغییر کیفیت ویدیو", "file_video", "video file + resolution, e.g. 1280x720"),
    ("slow_motion", "Slow Motion", "ورو حرکت", "حرکت آهسته", "file_video", "video file + speed, e.g. 0.5"),
    ("fast_motion", "Fast Motion", "چټک حرکت", "حرکت سریع", "file_video", "video file + speed, e.g. 2.0"),
    ("watermark_video", "Add Video Watermark", "ویډیو ته واټر مارک اضافه کول", "افزودن واترمارک به ویدیو", "file_video", "video file + watermark text"),
    ("add_text_video", "Add Text to Video", "ویډیو ته متن اضافه کول", "افزودن متن به ویدیو", "file_video", "video file + text to add"),
    ("video_info", "Video Information", "د ویډیو معلومات", "اطلاعات ویدیو", "file_video", "video file"),
    # ---- C. AUDIO TOOLS (40-51) ----
    ("cut_mp3", "Cut MP3", "MP3 پرې کول", "برش MP3", "file_audio", "audio file + start and end time, e.g. 00:00:05-00:00:20"),
    ("merge_audio", "Merge Audio Files", "غږیز فایلونه یوځای کول", "ترکیب فایل‌های صوتی", "file_audio", "2 or more audio files"),
    ("mp3_to_wav", "Convert MP3 to WAV", "MP3 WAV ته بدلول", "تبدیل MP3 به WAV", "file_audio", "MP3 file"),
    ("wav_to_mp3", "Convert WAV to MP3", "WAV MP3 ته بدلول", "تبدیل WAV به MP3", "file_audio", "WAV file"),
    ("compress_audio", "Compress Audio", "غږ کمپریس کړئ", "فشرده‌سازی صدا", "file_audio", "audio file + bitrate, e.g. 128k"),
    ("increase_audio_volume", "Increase Audio Volume", "د غږ حجم زیاتول", "افزایش حجم صدا", "file_audio", "audio file + volume %, e.g. 150"),
    ("decrease_audio_volume", "Decrease Audio Volume", "د غږ حجم کمول", "کاهش حجم صدا", "file_audio", "audio file + volume %, e.g. 50"),
    ("normalize_audio", "Normalize Audio", "غږ نورمال کول", "نرمال‌سازی صدا", "file_audio", "audio file"),
    ("fade_audio", "Add Fade Effects", "فیډ اغېز اضافه کول", "افزودن افکت محو", "file_audio", "audio file + fade in/out seconds"),
    ("remove_silence", "Remove Silence", "چوپتیا لرې کول", "حذف سکوت", "file_audio", "audio file"),
    ("audio_info", "Audio Information", "د غږ معلومات", "اطلاعات صدا", "file_audio", "audio file"),
    ("split_audio", "Split Audio into Parts", "غږ په برخو وېشل", "تقسیم صدا به بخش‌ها", "file_audio", "audio file + part length in seconds, e.g. 30"),
    # ---- D. PDF TOOLS (52-66) ----
    ("images_to_pdf", "Convert Images to PDF", "انځورونه PDF ته بدلول", "تبدیل تصاویر به PDF", "file_image", "1 or more image files"),
    ("merge_pdf", "Merge PDF Files", "PDF فایلونه یوځای کول", "ترکیب فایل‌های PDF", "file_pdf", "2 or more PDF files"),
    ("split_pdf", "Split PDF Files", "PDF فایلونه جلا کول", "تقسیم فایل‌های PDF", "file_pdf", "PDF file + page range, e.g. 1-3"),
    ("compress_pdf", "Compress PDF", "PDF کمپریس کړئ", "فشرده‌سازی PDF", "file_pdf", "PDF file"),
    ("pdf_to_images", "Convert PDF to Images", "PDF انځورونو ته بدلول", "تبدیل PDF به تصویر", "file_pdf", "PDF file"),
    ("extract_text_pdf", "Extract Text from PDF", "له PDF څخه متن استخراج", "استخراج متن از PDF", "file_pdf", "PDF file with text layer"),
    ("rotate_pdf", "Rotate PDF Pages", "د PDF پاڼې ګرځول", "چرخاندن صفحات PDF", "file_pdf", "PDF file + angle: 90, 180 or 270"),
    ("delete_pdf_pages", "Delete PDF Pages", "د PDF پاڼې ړنګول", "حذف صفحات PDF", "file_pdf", "PDF file + page numbers, e.g. 2,5"),
    ("reorder_pdf", "Reorder PDF Pages", "د PDF پاڼو ترتیب بدلول", "تغییر ترتیب صفحات PDF", "file_pdf", "PDF file + new order, e.g. 3,1,2"),
    ("watermark_pdf", "Add Watermark to PDF", "PDF ته واټر مارک اضافه کول", "افزودن واترمارک به PDF", "file_pdf", "PDF file + watermark text"),
    ("page_numbers_pdf", "Add Page Numbers", "د پاڼو شمېرې اضافه کول", "افزودن شماره صفحه", "file_pdf", "PDF file"),
    ("pdf_info", "PDF Information", "د PDF معلومات", "اطلاعات PDF", "file_pdf", "PDF file"),
    ("txt_to_pdf", "Convert TXT to PDF", "TXT PDF ته بدلول", "تبدیل TXT به PDF", "file_any", "TXT file or plain text"),
    ("pdf_to_txt", "Convert PDF to TXT", "PDF TXT ته بدلول", "تبدیل PDF به TXT", "file_pdf", "PDF file with text layer"),
    ("extract_pdf_pages", "Extract Specific PDF Pages", "د PDF ځانګړې پاڼې استخراج", "استخراج صفحات خاص PDF", "file_pdf", "PDF file + page numbers, e.g. 1,3,5"),
]

_RAW += [
    # ---- E. FILE TOOLS (67-82) ----
    ("create_zip", "Create ZIP Files", "ZIP فایل جوړول", "ساخت فایل ZIP", "file_any", "1 or more files to zip"),
    ("extract_zip", "Extract ZIP Files", "ZIP فایل خلاصول", "باز کردن فایل ZIP", "file_any", "ZIP file (max 100 MB uncompressed)"),
    ("merge_files", "Merge Files", "فایلونه یوځای کول", "ترکیب فایل‌ها", "file_any", "2 or more files of the same type (TXT)"),
    ("split_file", "Split Files", "فایلونه جلا کول", "تقسیم فایل‌ها", "file_any", "file + part size in MB, e.g. 5"),
    ("rename_file", "Rename Files", "د فایل نوم بدلول", "تغییر نام فایل", "file_any", "file + new name"),
    ("copy_file", "Copy Files", "فایل کاپي کول", "کپی فایل", "file_any", "file (a copy is returned)"),
    ("file_size", "Check File Size", "د فایل اندازه کتل", "بررسی اندازه فایل", "file_any", "any file"),
    ("create_txt", "Create TXT Files", "TXT فایل جوړول", "ساخت فایل TXT", "text", "text content for the file"),
    ("create_csv", "Create CSV Files", "CSV فایل جوړول", "ساخت فایل CSV", "text", "rows, one per line, values separated by commas"),
    ("create_json", "Create JSON Files", "JSON فایل جوړول", "ساخت فایل JSON", "text", "text in key: value lines or valid JSON"),
    ("create_xml", "Create XML Files", "XML فایل جوړول", "ساخت فایل XML", "text", "text in key: value lines"),
    ("file_hash", "Calculate File Hash", "د فایل هش محاسبه کول", "محاسبه هش فایل", "file_any", "any file + algorithm: md5, sha1 or sha256"),
    ("md5_hash", "Generate MD5 Hash", "MD5 هش جوړول", "ساخت هش MD5", "text", "text, or send a file for its MD5"),
    ("sha256_hash", "Generate SHA256 Hash", "SHA256 هش جوړول", "ساخت هش SHA256", "text", "text, or send a file for its SHA256"),
    ("base64_encode", "Base64 Encode", "Base64 کوډ کول", "کدگذاری Base64", "text", "text to encode"),
    ("base64_decode", "Base64 Decode", "Base64 ډیکوډ کول", "کدگشایی Base64", "text", "Base64 text to decode"),
    # ---- F. TEXT TOOLS (83-101) ----
    ("word_counter", "Word Counter", "د کلمو شمېرل", "شمارش کلمات", "text", "text"),
    ("char_counter", "Character Counter", "د تورو شمېرل", "شمارش حروف", "text", "text"),
    ("reverse_text", "Reverse Text", "متن برعکس کول", "معکوس کردن متن", "text", "text"),
    ("uppercase", "Convert to Uppercase", "لویو تورو ته بدلول", "تبدیل به حروف بزرگ", "text", "text"),
    ("lowercase", "Convert to Lowercase", "وړو تورو ته بدلول", "تبدیل به حروف کوچک", "text", "text"),
    ("clean_text", "Clean Text", "متن پاکول", "پاک‌سازی متن", "text", "text with extra spaces or blank lines"),
    ("remove_duplicates", "Remove Duplicate Words", "تکراري کلمې لرې کول", "حذف کلمات تکراری", "text", "text"),
    ("sort_text", "Sort Text", "متن ترتیبول", "مرتب‌سازی متن", "text", "lines of text, one item per line"),
    ("split_lines", "Split Text into Lines", "متن په کرښو وېشل", "تقسیم متن به خطوط", "text", "text + words per line, e.g. 5"),
    ("join_lines", "Join Text Lines", "د متن کرښې یوځای کول", "اتصال خطوط متن", "text", "multiple lines of text"),
    ("unicode_converter", "Unicode Converter", "یونیکوډ بدلونکی", "تبدیل یونیکد", "text", "text to convert to unicode escapes"),
    ("url_encode", "URL Encode", "URL کوډ کول", "کدگذاری URL", "text", "URL or text to encode"),
    ("url_decode", "URL Decode", "URL ډیکوډ کول", "کدگشایی URL", "text", "encoded URL text"),
    ("html_encode", "HTML Encode", "HTML کوډ کول", "کدگذاری HTML", "text", "text with <, >, & characters"),
    ("html_decode", "HTML Decode", "HTML ډیکوډ کول", "کدگشایی HTML", "text", "HTML-encoded text"),
    ("stylish_fonts", "Stylish Font Generator", "ښکلي فونټونه", "فونت‌های شیک", "text", "text to restyle"),
    ("emoji_search", "Emoji Search", "ایموجي لټون", "جستجوی ایموجی", "text", "a word, e.g. happy, love, food"),
    ("password_generator", "Password Generator", "پاسورډ جوړونکی", "ساخت رمز عبور", "choice", "length 8-64, e.g. 16"),
    ("random_name", "Random Name Generator", "تصادفي نوم جوړونکی", "ساخت نام تصادفی", "choice", "optional: boy or girl"),
    # ---- G. INTERNET TOOLS (102-117) — all need internet ----
    ("ip_info", "IP Information", "د IP معلومات", "اطلاعات IP", "text", "IP address, e.g. 8.8.8.8 (internet required)"),
    ("public_ip", "Public IP Checker", "عامه IP کتل", "بررسی IP عمومی", "choice", "no input needed (internet required)"),
    ("dns_lookup", "DNS Lookup", "DNS لټون", "جستجوی DNS", "text", "domain, e.g. example.com (internet required)"),
    ("domain_info", "Domain Information", "د ډومین معلومات", "اطلاعات دامنه", "text", "domain, e.g. example.com (internet required)"),
    ("whois_lookup", "WHOIS Lookup", "WHOIS لټون", "جستجوی WHOIS", "text", "domain, e.g. example.com (internet required)"),
    ("ping_test", "Ping Test", "پینګ ازموینه", "تست پینگ", "text", "host, e.g. google.com (internet required)"),
    ("http_status", "Website HTTP Status Checker", "د ویب‌سایټ حالت کتل", "بررسی وضعیت HTTP وب‌سایت", "text", "URL, e.g. https://example.com (internet required)"),
    ("http_headers", "HTTP Headers Checker", "د HTTP سرلیکونو کتل", "بررسی هدرهای HTTP", "text", "URL, e.g. https://example.com (internet required)"),
    ("qr_generator", "QR Code Generator", "QR کوډ جوړونکی", "ساخت کد QR", "text", "text or URL to encode in the QR code"),
    ("qr_reader", "QR Code Reader", "QR کوډ لوستونکی", "خواندن کد QR", "file_image", "image containing a QR code"),
    ("barcode_generator", "Barcode Generator", "بارکوډ جوړونکی", "ساخت بارکد", "text", "numbers/text for the barcode, e.g. 123456789012"),
    ("url_shortener", "URL Shortener", "لنډ URL جوړونکی", "کوتاه‌کننده URL", "text", "long URL (internet required, free is.gd service)"),
    ("website_screenshot", "Website Screenshot", "د ویب‌سایټ سکرین شاټ", "اسکرین‌شات وب‌سایت", "text", "URL (internet required, free thum.io service)"),
    ("website_title", "Website Title Extractor", "د ویب‌سایټ سرلیک اخیستل", "استخراج عنوان وب‌سایت", "text", "URL (internet required)"),
    ("extract_links", "Extract Website Links", "د ویب‌سایټ لینکونه استخراج", "استخراج لینک‌های وب‌سایت", "text", "URL (internet required)"),
    ("speed_test", "Internet Speed Test", "د انټرنیټ سرعت ازموینه", "تست سرعت اینترنت", "choice", "no input needed (internet required; slow on phones)"),
    # ---- H. CALCULATOR TOOLS (118-132) ----
    ("calculator", "Standard Calculator", "ساده حساب کوونکی", "ماشین حساب ساده", "text", "expression, e.g. (12+8)*3/2"),
    ("percentage_calc", "Percentage Calculator", "فیصدي حساب کوونکی", "ماشین حساب درصد", "text", "e.g. 20% of 150  —  send: 20,150"),
    ("age_calc", "Age Calculator", "د عمر حساب کوونکی", "ماشین حساب سن", "text", "birth date YYYY-MM-DD, e.g. 2000-05-14"),
    ("bmi_calc", "BMI Calculator", "BMI حساب کوونکی", "ماشین حساب BMI", "text", "weight kg and height cm, e.g. 70,175"),
    ("date_diff", "Date Difference Calculator", "د نېټو توپیر حساب کوونکی", "محاسبه اختلاف تاریخ", "text", "two dates YYYY-MM-DD, e.g. 2025-01-01,2026-01-01"),
    ("time_calc", "Time Calculator", "د وخت حساب کوونکی", "ماشین حساب زمان", "text", "two times HH:MM, e.g. 08:30,17:45"),
    ("days_calc", "Days Calculator", "د ورځو حساب کوونکی", "ماشین حساب روزها", "text", "a date YYYY-MM-DD and days to add, e.g. 2026-01-01,30"),
    ("unit_converter", "Unit Converter", "د واحدونو بدلونکی", "تبدیل واحدها", "choice", "value + from/to units, e.g. 5 km to miles"),
    ("weight_converter", "Weight Converter", "د وزن بدلونکی", "تبدیل وزن", "text", "e.g. 5 kg to lb"),
    ("length_converter", "Length Converter", "د اوږدوالي بدلونکی", "تبدیل طول", "text", "e.g. 5 km to miles"),
    ("temp_converter", "Temperature Converter", "د تودوخې بدلونکی", "تبدیل دما", "text", "e.g. 100 C to F"),
    ("volume_converter", "Volume Converter", "د حجم بدلونکی", "تبدیل حجم", "text", "e.g. 2 liter to ml"),
    ("area_calc", "Area Calculator", "د مساحت حساب کوونکی", "ماشین حساب مساحت", "text", "shape and size, e.g. rectangle 5x3"),
    ("interest_calc", "Interest Calculator", "د سود حساب کوونکی", "ماشین حساب سود", "text", "principal, rate %, years — e.g. 1000,5,2"),
    ("equation_solver", "Mathematical Equation Solver", "د معادلې حل کوونکی", "حل‌کننده معادله", "text", "equation, e.g. 2x+6=0 or x^2-5x+6=0"),
]

_RAW += [
    # ---- I. EDUCATION TOOLS (133-144) ----
    ("vocabulary", "English Vocabulary", "انګلیسي لغتونه", "لغات انگلیسی", "choice", "optional: a topic word, or press for a random word"),
    ("dictionary", "Dictionary", "قاموس", "فرهنگ لغت", "text", "an English word (offline wordlist; internet lookup if available)"),
    ("pronunciation", "Word Pronunciation", "د کلمې تلفظ", "تلفظ کلمه", "text", "an English word — shows phonetic spelling (no audio)"),
    ("daily_vocab", "Daily Vocabulary", "ورځنی لغت", "لغت روزانه", "choice", "no input needed — word of the day"),
    ("math_formulas", "Mathematics Formulas", "د ریاضي فورمولونه", "فرمول‌های ریاضی", "choice", "choose a topic: algebra, geometry, trigonometry"),
    ("multiplication", "Multiplication Tables", "د ضرب جدولونه", "جدول ضرب", "text", "a number 1-20, e.g. 7"),
    ("quiz_system", "Quiz System", "کوئیز سیسټم", "سیستم آزمون", "choice", "answer the multiple-choice questions"),
    ("exam_questions", "Exam Questions", "د ازموینې پوښتنې", "سوالات امتحانی", "choice", "choose a subject and answer"),
    ("general_knowledge", "General Knowledge Questions", "عمومي معلومات", "سوالات معلومات عمومی", "choice", "answer the questions"),
    ("quran_surahs", "Quran Surahs", "د قرآن سورتونه", "سوره‌های قرآن", "text", "surah number 1-114 or name, e.g. 36"),
    ("hadith_collection", "Hadith Collection", "د حدیثو ټولګه", "مجموعه احادیث", "choice", "no input needed — random hadith with source"),
    ("study_notes", "Study Notes", "د زده کړې یادښتونه", "یادداشت‌های درسی", "choice", "choose a topic: math, science, english, islamic"),
    # ---- J. ENTERTAINMENT TOOLS (145-155) ----
    ("jokes", "Jokes", "ټوکې", "جوک‌ها", "choice", "no input needed — random joke"),
    ("riddles", "Riddles", "معماګانې", "معماها", "choice", "guess the answer, then reveal it"),
    ("coin_flip", "Coin Flip", "سکه غورځول", "پرتاب سکه", "choice", "no input needed"),
    ("dice_game", "Dice Game", "د زار لوبه", "بازی تاس", "choice", "no input needed — roll 1 or 2 dice"),
    ("random_number", "Random Number Generator", "تصادفي شمېر جوړونکی", "ساخت عدد تصادفی", "text", "range, e.g. 1-100"),
    ("random_name_picker", "Random Name Picker", "تصادفي نوم غوره کوونکی", "انتخاب تصادفی نام", "text", "names separated by commas"),
    ("name_competition", "Name Competition", "د نومونو سیالي", "مسابقه نام‌ها", "text", "two names separated by a comma"),
    ("quiz_games", "Quiz Games", "د کوئیز لوبې", "بازی‌های آزمون", "choice", "answer the fun quiz questions"),
    ("question_games", "Question Games", "د پوښتنو لوبې", "بازی‌های سوالی", "choice", "answer fun questions"),
    ("truth_or_dare", "Truth or Dare", "حقیقت یا جرئت", "حقیقت یا جرأت", "choice", "choose truth or dare"),
    ("random_emoji", "Random Emoji Generator", "تصادفي ایموجي", "ایموجی تصادفی", "choice", "no input needed"),
    # ---- K. TELEGRAM GROUP MANAGEMENT (156-171) ----
    ("welcome_messages", "Welcome Messages", "ښه راغلاست پیغامونه", "پیام‌های خوش‌آمد", "group", "group admin: set the welcome text"),
    ("goodbye_messages", "Goodbye Messages", "مخښې پیغامونه", "پیام‌های خداحافظی", "group", "group admin: set the goodbye text"),
    ("auto_replies", "Automatic Replies", "اتوماتیک ځوابونه", "پاسخ‌های خودکار", "group", "group admin: keyword + reply text"),
    ("anti_spam", "Anti-Spam System", "د سپیم ضد سیسټم", "سیستم ضد اسپم", "group", "group admin: enable/disable anti-spam"),
    ("block_links", "Block Links", "لینکونه بندول", "مسدود کردن لینک‌ها", "group", "group admin: enable/disable link blocking"),
    ("ban_members", "Ban Members", "غړي بندول", "مسدود کردن اعضا", "group", "reply to a member's message with /ban, or send user id"),
    ("unban_members", "Unban Members", "غړي خلاصول", "رفع مسدودیت اعضا", "group", "send the banned user's id"),
    ("delete_messages", "Delete Messages", "پیغامونه ړنګول", "حذف پیام‌ها", "group", "reply to a message with /del"),
    ("member_counter", "Member Counter", "د غړو شمېرل", "شمارش اعضا", "group", "no input needed — shows member count"),
    ("group_rules", "Group Rules", "د ګروپ قواعد", "قوانین گروه", "group", "group admin: set rules text; members send /rules"),
    ("pin_messages", "Pin Messages", "پیغامونه پین کول", "سنجاق کردن پیام‌ها", "group", "reply to a message with /pin"),
    ("word_filter", "Word Filter", "د کلمو فلټر", "فیلتر کلمات", "group", "group admin: add a banned word"),
    ("restrict_new_members", "Restrict New Members", "نوي غړي محدودول", "محدود کردن اعضای جدید", "group", "group admin: enable/disable restriction"),
    ("admin_management", "Admin Management", "د مدیرانو مدیریت", "مدیریت مدیران", "group", "group admin: list group admins"),
    ("complaint_system", "Complaint System", "د شکایت سیسټم", "سیستم شکایت", "group", "send /report replying to an offending message"),
    ("notification_system", "Notification System", "د خبرتیا سیسټم", "سیستم اطلاع‌رسانی", "group", "group admin: set announcement text"),
    # ---- L. DAILY UTILITY TOOLS (172-182) ----
    ("timer", "Timer", "ټایمر", "تایمر", "text", "seconds or minutes, e.g. 90 or 5m"),
    ("stopwatch", "Stopwatch", "سټاپ واچ", "کرونومتر", "choice", "start, then stop — elapsed time is shown"),
    ("reminder", "Reminder", "یادونه", "یادآوری", "text", "time and text, e.g. 10m call mother"),
    ("alarm", "Alarm", "الارم", "زنگ هشدار", "text", "time HH:MM and message, e.g. 07:00 wake up"),
    ("world_clock", "World Clock", "د نړۍ ساعت", "ساعت جهانی", "choice", "choose a city/timezone"),
    ("date_checker", "Date Checker", "د نېټې کتل", "بررسی تاریخ", "text", "a date YYYY-MM-DD — shows weekday"),
    ("hijri_date", "Hijri Date Converter", "هجري نېټه بدلول", "تبدیل تاریخ هجری", "text", "a Gregorian date YYYY-MM-DD"),
    ("solar_date", "Solar Date Converter", "لمریز نېټه بدلول", "تبدیل تاریخ خورشیدی", "text", "a Gregorian date YYYY-MM-DD"),
    ("todo_list", "To-Do List", "د کارونو لېست", "لیست کارها", "text", "add a task, or send /todo to list, /done <n> to finish"),
    ("daily_notes", "Daily Notes", "ورځني یادښتونه", "یادداشت‌های روزانه", "text", "write a note, or send /notes to list"),
    ("random_password_daily", "Random Password Generator", "تصادفي پاسورډ جوړونکی", "ساخت رمز عبور تصادفی", "choice", "length 8-64, e.g. 16"),
    # ---- M. SECURITY TOOLS (183-192) ----
    ("strong_password", "Strong Password Generator", "پیاوړی پاسورډ جوړونکی", "ساخت رمز عبور قوی", "choice", "length 12-64, e.g. 20"),
    ("password_strength", "Password Strength Checker", "د پاسورډ پیاوړتیا کتل", "بررسی قدرت رمز عبور", "text", "a password (never stored or logged)"),
    ("qr_security", "QR Security Utility", "د QR امنیت", "ابزار امنیتی QR", "file_image", "image with a QR code — shows the decoded URL/text safely"),
    ("file_hash_checker", "File Hash Checker", "د فایل هش کتل", "بررسی هش فایل", "file_any", "file + expected hash to compare"),
    ("url_safety", "URL Safety Checker", "د URL خوندیتوب کتل", "بررسی امنیت URL", "text", "URL — checks format, scheme and known patterns (not a full antivirus)"),
    ("virus_scan", "Virus Scanning Using Genuinely Free Sources", "ویروس سکین (وړیا سرچینې)", "اسکن ویروس (منابع رایگان)", "file_any", "file hash is checked against free public sources; NOT a full antivirus"),
    ("random_token", "Random Token Generator", "تصادفي ټوکن جوړونکی", "ساخت توکن تصادفی", "choice", "length in bytes, e.g. 16"),
    ("uuid_generator", "UUID Generator", "UUID جوړونکی", "ساخت UUID", "choice", "no input needed"),
    ("file_extension_checker", "File Extension Checker", "د فایل پسوند کتل", "بررسی پسوند فایل", "file_any", "any file — extension and safety notes"),
    ("mime_checker", "MIME Type Checker", "MIME ډول کتل", "بررسی نوع MIME", "file_any", "any file — detected MIME type"),
    # ---- N. ADMIN AND BOT MANAGEMENT (193-210) ----
    ("admin_panel", "Admin Panel", "د مدیر پینل", "پنل مدیریت", "admin", "admin only — main admin menu"),
    ("user_registration", "User Registration", "د کاروونکو ثبت", "ثبت کاربران", "admin", "admin only — users register automatically on /start"),
    ("user_counter", "User Counter", "د کاروونکو شمېرل", "شمارش کاربران", "admin", "admin only — total/active/blocked users"),
    ("ban_users", "Ban Users", "کاروونکي بندول", "مسدود کردن کاربران", "admin", "admin only — user id to ban"),
    ("unban_users", "Unban Users", "کاروونکي خلاصول", "رفع مسدودیت کاربران", "admin", "admin only — user id to unban"),
    ("broadcast", "Broadcast Messages", "پیغامونه خپرول", "ارسال پیام همگانی", "admin", "admin only — message sent to all users"),
    ("bot_statistics", "Bot Statistics", "د بوټ احصایې", "آمار ربات", "admin", "admin only — usage overview"),
    ("daily_usage", "Daily Usage Statistics", "ورځنۍ کارونه", "آمار استفاده روزانه", "admin", "admin only — today's usage"),
    ("service_usage", "Service Usage Counter", "د خدمتونو کارولو شمېر", "شمارنده استفاده از خدمات", "admin", "admin only — most used tools"),
    ("activity_reports", "Bot Activity Reports", "د بوټ فعالیت راپورونه", "گزارش‌های فعالیت ربات", "admin", "admin only — recent activity"),
    ("message_logs", "User Message Logs", "د کاروونکو پیغامونو لاګ", "لاگ پیام‌های کاربران", "admin", "admin only — recent message log"),
    ("toggle_services", "Enable/Disable Services", "خدمتونه فعال/غیرفعال کول", "فعال/غیرفعال کردن خدمات", "admin", "admin only — pick a category to toggle"),
    ("language_settings", "Language Settings", "د ژبې تنظیمات", "تنظیمات زبان", "admin", "admin only — bot default language"),
    ("multilang_menus", "Pashto, Dari and English Menus", "پښتو، دري او انګلیسي مینوګانې", "منوهای پشتو، دری و انگلیسی", "admin", "admin only — check all 3 languages are available"),
    ("error_logging", "Error Logging", "د تېروتنو لاګ", "لاگ خطاها", "admin", "admin only — recent errors"),
    ("db_backup", "Database Backup", "د ډیټابېس بیک اپ", "پشتیبان‌گیری پایگاه داده", "admin", "admin only — creates a backup file"),
    ("user_search", "User Search", "د کاروونکو لټون", "جستجوی کاربر", "admin", "admin only — name, username or id"),
    ("bot_settings", "Bot Settings", "د بوټ تنظیمات", "تنظیمات ربات", "admin", "admin only — limits, maintenance mode"),
    # ---- O. TEXT-TO-SPEECH (211-213) ----
    ("text_to_speech_ps", "Text to Speech (Pashto)", "متن غږ ته بدلول (پښتو)", "تبدیل متن به گفتار (پشتو)", "text", "text in Pashto to read aloud (needs internet; gTTS)"),
    ("text_to_speech_fa", "Text to Speech (Dari)", "متن غږ ته بدلول (دري)", "تبدیل متن به گفتار (دری)", "text", "text in Dari to read aloud (needs internet; gTTS)"),
    ("text_to_speech_en", "Text to Speech (English)", "متن غږ ته بدلول (انګلیسي)", "تبدیل متن به گفتار (انگلیسی)", "text", "text in English to read aloud (needs internet; gTTS)"),
    # ---- P. SOCIAL MEDIA DOWNLOAD (214-218) ----
    ("download_youtube", "Download YouTube Video", "یوټیوب ویډیو ډاونلوډ", "دانلود ویدیوی یوتیوب", "text", "YouTube URL (needs internet; yt-dlp; max 19 MB)"),
    ("download_tiktok", "Download TikTok Video", "ټیک ټاک ویډیو ډاونلوډ", "دانلود ویدیوی تیک‌تاک", "text", "TikTok URL (needs internet; yt-dlp; max 19 MB)"),
    ("download_instagram", "Download Instagram Video", "انسټاګرام ویډیو ډاونلوډ", "دانلود ویدیوی اینستاگرام", "text", "Instagram URL (needs internet; yt-dlp; max 19 MB)"),
    ("download_facebook", "Download Facebook Video", "فیسبوک ویډیو ډاونلوډ", "دانلود ویدیوی فیسبوک", "text", "Facebook URL (needs internet; yt-dlp; max 19 MB)"),
    ("social_video_info", "Social Video Info", "د سوشل ویډیو معلومات", "اطلاعات ویدیوی شبکه اجتماعی", "text", "YouTube / TikTok / Instagram / Facebook URL (needs internet; yt-dlp)"),
]

# ------------------------------------------------------------------ building
_CATEGORY_OF_ID = {}
for _i, _row in enumerate(_RAW, start=1):
    # Category is derived from the id ranges in the user's numbered list.
    if _i <= 22:
        _c = "image"
    elif _i <= 39:
        _c = "video"
    elif _i <= 51:
        _c = "audio"
    elif _i <= 66:
        _c = "pdf"
    elif _i <= 82:
        _c = "file"
    elif _i <= 101:
        _c = "text"
    elif _i <= 117:
        _c = "internet"
    elif _i <= 132:
        _c = "calculator"
    elif _i <= 144:
        _c = "education"
    elif _i <= 155:
        _c = "entertainment"
    elif _i <= 171:
        _c = "groups"
    elif _i <= 182:
        _c = "daily"
    elif _i <= 192:
        _c = "security"
    elif _i <= 210:
        _c = "admin"
    elif _i <= 213:
        _c = "audio"  # text-to-speech tools live in the Audio menu
    else:
        _c = "social"
    _CATEGORY_OF_ID[_i] = _c

TOOLS: dict[int, dict] = {}
for _i, (_key, _en, _ps, _fa, _kind, _needs) in enumerate(_RAW, start=1):
    _pe, _pp, _pf = _KIND_PROMPTS[_kind]
    TOOLS[_i] = {
        "id": _i,
        "cat": _CATEGORY_OF_ID[_i],
        "key": _key,
        "name_en": _en,
        "name_ps": _ps,
        "name_fa": _fa,
        "kind": _kind,
        "prompt_en": _pe.format(name=_en),
        "prompt_ps": _pp.format(name=_ps),
        "prompt_fa": _pf.format(name=_fa),
        "needs": _needs,
    }

assert len(TOOLS) == 218, f"expected 218 tools, got {len(TOOLS)}"
assert len({t["key"] for t in TOOLS.values()}) == 218, "duplicate tool keys"


def get_tool(tool_id: int) -> dict | None:
    """Return the tool dict for id 1-218, or None."""
    return TOOLS.get(int(tool_id)) if isinstance(tool_id, (int, str)) and str(tool_id).isdigit() else None


def tools_by_cat(cat: str) -> list[dict]:
    """All tools of one category, in id order."""
    return [t for t in TOOLS.values() if t["cat"] == cat]


def get_tool_by_key(key: str) -> dict | None:
    """Return the tool dict for a key like 'compress_image', or None."""
    for t in TOOLS.values():
        if t["key"] == key:
            return t
    return None


def tool_name(tool: dict, lang: str = "en") -> str:
    """Tool name in the user's language ('en' | 'ps' | 'fa')."""
    return tool.get(f"name_{lang}", tool["name_en"])


def tool_prompt(tool: dict, lang: str = "en") -> str:
    """Short instruction for the tool in the user's language."""
    return tool.get(f"prompt_{lang}", tool["prompt_en"])
