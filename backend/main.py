import difflib
import os
import re
import sqlite3
import tempfile
from contextlib import asynccontextmanager
from typing import Optional

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

# ---------------------------------------------------------------------------
# Database helpers
# ---------------------------------------------------------------------------

DEFAULT_DB_PATH = os.path.join(os.path.dirname(__file__), "sentences.db")
DB_PATH = os.environ.get("DB_PATH", DEFAULT_DB_PATH)


def ensure_db_dir():
    db_dir = os.path.dirname(DB_PATH)
    if db_dir:
        os.makedirs(db_dir, exist_ok=True)


def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    ensure_db_dir()
    conn = get_db()
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS sentences (
            id         INTEGER PRIMARY KEY AUTOINCREMENT,
            english    TEXT    NOT NULL,
            korean     TEXT    NOT NULL,
            category   TEXT    NOT NULL DEFAULT '',
            created_at TEXT    NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    # Migrate existing DB: add category column if missing
    cols = [r[1] for r in conn.execute("PRAGMA table_info(sentences)").fetchall()]
    if 'category' not in cols:
        conn.execute("ALTER TABLE sentences ADD COLUMN category TEXT NOT NULL DEFAULT ''")
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS quiz_history (
            id          INTEGER PRIMARY KEY AUTOINCREMENT,
            sentence_id INTEGER NOT NULL,
            user_text   TEXT    NOT NULL DEFAULT '',
            score       INTEGER NOT NULL,
            is_correct  INTEGER NOT NULL,
            created_at  TEXT    NOT NULL DEFAULT (datetime('now'))
        )
        """
    )
    conn.commit()
    conn.close()


# ---------------------------------------------------------------------------
# Whisper model (loaded once at startup)
# ---------------------------------------------------------------------------

whisper_model = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global whisper_model
    from faster_whisper import WhisperModel  # type: ignore

    print("Loading Whisper model (small, CPU, int8)…")
    whisper_model = WhisperModel("small", device="cpu", compute_type="int8")
    print("Whisper model ready.")

    init_db()

    yield

    # shutdown — nothing to clean up
    whisper_model = None


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(title="English Study API", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# ---------------------------------------------------------------------------
# Utility
# ---------------------------------------------------------------------------


def normalize(text: str) -> str:
    """Lowercase, remove punctuation, collapse whitespace."""
    text = text.lower()
    text = re.sub(r"[^\w\s]", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def score_similarity(user: str, correct: str) -> int:
    a, b = normalize(user), normalize(correct)
    seq = difflib.SequenceMatcher(None, a, b).ratio()
    a_words, b_words = set(a.split()), set(b.split())
    word_overlap = len(a_words & b_words) / max(len(b_words), 1)
    return round((seq + word_overlap) / 2 * 100)


def save_upload_to_tmp(upload: UploadFile) -> str:
    """Save the uploaded audio bytes to a temp file; return the path."""
    content_type = upload.content_type or ""
    # Safari iPhone sends audio/mp4; Chrome/Android sends audio/webm
    if "mp4" in content_type or "m4a" in content_type:
        suffix = ".mp4"
    elif "ogg" in content_type:
        suffix = ".ogg"
    elif "wav" in content_type:
        suffix = ".wav"
    else:
        suffix = ".webm"

    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=suffix)
    tmp.write(upload.file.read())
    tmp.flush()
    tmp.close()
    return tmp.name


def transcribe_audio(path: str, language: Optional[str] = None) -> str:
    """Run faster-whisper on the given file; return transcript string."""
    kwargs = {}
    if language:
        kwargs["language"] = language

    segments, _info = whisper_model.transcribe(path, beam_size=5, vad_filter=True, **kwargs)
    text = " ".join(seg.text.strip() for seg in segments).strip()
    return text


# ---------------------------------------------------------------------------
# Pydantic schemas
# ---------------------------------------------------------------------------


class SentenceCreate(BaseModel):
    english: str
    korean: str
    category: str = ''


class SentenceUpdate(BaseModel):
    english: Optional[str] = None
    korean: Optional[str] = None
    category: Optional[str] = None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@app.post("/transcribe")
async def transcribe(
    audio: UploadFile = File(...),
    language: Optional[str] = Form(None),
):
    """Transcribe an audio file; optionally hint the language."""
    if whisper_model is None:
        raise HTTPException(status_code=503, detail="Whisper model not ready")

    path = save_upload_to_tmp(audio)
    try:
        text = transcribe_audio(path, language)
    finally:
        os.unlink(path)

    return {"text": text}


@app.get("/healthz")
def healthz():
    return {"ok": True, "whisper_ready": whisper_model is not None}


@app.get("/sentences")
def list_sentences():
    conn = get_db()
    rows = conn.execute(
        "SELECT id, english, korean, category, created_at FROM sentences ORDER BY created_at DESC"
    ).fetchall()
    conn.close()
    return [dict(r) for r in rows]


@app.post("/sentences", status_code=201)
def create_sentence(body: SentenceCreate):
    conn = get_db()
    cur = conn.execute(
        "INSERT INTO sentences (english, korean, category) VALUES (?, ?, ?)",
        (body.english.strip(), body.korean.strip(), body.category.strip()),
    )
    conn.commit()
    row = conn.execute(
        "SELECT id, english, korean, category, created_at FROM sentences WHERE id = ?",
        (cur.lastrowid,),
    ).fetchone()
    conn.close()
    return dict(row)


@app.put("/sentences/{sentence_id}")
def update_sentence(sentence_id: int, body: SentenceUpdate):
    conn = get_db()
    row = conn.execute(
        "SELECT id, english, korean, category FROM sentences WHERE id = ?", (sentence_id,)
    ).fetchone()
    if row is None:
        conn.close()
        raise HTTPException(status_code=404, detail="Sentence not found")

    english  = body.english.strip()  if body.english  is not None else row["english"]
    korean   = body.korean.strip()   if body.korean   is not None else row["korean"]
    category = body.category.strip() if body.category is not None else row["category"]

    conn.execute(
        "UPDATE sentences SET english = ?, korean = ?, category = ? WHERE id = ?",
        (english, korean, category, sentence_id),
    )
    conn.commit()
    updated = conn.execute(
        "SELECT id, english, korean, category, created_at FROM sentences WHERE id = ?",
        (sentence_id,),
    ).fetchone()
    conn.close()
    return dict(updated)


@app.delete("/sentences/{sentence_id}", status_code=204)
def delete_sentence(sentence_id: int):
    conn = get_db()
    result = conn.execute(
        "DELETE FROM sentences WHERE id = ?", (sentence_id,)
    )
    conn.commit()
    conn.close()
    if result.rowcount == 0:
        raise HTTPException(status_code=404, detail="Sentence not found")
    return JSONResponse(status_code=204, content=None)


@app.get("/categories")
def list_categories():
    conn = get_db()
    rows = conn.execute(
        "SELECT DISTINCT category FROM sentences WHERE category != '' ORDER BY category"
    ).fetchall()
    conn.close()
    return [r["category"] for r in rows]


@app.get("/quiz/next")
def quiz_next():
    conn = get_db()
    row = conn.execute(
        "SELECT id, korean FROM sentences ORDER BY RANDOM() LIMIT 1"
    ).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="No sentences saved yet")
    return {"id": row["id"], "korean": row["korean"]}


@app.post("/quiz/check")
async def quiz_check(
    sentence_id: int = Form(...),
    audio: UploadFile = File(...),
):
    if whisper_model is None:
        raise HTTPException(status_code=503, detail="Whisper model not ready")

    conn = get_db()
    row = conn.execute(
        "SELECT english FROM sentences WHERE id = ?", (sentence_id,)
    ).fetchone()
    conn.close()
    if row is None:
        raise HTTPException(status_code=404, detail="Sentence not found")

    correct_text = row["english"]

    path = save_upload_to_tmp(audio)
    try:
        user_text = transcribe_audio(path, language="en")
    finally:
        os.unlink(path)

    score = score_similarity(user_text, correct_text)
    is_correct = score >= 75

    conn = get_db()
    conn.execute(
        "INSERT INTO quiz_history (sentence_id, user_text, score, is_correct) VALUES (?, ?, ?, ?)",
        (sentence_id, user_text, score, int(is_correct)),
    )
    conn.commit()
    conn.close()

    return {
        "correct": is_correct,
        "score": score,
        "user_text": user_text,
        "answer": correct_text,
    }


@app.get("/quiz/history")
def get_quiz_history():
    conn = get_db()
    rows = conn.execute(
        """
        SELECT s.id, s.english, s.korean,
               COUNT(*) AS wrong_count,
               GROUP_CONCAT(h.user_text, '||') AS wrong_attempts
        FROM sentences s
        JOIN quiz_history h ON h.sentence_id = s.id
        WHERE h.is_correct = 0
        GROUP BY s.id
        ORDER BY wrong_count DESC
        """
    ).fetchall()
    conn.close()
    return [
        {
            "id": r["id"],
            "english": r["english"],
            "korean": r["korean"],
            "wrong_count": r["wrong_count"],
            "wrong_attempts": [a for a in (r["wrong_attempts"] or "").split("||") if a][-5:],
        }
        for r in rows
    ]


@app.get("/calendar/stats")
def calendar_stats(year: int, month: int):
    conn = get_db()
    sentences = conn.execute(
        """
        SELECT date(created_at) AS day, COUNT(*) AS cnt
        FROM sentences
        WHERE strftime('%Y', created_at) = ? AND strftime('%m', created_at) = ?
        GROUP BY day
        """,
        (str(year), f"{month:02d}"),
    ).fetchall()
    quizzes = conn.execute(
        """
        SELECT date(created_at) AS day, COUNT(*) AS cnt, ROUND(AVG(score)) AS avg_score
        FROM quiz_history
        WHERE strftime('%Y', created_at) = ? AND strftime('%m', created_at) = ?
        GROUP BY day
        """,
        (str(year), f"{month:02d}"),
    ).fetchall()
    conn.close()
    stats = {}
    for r in sentences:
        stats.setdefault(r["day"], {})["sentences"] = r["cnt"]
    for r in quizzes:
        stats.setdefault(r["day"], {}).update({"quizzes": r["cnt"], "avg_score": int(r["avg_score"])})
    return stats


@app.post("/transcribe/multi")
async def transcribe_multi(audio: UploadFile = File(...)):
    """Transcribe mixed Korean/English audio; return paired sentence list."""
    if whisper_model is None:
        raise HTTPException(status_code=503, detail="Whisper model not ready")

    path = save_upload_to_tmp(audio)
    try:
        segments, _ = whisper_model.transcribe(path, beam_size=5, vad_filter=True)
        segs = [s.text.strip() for s in segments if s.text.strip()]
    finally:
        os.unlink(path)

    # Group consecutive segments by language (Korean vs English)
    groups = []
    for text in segs:
        is_ko = bool(re.search(r'[가-힣]', text))
        if groups and groups[-1]["is_ko"] == is_ko:
            groups[-1]["text"] += " " + text
        else:
            groups.append({"text": text, "is_ko": is_ko})

    # Pair adjacent groups: expect alternating KO/EN (or EN/KO)
    pairs = []
    for i in range(0, len(groups) - 1, 2):
        if len(pairs) >= 10:
            break
        a, b = groups[i], groups[i + 1]
        pairs.append({
            "korean": a["text"] if a["is_ko"] else b["text"],
            "english": b["text"] if a["is_ko"] else a["text"],
        })

    return {"pairs": pairs}


# ---------------------------------------------------------------------------
# Static files (must come last so API routes take priority)
# ---------------------------------------------------------------------------

static_dir = os.path.join(os.path.dirname(__file__), "static")
os.makedirs(static_dir, exist_ok=True)
app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
