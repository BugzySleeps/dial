"""Genres and station types, matched against Radio Browser's free-form, many-language tags (and station names)."""
import re

# id, name, group, words that mean it (matched as whole words inside a tag or the station name)
GENRES = [
    # ---- music
    ("pop", "Pop", "Music", ["pop", "top 40", "top40", "hits", "top hits", "adult contemporary", "chart", "charts"]),
    ("rock", "Rock", "Music", ["rock", "classic rock", "hard rock", "punk", "grunge"]),
    ("indie", "Indie & Alternative", "Music", ["indie", "alternative", "alt rock", "eclectic", "college rock"]),
    ("hiphop", "Hip-Hop & R&B", "Music", ["hip hop", "hiphop", "hip-hop", "rap", "r&b", "rnb", "urban", "trap"]),
    ("electronic", "Electronic & Dance", "Music", ["electronic", "electronica", "dance", "house", "techno", "edm", "trance",
                                                   "electro", "drum and bass", "dnb", "dubstep", "club"]),
    ("chill", "Chill & Lo-fi", "Music", ["chillout", "chill", "lounge", "lofi", "lo-fi", "ambient", "downtempo",
                                         "easy listening", "relax", "relaxing", "meditation"]),
    ("jazz", "Jazz", "Music", ["jazz", "smooth jazz", "swing", "bebop", "big band"]),
    ("classical", "Classical", "Music", ["classical", "classic music", "clásica", "clasica", "klassik", "classique",
                                         "opera", "baroque", "orchestral", "symphony"]),
    ("soul", "Soul, Funk & Blues", "Music", ["soul", "funk", "blues", "motown", "disco", "rhythm and blues"]),
    ("oldies", "Oldies & Retro", "Music", ["oldies", "60s", "70s", "80s", "90s", "retro", "classic hits",
                                           "música del recuerdo", "golden oldies", "nostalgia"]),
    ("country", "Country & Folk", "Music", ["country", "folk", "americana", "bluegrass", "singer-songwriter"]),
    ("latin", "Latin", "Music", ["latin", "latino", "latina", "salsa", "reggaeton", "cumbia", "bachata", "merengue",
                                 "regional mexican", "regional mexicana", "banda", "grupera", "grupero", "tropical",
                                 "música mexicana", "ranchera", "norteña", "vallenato", "bossa nova", "samba", "mpb", "sertanejo"]),
    ("reggae", "Reggae & Caribbean", "Music", ["reggae", "dancehall", "ska", "soca", "calypso", "dub", "kompa", "zouk"]),
    ("metal", "Metal", "Music", ["metal", "heavy metal", "death metal", "black metal", "metalcore"]),
    ("african", "Afrobeats & African", "Music", ["afrobeats", "afrobeat", "afro", "highlife", "amapiano", "bongo",
                                                 "gqom", "kwaito", "soukous", "makossa", "african"]),
    ("asian", "Asian Pop & Anime", "Music", ["k-pop", "kpop", "j-pop", "jpop", "c-pop", "cpop", "anime", "city pop",
                                             "bollywood", "j-rock", "vocaloid", "enka", "t-pop", "mandopop", "cantopop"]),
    ("world", "World & Traditional", "Music", ["world", "world music", "traditional", "folklore", "ethnic", "celtic",
                                               "flamenco", "fado", "tango", "chanson", "arabic music", "turkish music"]),
    # ---- talk, faith & the rest
    ("news", "News", "Talk & more", ["news", "noticias", "nachrichten", "actualités", "actualites", "informação",
                                     "información", "news talk", "news/talk", "headlines", "notícias"]),
    ("talk", "Talk", "Talk & more", ["talk", "talk radio", "talk show", "conversation", "entrevistas", "culture",
                                     "podcast", "podcasts", "debate", "opinion"]),
    ("sports", "Sports", "Talk & more", ["sports", "sport", "deportes", "deporte", "esportes", "football", "fútbol",
                                         "futbol", "soccer", "baseball", "basketball", "cricket"]),
    ("christian", "Christian", "Talk & more", ["christian", "gospel", "worship", "praise", "catholic", "católica",
                                               "catolica", "católico", "catolico", "evangelical", "evangelica",
                                               "evangélica", "cristiana", "cristiano", "cristã", "cristão", "bible",
                                               "biblical", "church", "ccm", "jesus", "christ", "christlich", "chrétien"]),
    ("islamic", "Islamic & Quran", "Talk & more", ["islamic", "islam", "quran", "koran", "qur'an", "nasheed",
                                                   "muslim", "القرآن"]),
    ("spiritual", "Other faiths & Spiritual", "Talk & more", ["spiritual", "buddhist", "buddhism", "hindu", "devotional",
                                                              "bhajan", "kirtan", "jewish", "sikh", "gurbani"]),
    ("public", "Public & Community", "Talk & more", ["public radio", "npr", "community", "community radio", "college",
                                                     "college radio", "university", "student", "campus", "freies radio"]),
    ("kids", "Kids & Family", "Talk & more", ["kids", "children", "children's", "niños", "infantil", "family", "kinder"]),
    ("comedy", "Comedy", "Talk & more", ["comedy", "humor", "humour", "stand-up", "standup"]),
]

# Things that would match a genre's words but aren't it: holiday music streams tagged "christian" aren't faith radio.
EXCLUDE = {
    "christian": ["christmas", "xmas", "holiday", "holidays", "navidad", "weihnachten", "noël"],
}

# One pass per station: a single alternation of every word (longest first), each word -> the genres it means.
_WORD_GENRES = {}
for _gid, _name, _group, _words in GENRES:
    for _w in _words:
        _WORD_GENRES.setdefault(_w.lower(), set()).add(_gid)
_ALL = re.compile(r"(?<![\w&'-])(" + "|".join(re.escape(w) for w in sorted(_WORD_GENRES, key=len, reverse=True))
                  + r")(?![\w&'-])", re.IGNORECASE)
_EXCL = {g: re.compile(r"(?<![\w&'-])(" + "|".join(map(re.escape, ws)) + r")(?![\w&'-])", re.IGNORECASE)
         for g, ws in EXCLUDE.items()}
NAMES = {gid: name for gid, name, _, _ in GENRES}


def genres_of(station):
    """Set of genre ids a station belongs to (tags first; the name counts too, e.g. "Smooth Jazz 24")."""
    text = " , ".join([station.get("tags") or "", station.get("name") or ""])
    out = set()
    for w in _ALL.findall(text):
        out |= _WORD_GENRES[w.lower()]
    for g, pat in _EXCL.items():
        if g in out and pat.search(text):
            out.discard(g)
    return out


def tag_queries(gid):
    """A few Radio Browser tags to ask the full directory for, for a genre's station list."""
    words = next(w for g, _, _, w in GENRES if g == gid)
    return words[:3]


# ---------------------------------------------------------------- languages
# Radio Browser's language field is free text in many spellings ("brazilian portuguese", "português (brasil)",
# "română", "castellano. español"). Each canonical language is matched by a pattern over that field.
LANGUAGES = [
    ("english", "English", r"english|inglés|anglais"),
    ("spanish", "Spanish", r"spanish|español|espanol|castellano"),
    ("german", "German", r"german|deutsch"),
    ("french", "French", r"french|français|francais"),
    ("portuguese", "Portuguese", r"portug"),
    ("italian", "Italian", r"italian|italiano"),
    ("dutch", "Dutch", r"dutch|nederlands|flemish|vlaams"),
    ("arabic", "Arabic", r"arabic|عربي|العربية"),
    ("russian", "Russian", r"russian|русский"),
    ("swahili", "Swahili", r"swahili|kiswahili"),
    ("polish", "Polish", r"polish|polski"),
    ("turkish", "Turkish", r"turkish|türkçe|turkce"),
    ("indonesian", "Indonesian", r"indonesia|bahasa(?! melayu)"),
    ("greek", "Greek", r"greek|ελληνικά"),
    ("croatian", "Croatian", r"croatian|hrvatski"),
    ("ukrainian", "Ukrainian", r"ukrain"),
    ("romanian", "Romanian", r"romanian|romania|român|romÃ¢n"),
    ("hungarian", "Hungarian", r"hungarian|magyar"),
    ("hindi", "Hindi", r"hindi"),
    ("serbian", "Serbian", r"serbian|srpski"),
    ("swedish", "Swedish", r"swedish|svenska"),
    ("chinese", "Chinese", r"chinese|mandarin|cantonese|中文|普通话"),
    ("czech", "Czech", r"czech|čeština|cestina"),
    ("bulgarian", "Bulgarian", r"bulgarian"),
    ("norwegian", "Norwegian", r"norwegian|norsk"),
    ("japanese", "Japanese", r"japanese|日本語"),
    ("catalan", "Catalan", r"catalan|català"),
    ("danish", "Danish", r"danish|dansk"),
    ("korean", "Korean", r"korean|한국어"),
    ("thai", "Thai", r"thai"),
    ("hebrew", "Hebrew", r"hebrew|עברית"),
    ("persian", "Persian", r"persian|farsi|فارسی"),
    ("finnish", "Finnish", r"finnish|suomi"),
    ("vietnamese", "Vietnamese", r"vietnam"),
    ("tamil", "Tamil", r"tamil"),
    ("filipino", "Filipino", r"filipino|tagalog"),
    ("malay", "Malay", r"malay(?!alam)|melayu"),
    ("malayalam", "Malayalam", r"malayalam"),
    ("urdu", "Urdu", r"urdu"),
    ("amharic", "Amharic", r"amharic"),
    ("slovak", "Slovak", r"slovak|slovenčina"),
    ("slovenian", "Slovenian", r"sloven(ian|ščina)"),
    ("lithuanian", "Lithuanian", r"lithuan"),
    ("latvian", "Latvian", r"latvian"),
    ("estonian", "Estonian", r"estonian"),
    ("icelandic", "Icelandic", r"iceland"),
    ("irish", "Irish", r"irish|gaeilge"),
    ("welsh", "Welsh", r"welsh|cymraeg"),
    ("yoruba", "Yoruba", r"yoruba"),
    ("hausa", "Hausa", r"hausa"),
    ("zulu", "Zulu", r"zulu"),
]
_LANG_PATTERNS = [("lang:" + lid, re.compile(pat, re.IGNORECASE)) for lid, _, pat in LANGUAGES]
LANGUAGE_NAMES = {"lang:" + lid: name for lid, name, _ in LANGUAGES}


def languages_of(station):
    text = station.get("language") or ""
    return {lid for lid, pat in _LANG_PATTERNS if pat.search(text)} if text else set()


def api_language(gid):
    """Radio Browser language name to ask the full directory for a language band."""
    return gid[5:] if gid.startswith("lang:") else ""
