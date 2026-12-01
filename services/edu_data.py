"""Education data — 100% local, offline data. No AI, no API calls.

VOCAB: 30 English words with meanings.
FORMULAS: maths formulas by topic.
QUIZ / GK: multiple-choice questions as (question, [options], correct_index).
QURAN_SURAHS: all 114 surahs (number, Arabic name, English name, verses).
HADITH: 15 short hadiths with source (Sahih al-Bukhari / Sahih Muslim etc.).
STUDY_NOTES: short revision notes by topic.
"""
from __future__ import annotations

import random

# ------------------------------------------------------------------ vocabulary
# (word, part of speech, meaning, example sentence)
VOCAB: list[tuple[str, str, str, str]] = [
    ("abundant", "adjective", "existing in large amounts; plentiful", "The region has abundant water."),
    ("brave", "adjective", "not afraid; courageous", "The brave soldier saved his friend."),
    ("curious", "adjective", "eager to learn or know something", "Curious children ask many questions."),
    ("diligent", "adjective", "working hard and carefully", "A diligent student studies every day."),
    ("eager", "adjective", "very keen to do something", "She was eager to start school."),
    ("faithful", "adjective", "loyal and trustworthy", "A faithful friend never leaves you."),
    ("generous", "adjective", "willing to give more than expected", "He is generous with his money."),
    ("honest", "adjective", "truthful and sincere", "An honest man never lies."),
    ("humble", "adjective", "not proud; modest", "She is humble despite her success."),
    ("intelligent", "adjective", "clever; able to learn quickly", "An intelligent student solves problems fast."),
    ("joyful", "adjective", "full of joy; very happy", "The joyful children played all day."),
    ("kind", "adjective", "gentle and caring towards others", "Be kind to your neighbours."),
    ("loyal", "adjective", "faithful to a person or cause", "A loyal dog follows its owner."),
    ("modest", "adjective", "not showing off; humble", "He gave a modest answer."),
    ("noble", "adjective", "having high moral qualities", "It was a noble act to help them."),
    ("patient", "adjective", "able to wait calmly", "A patient teacher explains again."),
    ("peaceful", "adjective", "calm and free from trouble", "We enjoyed a peaceful evening."),
    ("proud", "adjective", "pleased about something you did", "Parents are proud of good children."),
    ("quiet", "adjective", "making little noise; silent", "The library is a quiet place."),
    ("reliable", "adjective", "able to be trusted", "He is a reliable worker."),
    ("sincere", "adjective", "honest and genuine", "She gave a sincere apology."),
    ("talented", "adjective", "having natural skill", "A talented singer won the prize."),
    ("unique", "adjective", "one of a kind; special", "Every person is unique."),
    ("valuable", "adjective", "worth a lot; very useful", "Time is valuable, do not waste it."),
    ("wise", "adjective", "having good judgement from experience", "A wise man thinks before he speaks."),
    ("ancient", "adjective", "very old; from long ago", "They found an ancient city."),
    ("brilliant", "adjective", "very bright or very clever", "She had a brilliant idea."),
    ("courage", "noun", "the ability to face fear bravely", "It takes courage to tell the truth."),
    ("discover", "verb", "to find something new", "Scientists discover new stars."),
    ("effort", "noun", "hard work; trying hard", "Success needs effort and patience."),
]

# ------------------------------------------------------------------ formulas
FORMULAS: dict[str, list[tuple[str, str]]] = {
    "algebra": [
        ("(a + b)²", "a² + 2ab + b²"),
        ("(a − b)²", "a² − 2ab + b²"),
        ("a² − b²", "(a + b)(a − b)"),
        ("(a + b)³", "a³ + 3a²b + 3ab² + b³"),
        ("Quadratic formula", "x = (−b ± √(b² − 4ac)) / 2a"),
        ("Arithmetic sequence", "aₙ = a₁ + (n−1)d"),
        ("Geometric sequence", "aₙ = a₁ × rⁿ⁻¹"),
        ("Simple interest", "I = P × r × t"),
    ],
    "geometry": [
        ("Area of rectangle", "length × width"),
        ("Area of triangle", "½ × base × height"),
        ("Area of circle", "π × r²"),
        ("Circumference of circle", "2 × π × r"),
        ("Area of square", "side²"),
        ("Volume of cube", "side³"),
        ("Volume of sphere", "⁴⁄₃ × π × r³"),
        ("Pythagoras theorem", "a² + b² = c²"),
        ("Surface area of sphere", "4 × π × r²"),
    ],
    "trigonometry": [
        ("sin²θ + cos²θ", "1"),
        ("tan θ", "sin θ / cos θ"),
        ("sin 2θ", "2 sin θ cos θ"),
        ("cos 2θ", "cos²θ − sin²θ"),
        ("Law of sines", "a/sin A = b/sin B = c/sin C"),
        ("Law of cosines", "c² = a² + b² − 2ab cos C"),
    ],
    "physics": [
        ("Speed", "distance / time"),
        ("Force", "mass × acceleration (F = ma)"),
        ("Work", "force × distance"),
        ("Kinetic energy", "½ × m × v²"),
        ("Potential energy", "m × g × h"),
        ("Power", "work / time"),
        ("Density", "mass / volume"),
        ("Pressure", "force / area"),
        ("Ohm's law", "V = I × R"),
    ],
}

# ------------------------------------------------------- multiplication tables
def multiplication_table(n: int, up_to: int = 10) -> list[str]:
    """Table for n, e.g. n=7 -> ['7 × 1 = 7', ..., '7 × 10 = 70']."""
    if not 1 <= n <= 20:
        raise ValueError("Number must be 1-20.")
    if not 1 <= up_to <= 20:
        raise ValueError("Up to must be 1-20.")
    return [f"{n} × {i} = {n * i}" for i in range(1, up_to + 1)]


# ---------------------------------------------------------------------- quiz
# (question, [4 options], index of correct option 0-3)
QUIZ: list[tuple[str, list[str], int]] = [
    ("What is the capital of Afghanistan?", ["Kabul", "Herat", "Kandahar", "Mazar"], 0),
    ("What is 12 × 8?", ["96", "84", "108", "88"], 0),
    ("Which planet is known as the Red Planet?", ["Mars", "Venus", "Jupiter", "Saturn"], 0),
    ("What is the largest ocean on Earth?", ["Pacific", "Atlantic", "Indian", "Arctic"], 0),
    ("How many days are in a leap year?", ["366", "365", "364", "367"], 0),
    ("What is the chemical symbol for water?", ["H2O", "CO2", "O2", "NaCl"], 0),
    ("Who wrote the play Romeo and Juliet?", ["Shakespeare", "Dickens", "Austen", "Tolstoy"], 0),
    ("What is 100 − 37?", ["63", "73", "67", "57"], 0),
    ("Which gas do plants absorb from the air?", ["Carbon dioxide", "Oxygen", "Nitrogen", "Hydrogen"], 0),
    ("What is the square root of 144?", ["12", "14", "16", "11"], 0),
    ("Which language is spoken in Brazil?", ["Portuguese", "Spanish", "French", "Italian"], 0),
    ("How many continents are there on Earth?", ["7", "5", "6", "8"], 0),
    ("What is the boiling point of water at sea level?", ["100°C", "90°C", "80°C", "120°C"], 0),
    ("Which animal is the largest land mammal?", ["Elephant", "Giraffe", "Hippo", "Rhino"], 0),
    ("What is 15 + 27?", ["42", "41", "43", "52"], 0),
    ("Which metal is liquid at room temperature?", ["Mercury", "Iron", "Copper", "Lead"], 0),
    ("How many sides does a hexagon have?", ["6", "5", "7", "8"], 0),
    ("What is the main language of Afghanistan?", ["Pashto and Dari", "Urdu", "Arabic", "Turkish"], 0),
    ("Which organ pumps blood through the body?", ["Heart", "Liver", "Lung", "Kidney"], 0),
    ("What is 9 × 9?", ["81", "72", "99", "90"], 0),
]

GK: list[tuple[str, list[str], int]] = [
    ("Which is the longest river in the world?", ["Nile", "Amazon", "Yangtze", "Mississippi"], 0),
    ("Which country is home to the kangaroo?", ["Australia", "India", "Kenya", "Brazil"], 0),
    ("How many minutes are in 3 hours?", ["180", "120", "150", "240"], 0),
    ("What colour do you get by mixing blue and yellow?", ["Green", "Purple", "Orange", "Brown"], 0),
    ("Which is the smallest planet in our solar system?", ["Mercury", "Mars", "Venus", "Pluto"], 0),
    ("What is the capital of Japan?", ["Tokyo", "Seoul", "Beijing", "Bangkok"], 0),
    ("How many legs does a spider have?", ["8", "6", "10", "4"], 0),
    ("Which season comes after winter?", ["Spring", "Summer", "Autumn", "Monsoon"], 0),
    ("What is the largest desert in the world?", ["Sahara", "Gobi", "Kalahari", "Arabian"], 0),
    ("Which fruit keeps the doctor away, as the saying goes?", ["Apple", "Banana", "Orange", "Grape"], 0),
    ("How many hours are in one week?", ["168", "144", "120", "192"], 0),
    ("Which instrument has 88 keys?", ["Piano", "Guitar", "Violin", "Flute"], 0),
    ("What is the capital of France?", ["Paris", "London", "Rome", "Madrid"], 0),
    ("Which bird cannot fly but swims?", ["Penguin", "Owl", "Eagle", "Crow"], 0),
    ("What is 50% of 200?", ["100", "50", "150", "200"], 0),
    ("Which month has 28 days in a common year?", ["February", "January", "April", "June"], 0),
    ("What do bees produce?", ["Honey", "Milk", "Silk", "Wax only"], 0),
    ("Which is the tallest mountain on Earth?", ["Everest", "K2", "Kilimanjaro", "Mont Blanc"], 0),
    ("How many colours are in a rainbow?", ["7", "5", "6", "8"], 0),
    ("What is the opposite of 'hot'?", ["Cold", "Warm", "Dry", "Wet"], 0),
]

# ---------------------------------------------------------------- Quran surahs
# (number, Arabic name, English name, verses)
QURAN_SURAHS: list[tuple[int, str, str, int]] = [
    (1, "الفاتحة", "Al-Fatiha (The Opening)", 7),
    (2, "البقرة", "Al-Baqarah (The Cow)", 286),
    (3, "آل عمران", "Aal-e-Imran (Family of Imran)", 200),
    (4, "النساء", "An-Nisa (The Women)", 176),
    (5, "المائدة", "Al-Ma'idah (The Table)", 120),
    (6, "الأنعام", "Al-An'am (The Cattle)", 165),
    (7, "الأعراف", "Al-A'raf (The Heights)", 206),
    (8, "الأنفال", "Al-Anfal (The Spoils of War)", 75),
    (9, "التوبة", "At-Tawbah (The Repentance)", 129),
    (10, "يونس", "Yunus (Jonah)", 109),
    (11, "هود", "Hud (Hud)", 123),
    (12, "يوسف", "Yusuf (Joseph)", 111),
    (13, "الرعد", "Ar-Ra'd (The Thunder)", 43),
    (14, "إبراهيم", "Ibrahim (Abraham)", 52),
    (15, "الحجر", "Al-Hijr (The Rocky Tract)", 99),
    (16, "النحل", "An-Nahl (The Bee)", 128),
    (17, "الإسراء", "Al-Isra (The Night Journey)", 111),
    (18, "الكهف", "Al-Kahf (The Cave)", 110),
    (19, "مريم", "Maryam (Mary)", 98),
    (20, "طه", "Ta-Ha (Ta-Ha)", 135),
    (21, "الأنبياء", "Al-Anbiya (The Prophets)", 112),
    (22, "الحج", "Al-Hajj (The Pilgrimage)", 78),
    (23, "المؤمنون", "Al-Mu'minun (The Believers)", 118),
    (24, "النور", "An-Nur (The Light)", 64),
    (25, "الفرقان", "Al-Furqan (The Criterion)", 77),
    (26, "الشعراء", "Ash-Shu'ara (The Poets)", 227),
    (27, "النمل", "An-Naml (The Ant)", 93),
    (28, "القصص", "Al-Qasas (The Stories)", 88),
    (29, "العنكبوت", "Al-Ankabut (The Spider)", 69),
    (30, "الروم", "Ar-Rum (The Romans)", 60),
    (31, "لقمان", "Luqman (Luqman)", 34),
    (32, "السجدة", "As-Sajdah (The Prostration)", 30),
    (33, "الأحزاب", "Al-Ahzab (The Confederates)", 73),
    (34, "سبأ", "Saba (Sheba)", 54),
    (35, "فاطر", "Fatir (The Originator)", 45),
    (36, "يس", "Ya-Sin (Ya-Sin)", 83),
    (37, "الصافات", "As-Saffat (Those in Rows)", 182),
    (38, "ص", "Sad (Sad)", 88),
    (39, "الزمر", "Az-Zumar (The Groups)", 75),
    (40, "غافر", "Ghafir (The Forgiver)", 85),
    (41, "فصلت", "Fussilat (Explained in Detail)", 54),
    (42, "الشورى", "Ash-Shura (The Consultation)", 53),
    (43, "الزخرف", "Az-Zukhruf (The Gold Adornments)", 89),
    (44, "الدخان", "Ad-Dukhan (The Smoke)", 59),
    (45, "الجاثية", "Al-Jathiyah (The Kneeling)", 37),
    (46, "الأحقاف", "Al-Ahqaf (The Wind-Curved Sandhills)", 35),
    (47, "محمد", "Muhammad (Muhammad)", 38),
    (48, "الفتح", "Al-Fath (The Victory)", 29),
    (49, "الحجرات", "Al-Hujurat (The Rooms)", 18),
    (50, "ق", "Qaf (Qaf)", 45),
    (51, "الذاريات", "Adh-Dhariyat (The Winnowing Winds)", 60),
    (52, "الطور", "At-Tur (The Mount)", 49),
    (53, "النجم", "An-Najm (The Star)", 62),
    (54, "القمر", "Al-Qamar (The Moon)", 55),
    (55, "الرحمن", "Ar-Rahman (The Most Merciful)", 78),
    (56, "الواقعة", "Al-Waqi'ah (The Event)", 96),
    (57, "الحديد", "Al-Hadid (The Iron)", 29),
    (58, "المجادلة", "Al-Mujadila (The Pleading Woman)", 22),
    (59, "الحشر", "Al-Hashr (The Exile)", 24),
    (60, "الممتحنة", "Al-Mumtahanah (The Woman to be Examined)", 13),
    (61, "الصف", "As-Saff (The Ranks)", 14),
    (62, "الجمعة", "Al-Jumu'ah (Friday)", 11),
    (63, "المنافقون", "Al-Munafiqun (The Hypocrites)", 11),
    (64, "التغابن", "At-Taghabun (Mutual Disillusion)", 18),
    (65, "الطلاق", "At-Talaq (The Divorce)", 12),
    (66, "التحريم", "At-Tahrim (The Prohibition)", 12),
    (67, "الملك", "Al-Mulk (The Sovereignty)", 30),
    (68, "القلم", "Al-Qalam (The Pen)", 52),
    (69, "الحاقة", "Al-Haqqah (The Reality)", 52),
    (70, "المعارج", "Al-Ma'arij (The Ascending Stairways)", 44),
    (71, "نوح", "Nuh (Noah)", 28),
    (72, "الجن", "Al-Jinn (The Jinn)", 28),
    (73, "المزمل", "Al-Muzzammil (The Enshrouded One)", 20),
    (74, "المدثر", "Al-Muddaththir (The Cloaked One)", 56),
    (75, "القيامة", "Al-Qiyamah (The Resurrection)", 40),
    (76, "الإنسان", "Al-Insan (Man)", 31),
    (77, "المرسلات", "Al-Mursalat (The Emissaries)", 50),
    (78, "النبأ", "An-Naba (The Tidings)", 40),
    (79, "النازعات", "An-Nazi'at (Those Who Drag Forth)", 46),
    (80, "عبس", "Abasa (He Frowned)", 42),
    (81, "التكوير", "At-Takwir (The Overthrowing)", 29),
    (82, "الانفطار", "Al-Infitar (The Cleaving)", 19),
    (83, "المطففين", "Al-Mutaffifin (Defrauding)", 36),
    (84, "الانشقاق", "Al-Inshiqaq (The Splitting Open)", 25),
    (85, "البروج", "Al-Buruj (The Mansions of the Stars)", 22),
    (86, "الطارق", "At-Tariq (The Morning Star)", 17),
    (87, "الأعلى", "Al-A'la (The Most High)", 19),
    (88, "الغاشية", "Al-Ghashiyah (The Overwhelming)", 26),
    (89, "الفجر", "Al-Fajr (The Dawn)", 30),
    (90, "البلد", "Al-Balad (The City)", 20),
    (91, "الشمس", "Ash-Shams (The Sun)", 15),
    (92, "الليل", "Al-Layl (The Night)", 21),
    (93, "الضحى", "Ad-Duhaa (The Morning Hours)", 11),
    (94, "الشرح", "Ash-Sharh (The Relief)", 8),
    (95, "التين", "At-Tin (The Fig)", 8),
    (96, "العلق", "Al-Alaq (The Clot)", 19),
    (97, "القدر", "Al-Qadr (The Power)", 5),
    (98, "البينة", "Al-Bayyinah (The Clear Proof)", 8),
    (99, "الزلزلة", "Az-Zalzalah (The Earthquake)", 8),
    (100, "العاديات", "Al-Adiyat (The Courser)", 11),
    (101, "القارعة", "Al-Qari'ah (The Calamity)", 11),
    (102, "التكاثر", "At-Takathur (The Rivalry)", 8),
    (103, "العصر", "Al-Asr (The Declining Day)", 3),
    (104, "الهمزة", "Al-Humazah (The Traducer)", 9),
    (105, "الفيل", "Al-Fil (The Elephant)", 5),
    (106, "قريش", "Quraysh (Quraysh)", 4),
    (107, "الماعون", "Al-Ma'un (Small Kindnesses)", 7),
    (108, "الكوثر", "Al-Kawthar (Abundance)", 3),
    (109, "الكافرون", "Al-Kafirun (The Disbelievers)", 6),
    (110, "النصر", "An-Nasr (The Help)", 3),
    (111, "المسد", "Al-Masad (The Palm Fibre)", 5),
    (112, "الإخلاص", "Al-Ikhlas (The Sincerity)", 4),
    (113, "الفلق", "Al-Falaq (The Daybreak)", 5),
    (114, "الناس", "An-Nas (Mankind)", 6),
]

# --------------------------------------------------------------------- hadith
# (text, source)
HADITH: list[tuple[str, str]] = [
    ("Actions are but by intentions, and every man shall have only that which he intended.",
     "Sahih al-Bukhari 1"),
    ("None of you truly believes until he loves for his brother what he loves for himself.",
     "Sahih al-Bukhari 13; Sahih Muslim 45"),
    ("Purity is half of faith, and 'Alhamdulillah' fills the scale.",
     "Sahih Muslim 223"),
    ("The best among you are those who learn the Quran and teach it.",
     "Sahih al-Bukhari 5027"),
    ("Whoever believes in Allah and the Last Day, let him speak good or remain silent.",
     "Sahih al-Bukhari 6018; Sahih Muslim 47"),
    ("Allah is Gentle and loves gentleness in all things.",
     "Sahih al-Bukhari 6927; Sahih Muslim 2593"),
    ("The strong is not the one who overcomes people by wrestling; the strong is the one who controls himself in anger.",
     "Sahih al-Bukhari 6114; Sahih Muslim 2609"),
    ("Cleanliness is part of faith.",
     "Sahih Muslim 223"),
    ("The best of you are the best to their families, and I am the best of you to my family.",
     "Sunan al-Tirmidhi 3895"),
    ("Whoever fasts Ramadan out of faith and hope for reward, his past sins will be forgiven.",
     "Sahih al-Bukhari 38; Sahih Muslim 760"),
    ("Charity does not decrease wealth.",
     "Sahih Muslim 2588"),
    ("Seek knowledge from the cradle to the grave.",
     "Reported in Shu'ab al-Iman (al-Bayhaqi) — commonly quoted, graded weak by some scholars"),
    ("The best deeds are those done consistently, even if small.",
     "Sahih al-Bukhari 6464; Sahih Muslim 783"),
    ("Whoever shows mercy to people, Allah will show mercy to him.",
     "Sunan al-Tirmidhi 1924"),
    ("Prayer is the pillar of the religion.",
     "Sunan al-Tirmidhi 2616 — commonly quoted; scholars differ on its grading"),
]

# ---------------------------------------------------------------- study notes
STUDY_NOTES: dict[str, str] = {
    "math": (
        "MATH — quick revision\n"
        "• Area rectangle = length × width; circle = πr²\n"
        "• Pythagoras: a² + b² = c² (right triangle)\n"
        "• Quadratic: x = (−b ± √(b²−4ac)) / 2a\n"
        "• (a+b)² = a² + 2ab + b²\n"
        "• Percentage: part ÷ whole × 100"
    ),
    "science": (
        "SCIENCE — quick revision\n"
        "• Water = H₂O; salt = NaCl; carbon dioxide = CO₂\n"
        "• Force = mass × acceleration (F = ma)\n"
        "• Speed = distance ÷ time\n"
        "• Plants make food by photosynthesis using sunlight\n"
        "• The heart pumps blood; the lungs take in oxygen"
    ),
    "english": (
        "ENGLISH — quick revision\n"
        "• Present simple: I/you/we/they play; he/she plays\n"
        "• Past simple: regular verbs add -ed (walk → walked)\n"
        "• Articles: 'a' before consonants, 'an' before vowels\n"
        "• Comparative: big → bigger; good → better\n"
        "• Capital letter at the start of a sentence and for names"
    ),
    "islamic": (
        "ISLAMIC — quick revision\n"
        "• Five Pillars: Shahada, Salah, Zakat, Sawm, Hajj\n"
        "• The Quran has 114 surahs; first is Al-Fatiha\n"
        "• First revelation: Surah Al-Alaq, in Cave Hira\n"
        "• Five daily prayers: Fajr, Dhuhr, Asr, Maghrib, Isha\n"
        "• The Prophet Muhammad ﷺ was born in Makkah in 570 CE"
    ),
}


def random_vocab() -> tuple[str, str, str, str]:
    return random.choice(VOCAB)


def random_quiz() -> tuple[str, list[str], int]:
    return random.choice(QUIZ)


def random_gk() -> tuple[str, list[str], int]:
    return random.choice(GK)


def random_hadith() -> tuple[str, str]:
    return random.choice(HADITH)


def surah_by_number(n: int) -> tuple[int, str, str, int] | None:
    if 1 <= n <= 114:
        return QURAN_SURAHS[n - 1]
    return None


def daily_vocab(day_of_year: int) -> tuple[str, str, str, str]:
    """Deterministic word of the day (same word all day)."""
    return VOCAB[day_of_year % len(VOCAB)]
