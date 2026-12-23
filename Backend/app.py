
import os
import secrets
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from threading import RLock

os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
os.environ["HF_HUB_DISABLE_TELEMETRY"] = "1"

from flask import Flask, request, jsonify, send_file, session
from flask_cors import CORS
from werkzeug.utils import secure_filename
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.exceptions import HTTPException, InternalServerError

from database import db, User, TranslationHistory
from config import LANGUAGES
from stt import transcribe_audio
from translator import translate_text
from tts import generate_speech, SUPPORTED_LANGUAGES
from document_translator import (
    process_document,
    create_docx,
    create_translated_pdf,
    save_pptx
)


# --------------------------------------------------
# FLASK APPLICATION CONFIGURATION
# --------------------------------------------------

app = Flask(__name__)

app.secret_key = "linguavoice-local-secret-key-change-later"

app.config["SQLALCHEMY_DATABASE_URI"] = "sqlite:///linguavoice.db"
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
app.config["MAX_CONTENT_LENGTH"] = 25 * 1024 * 1024
document_jobs = {}
document_jobs_lock = RLock()
document_executor = ThreadPoolExecutor(
    max_workers=1,
    thread_name_prefix="document-translation"
)
DOCUMENT_JOB_TTL_SECONDS = 3600

db.init_app(app)

CORS(app, supports_credentials=True)


@app.errorhandler(HTTPException)
def handle_api_http_error(error):
    if request.path.startswith("/api/"):
        return jsonify({
            "success": False,
            "message": error.description or "API request failed."
        }), error.code
    return error


@app.errorhandler(Exception)
def handle_api_unexpected_error(error):
    if request.path.startswith("/api/"):
        app.logger.exception("Unhandled API error for %s", request.path)
        return jsonify({
            "success": False,
            "message": "The API request could not be completed."
        }), 500
    return InternalServerError()

with app.app_context():
    db.create_all()


# --------------------------------------------------
# HOME AND HEALTH
# --------------------------------------------------

@app.route("/")
def home():
    return jsonify({
        "message": "TrioTalk Backend is running",
        "status": "success"
    })


@app.route("/api/health")
def health():
    return jsonify({"status": "healthy"})


@app.route("/api/languages", methods=["GET"])
def get_languages():
    return jsonify({
        "languages": list(LANGUAGES.keys())
    })


# --------------------------------------------------
# SPEECH TO TEXT
# --------------------------------------------------

@app.route("/api/transcribe", methods=["POST"])
def transcribe():

    if "audio" not in request.files:
        return jsonify({"error": "No audio file received"}), 400

    source_language = request.form.get("source_language")

    if source_language not in LANGUAGES:
        return jsonify({"error": "Invalid source language"}), 400

    audio = request.files["audio"]

    if not audio.filename:
        return jsonify({"error": "Empty audio file"}), 400

    suffix = os.path.splitext(
        secure_filename(audio.filename)
    )[1] or ".webm"

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=suffix
        ) as temp:
            audio.save(temp)
            temp_path = temp.name

        language_code = LANGUAGES[source_language]["whisper"]

        result = transcribe_audio(
            temp_path,
            language_code
        )

        return jsonify({
            "recognized_text": result["text"],
            "detected_language": result["language"],
            "language_probability": result["language_probability"],
            "source_language": source_language
        })

    except Exception:
        app.logger.exception("Transcription failed")
        return jsonify({"error": "Transcription failed"}), 500

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


# --------------------------------------------------
# TEXT TRANSLATION + SAVE HISTORY
# --------------------------------------------------

@app.route("/api/translate", methods=["POST"])
def translate():

    data = request.get_json(silent=True) or {}

    text = data.get("text", "")
    source_language = data.get("source_language")
    target_language = data.get("target_language")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Please enter text to translate"}), 400

    if source_language not in LANGUAGES:
        return jsonify({"error": "Invalid source language"}), 400

    if target_language not in LANGUAGES:
        return jsonify({"error": "Invalid target language"}), 400

    try:
        result = translate_text(
            text,
            source_language,
            target_language
        )

        user_id = session.get("user_id")

        if user_id:
            history = TranslationHistory(
                user_id=user_id,
                translation_type="text",
                source_language=source_language,
                target_language=target_language,
                original_text=text,
                translated_text=result
            )

            db.session.add(history)
            db.session.commit()

        return jsonify({
            "translated_text": result,
            "source_language": source_language,
            "target_language": target_language
        })

    except Exception:
        db.session.rollback()
        app.logger.exception("Translation failed")
        return jsonify({"error": "Translation failed"}), 500


# --------------------------------------------------
# TEXT TO SPEECH
# --------------------------------------------------


@app.route("/api/tts", methods=["POST"])
def text_to_speech():

    data = request.get_json(silent=True) or {}

    text = data.get("text", "")
    language = data.get("language")
    gender = data.get("gender", "Female")
    accent = data.get("accent", "Indian")

    if not isinstance(text, str) or not text.strip():
        return jsonify({"error": "Text cannot be empty"}), 400

    if not isinstance(language, str) or language not in LANGUAGES:
        return jsonify({"error": "Invalid language"}), 400

    if language not in SUPPORTED_LANGUAGES:
        return jsonify({
            "error": f"Speech generation is not available for {language} yet."
        }), 400

    if gender not in {"Male", "Female"}:
        return jsonify({"error": "Invalid voice gender"}), 400

    if language == "English" and accent not in {
        "Indian", "American", "British", "Australian"
    }:
        return jsonify({"error": "Invalid English accent"}), 400

    temp_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=".wav"
        ) as temp:
            temp_path = temp.name

        generate_speech(
            text,
            language,
            temp_path,
            gender,
            accent=accent
        )

        with open(temp_path, "rb") as audio_file:
            audio_data = BytesIO(audio_file.read())

        audio_data.seek(0)

        return send_file(
            audio_data,
            mimetype="audio/wav",
            as_attachment=True,
            download_name="triotalk.wav"
        )

    except Exception as error:
        app.logger.exception("Speech generation failed")
        return jsonify({"error": str(error)}), 500

    finally:
        if temp_path and os.path.exists(temp_path):
            os.remove(temp_path)


# --------------------------------------------------
# DOCUMENT TRANSLATION
# --------------------------------------------------


def _update_document_job(job_id, **updates):
    with document_jobs_lock:
        job = document_jobs.get(job_id)
        if not job:
            return
        job.update(updates)
        job["updated_at"] = time.time()


def _document_progress_callback(job_id):
    def update(event):
        event = dict(event)
        timings = event.pop("timings_seconds", None)
        with document_jobs_lock:
            job = document_jobs.get(job_id)
            if not job:
                return
            job.update(event)
            if timings:
                job.setdefault("timings_seconds", {}).update(timings)
            job["updated_at"] = time.time()

    return update


def _remove_document_job_files(job):
    for path in (job.get("input_path"), job.get("output_path")):
        if path and os.path.exists(path):
            os.remove(path)


def _prune_document_jobs():
    cutoff = time.time() - DOCUMENT_JOB_TTL_SECONDS
    with document_jobs_lock:
        expired_ids = [
            job_id
            for job_id, job in document_jobs.items()
            if job.get("status") in {"completed", "failed"}
            and job.get("updated_at", 0) < cutoff
        ]
        expired_jobs = [
            document_jobs.pop(job_id)
            for job_id in expired_ids
        ]

    for job in expired_jobs:
        _remove_document_job_files(job)


def _run_document_job(job_id, source_language, target_language):
    with document_jobs_lock:
        job = document_jobs[job_id]
        input_path = job["input_path"]
        extension = job["extension"]
        filename = job["filename"]

    output_path = None
    started = time.perf_counter()
    try:
        _update_document_job(
            job_id,
            status="processing",
            stage="extracting",
            progress=1
        )
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=extension
        ) as temp_output:
            output_path = temp_output.name
        _update_document_job(job_id, output_path=output_path)

        translated_document = process_document(
            input_path,
            source_language,
            target_language,
            progress_callback=_document_progress_callback(job_id)
        )

        if extension == ".docx":
            _update_document_job(
                job_id,
                stage="generating_document",
                progress=94
            )
            create_docx(translated_document, output_path)
            timings = {
                "document_generation": round(
                    time.perf_counter() - started,
                    3
                )
            }
        elif extension == ".pptx":
            _update_document_job(job_id, stage="reconstructing_document", progress=94)
            save_pptx(translated_document, output_path)
            timings = {"presentation_generation": round(time.perf_counter() - started, 3)}
        else:
            timings = create_translated_pdf(
                input_path,
                translated_document,
                output_path,
                target_language,
                progress_callback=_document_progress_callback(job_id)
            )

        pages_completed = 1
        with document_jobs_lock:
            job = document_jobs.get(job_id)
            if job:
                job.setdefault("timings_seconds", {}).update(timings)
                job["timings_seconds"]["total"] = round(
                    time.perf_counter() - started,
                    3
                )
                pages_completed = job.get("total_pages", 1)

        _update_document_job(
            job_id,
            status="completed",
            stage="completed",
            progress=100,
            pages_completed=pages_completed,
            total_pages=pages_completed
        )
    except ValueError as error:
        with document_jobs_lock:
            failed_job = document_jobs.get(job_id, {})
            failed_stage = failed_job.get("stage", "unknown")
            current_slide = failed_job.get("current_slide")
            completed_segments = failed_job.get("segments_completed", 0)
            total_segments = failed_job.get("total_segments", 0)
        app.logger.exception(
            "Document job failed for %s at stage=%s slide=%s "
            "segments=%s/%s",
            filename, failed_stage, current_slide,
            completed_segments, total_segments
        )
        _update_document_job(
            job_id,
            status="failed",
            stage="failed",
            error=str(error)
        )
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
    except Exception as error:
        with document_jobs_lock:
            failed_job = document_jobs.get(job_id, {})
            failed_stage = failed_job.get("stage", "unknown")
            current_slide = failed_job.get("current_slide")
            current_segment = failed_job.get("current_segment")
            completed_segments = failed_job.get("segments_completed", 0)
            total_segments = failed_job.get("total_segments", 0)
        app.logger.exception(
            "Background document translation failed for %s at stage=%s "
            "slide=%s segment=%s completed=%s/%s",
            filename, failed_stage, current_slide, current_segment,
            completed_segments, total_segments
        )
        safe_error = "Document translation failed. Check the backend log for details."
        if (
            extension == ".pptx"
            and isinstance(error, RuntimeError)
            and str(error).startswith(
                "Translation model returned an empty result after retry"
            )
        ):
            # This diagnostic contains only segment position and a content
            # hash, never the presentation text itself.
            safe_error = str(error)
        _update_document_job(
            job_id,
            status="failed",
            stage="failed",
            error=safe_error
        )
        if output_path and os.path.exists(output_path):
            os.remove(output_path)
    finally:
        if input_path and os.path.exists(input_path):
            os.remove(input_path)
        _update_document_job(job_id, input_path=None)


@app.route("/api/translate-document", methods=["POST"])
def translate_document():

    uploaded_file = request.files.get("file")
    source_language = request.form.get("source_language")
    target_language = request.form.get("target_language")

    if not uploaded_file or not uploaded_file.filename:
        return jsonify({"error": "Please upload a document."}), 400

    if source_language not in LANGUAGES:
        return jsonify({"error": "Invalid source language."}), 400

    if target_language not in LANGUAGES:
        return jsonify({"error": "Invalid target language."}), 400

    filename = secure_filename(uploaded_file.filename)
    extension = os.path.splitext(filename)[1].lower()

    if extension not in {".pdf", ".docx", ".pptx"}:
        return jsonify({
            "error": "Only PDF, DOCX, and PPTX files are supported."
        }), 400

    input_path = None
    output_path = None

    try:
        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=extension
        ) as temp_input:
            input_path = temp_input.name

        uploaded_file.save(input_path)

        if request.args.get("progress") == "1":
            _prune_document_jobs()
            job_id = secrets.token_urlsafe(18)
            with document_jobs_lock:
                document_jobs[job_id] = {
                    "status": "queued",
                    "stage": "queued",
                    "progress": 0,
                    "pages_completed": 0,
                    "total_pages": 0,
                    "segments_completed": 0,
                    "total_segments": 0,
                    "timings_seconds": {},
                    "filename": filename,
                    "extension": extension,
                    "input_path": input_path,
                    "output_path": None,
                    "created_at": time.time(),
                    "updated_at": time.time()
                }
            document_executor.submit(
                _run_document_job,
                job_id,
                source_language,
                target_language
            )
            input_path = None
            return jsonify({
                "job_id": job_id,
                "status_url": f"/api/translate-document/{job_id}",
                "download_url": (
                    f"/api/translate-document/{job_id}/download"
                )
            }), 202

        translated_paragraphs = process_document(
            input_path,
            source_language,
            target_language
        )

        output_extension = extension

        with tempfile.NamedTemporaryFile(
            delete=False,
            suffix=output_extension
        ) as temp_output:
            output_path = temp_output.name

        if extension == ".docx":
            create_docx(translated_paragraphs, output_path)

            mimetype = (
                "application/vnd.openxmlformats-officedocument."
                "wordprocessingml.document"
            )

        elif extension == ".pptx":
            save_pptx(translated_paragraphs, output_path)
            mimetype = (
                "application/vnd.openxmlformats-officedocument."
                "presentationml.presentation"
            )
        else:
            create_translated_pdf(
                input_path,
                translated_paragraphs,
                output_path,
                target_language
            )
            mimetype = "application/pdf"

        with open(output_path, "rb") as output_file:
            output_data = BytesIO(output_file.read())

        output_data.seek(0)

        return send_file(
            output_data,
            mimetype=mimetype,
            as_attachment=True,
            download_name=f"translated_{filename}"
        )

    except ValueError as error:
        return jsonify({"error": str(error)}), 400

    except Exception:
        app.logger.exception("Document translation failed")

        return jsonify({
            "error": "Document translation failed."
        }), 500

    finally:
        for path in (input_path, output_path):
            if path and os.path.exists(path):
                os.remove(path)


@app.route("/api/translate-document/<job_id>", methods=["GET"])
def document_translation_status(job_id):
    with document_jobs_lock:
        job = document_jobs.get(job_id)
        if not job:
            return jsonify({"error": "Document translation job not found."}), 404
        status = {
            key: value
            for key, value in job.items()
            if key not in {"input_path", "output_path", "filename"}
        }

    return jsonify(status)


@app.route(
    "/api/translate-document/<job_id>/download",
    methods=["GET"]
)
def download_translated_document(job_id):
    with document_jobs_lock:
        job = document_jobs.get(job_id)
        if not job:
            return jsonify({"error": "Document translation job not found."}), 404
        if job.get("status") != "completed":
            return jsonify({
                "error": "The translated document is not ready yet."
            }), 409
        output_path = job.get("output_path")
        filename = job.get("filename")
        extension = job.get("extension")

    mimetype = {
        ".pdf": "application/pdf",
        ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    }.get(extension, "application/octet-stream")
    try:
        with open(output_path, "rb") as output_file:
            output_data = BytesIO(output_file.read())
    except OSError:
        app.logger.exception("Unable to read translated document output")
        return jsonify({"error": "Translated document is unavailable."}), 500

    output_data.seek(0)
    _remove_document_job_files(job)
    with document_jobs_lock:
        document_jobs.pop(job_id, None)

    return send_file(
        output_data,
        mimetype=mimetype,
        as_attachment=True,
        download_name=f"translated_{filename}"
    )


# --------------------------------------------------
# USER SIGNUP
# --------------------------------------------------

@app.route("/api/auth/signup", methods=["POST"])
def signup():

    data = request.get_json(silent=True) or {}

    name = data.get("name", "").strip()
    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    if not name or not email or not password:
        return jsonify({"error": "All fields are required"}), 400

    if len(password) < 8:
        return jsonify({
            "error": "Password must be at least 8 characters"
        }), 400

    existing_user = User.query.filter_by(email=email).first()

    if existing_user:
        return jsonify({"error": "Email already registered"}), 409

    new_user = User(
        name=name,
        email=email,
        password_hash=generate_password_hash(password)
    )

    try:
        db.session.add(new_user)
        db.session.commit()

        return jsonify({
            "message": "Account created successfully",
            "user_id": new_user.id
        }), 201

    except Exception:
        db.session.rollback()
        app.logger.exception("Signup failed")
        return jsonify({"error": "Account creation failed"}), 500


# --------------------------------------------------
# USER LOGIN
# --------------------------------------------------

@app.route("/api/auth/login", methods=["POST"])
def login():

    data = request.get_json(silent=True) or {}

    email = data.get("email", "").strip().lower()
    password = data.get("password", "")

    user = User.query.filter_by(email=email).first()

    if not user or not check_password_hash(user.password_hash, password):
        return jsonify({"error": "Invalid email or password"}), 401

    session["user_id"] = user.id

    return jsonify({
        "message": "Login successful",
        "user": {
            "id": user.id,
            "name": user.name,
            "email": user.email
        }
    }), 200


# --------------------------------------------------
# USER LOGOUT
# --------------------------------------------------

@app.route("/api/auth/logout", methods=["POST"])
def logout():

    session.pop("user_id", None)

    return jsonify({
        "message": "Logout successful"
    }), 200


# --------------------------------------------------
# GET LOGGED-IN USER'S TRANSLATION HISTORY
# --------------------------------------------------

@app.route("/api/history", methods=["GET"])
def get_history():

    user_id = session.get("user_id")

    if not user_id:
        return jsonify({"error": "Please log in"}), 401

    try:
        history = TranslationHistory.query.filter_by(
            user_id=user_id
        ).order_by(
            TranslationHistory.created_at.desc()
        ).all()

        return jsonify({
            "history": [
                {
                    "id": item.id,
                    "type": item.translation_type,
                    "source_language": item.source_language,
                    "target_language": item.target_language,
                    "original_text": item.original_text,
                    "translated_text": item.translated_text,
                    "filename": item.filename,
                    "created_at": item.created_at.isoformat()
                }
                for item in history
            ]
        }), 200, {"Cache-Control": "no-store"}

    except Exception:
        app.logger.exception("History retrieval failed")
        return jsonify({"error": "Could not retrieve history"}), 500


@app.route("/api/history/<int:history_id>", methods=["DELETE"])
def delete_history_item(history_id):
    user_id = session.get("user_id")
    if not user_id:
        return jsonify({"error": "Please log in"}), 401

    try:
        history_item = TranslationHistory.query.filter_by(
            id=history_id,
            user_id=user_id
        ).one_or_none()
        if history_item is None:
            return jsonify({"error": "History entry not found."}), 404

        db.session.delete(history_item)
        db.session.commit()

        return jsonify({
            "message": "History entry deleted successfully.",
            "id": history_id
        }), 200
    except Exception:
        db.session.rollback()
        app.logger.exception(
            "History deletion failed for entry %s", history_id
        )
        return jsonify({"error": "Could not delete history entry."}), 500

@app.route("/api/history/clear", methods=["DELETE"])
def clear_history():

    user_id = session.get("user_id")

    if not user_id:
        return jsonify({"error": "Please log in"}), 401

    try:
        deleted_count = TranslationHistory.query.filter_by(
            user_id=user_id
        ).delete(synchronize_session=False)

        db.session.commit()

        return jsonify({
            "message": "Translation history cleared successfully",
            "deleted_count": deleted_count
        }), 200

    except Exception:
        db.session.rollback()
        app.logger.exception("History clearing failed")
        return jsonify({"error": "Could not clear history"}), 500
# --------------------------------------------------
# RUN APPLICATION
# --------------------------------------------------

if __name__ == "__main__":
    app.run(
        host="0.0.0.0",
        port=5000,
        debug=False
    )
