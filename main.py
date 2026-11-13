"""AI & data science daily news digest.

Usage:
    .venv/bin/python main.py              # collect → Gemini → email
    .venv/bin/python main.py --no-email   # build the digest, only save the HTML to output/
    .venv/bin/python main.py --no-llm     # only test the sources (no API key needed)
"""

import argparse
import logging
import sys
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import yaml
from dotenv import load_dotenv

from app.dedupe import deduplicate
from app.digest import format_date_tr, render_digest
from app.fetchers import enrich_articles, fetch_all
from app.storage import Storage

ROOT = Path(__file__).resolve().parent
log = logging.getLogger("digest")


def build_text_body(articles) -> str:
    lines = []
    for a in articles:
        lines += [f"• {a.title_tr} [{a.category}, {a.importance}/10]", f"  {a.summary_tr}", f"  {a.url}", ""]
    return "\n".join(lines) or "Bugün eşiği geçen yeni haber çıkmadı."


def select_articles(ranked, settings) -> list:
    """Takes the most important articles.

    Side sections (finance, general tech) first get their reserved slots so a busy AI day
    can't crowd them out, and are capped so they never crowd out AI news either.
    """
    limits = settings.get("category_limits", {})
    reserved = settings.get("category_reserved", {})
    by_importance = sorted(ranked, key=lambda a: a.importance, reverse=True)
    counts: dict[str, int] = {}
    selected = []

    def take(article) -> None:
        counts[article.category] = counts.get(article.category, 0) + 1
        selected.append(article)

    for category, slots in reserved.items():
        candidates = [a for a in by_importance
                      if a.category == category and a.importance >= settings["reserved_min_importance"]]
        for article in candidates[:slots]:
            take(article)

    for article in by_importance:
        if len(selected) >= settings["max_digest_items"] or article.importance < settings["min_importance"]:
            break
        if article in selected or counts.get(article.category, 0) >= limits.get(article.category, float("inf")):
            continue
        take(article)
    return sorted(selected, key=lambda a: a.importance, reverse=True)


def run(args) -> int:
    load_dotenv(ROOT / ".env")
    config = yaml.safe_load((ROOT / "config" / "sources.yaml").read_text(encoding="utf-8"))
    settings = config["settings"]
    storage = Storage(ROOT / "data" / "news.db")
    today = date.today()

    since = datetime.now(timezone.utc) - timedelta(hours=args.lookback_hours or settings["lookback_hours"])
    log.info("Haberler toplanıyor (%s sonrası)...", since.astimezone().strftime("%d.%m %H:%M"))
    collected, failed_sources = fetch_all(config, since)

    candidates = deduplicate(collected)
    if not args.preview:
        candidates = storage.filter_unseen(candidates)
    candidates = candidates[: settings["max_candidates"]]
    log.info("Toplam %d haber → tekrarsız ve daha önce gönderilmemiş: %d", len(collected), len(candidates))

    if args.no_llm:
        for a in candidates:
            print(f"[{a.source}] {a.title}\n    {a.url}")
        return 0

    from app.summarizer import Summarizer  # imported here so --no-llm works without an API key
    summarizer = Summarizer(settings["gemini_model"], config["interests"], settings.get("gemini_fallback_models"))

    selected = []
    if candidates:
        log.info("Gemini ile puanlanıyor...")
        ranked = summarizer.rank(candidates)
        selected = select_articles(ranked, settings)
        if selected:
            log.info("%d haber seçildi, sayfaları okunuyor...", len(selected))
            enrich_articles(selected)
            log.info("Türkçe özetler yazılıyor...")
            summarizer.summarize(selected)

    stats = {"collected": len(collected), "candidates": len(candidates), "failed_sources": failed_sources}
    html_body = render_digest(selected, today, settings["highlight_importance"], stats)
    output_path = ROOT / "output" / f"digest_{today.isoformat()}.html"
    output_path.parent.mkdir(exist_ok=True)
    output_path.write_text(html_body, encoding="utf-8")
    log.info("Bülten kaydedildi: %s", output_path)

    if not args.no_email:
        from app.mailer import send_email
        top = selected[0].title_tr if selected else "yeni haber yok"
        subject = f"🤖 AI Bülteni · {format_date_tr(today)} · {top}"
        if args.preview:
            subject = f"[Deneme] {subject}"
        send_email(subject, html_body, build_text_body(selected))
        log.info("E-posta gönderildi.")

    if args.preview:  # A trial run must not hide these articles from the next real digest
        return 0
    # Only remember articles once the digest is delivered, so a failed run doesn't lose news
    storage.mark_seen(candidates)
    storage.save_digest(today.isoformat(), selected)
    return 0


def notify_failure() -> None:
    """Bülten üretilemezse sessiz kalma: hatayı kısa bir e-postayla bildir."""
    import traceback
    try:
        from app.mailer import send_email
        detail = traceback.format_exc()[-1500:]
        send_email("⚠️ AI Bülteni bugün gönderilemedi",
                   f"<p>Bülten üretilirken hata oluştu. Yarınki çalışma otomatik denenecek.</p><pre>{detail}</pre>",
                   f"Bülten üretilirken hata oluştu.\n\n{detail}")
        log.info("Hata bildirimi e-postayla gönderildi.")
    except Exception:
        log.exception("Hata bildirimi de gönderilemedi")


def main() -> int:
    parser = argparse.ArgumentParser(description="AI & veri bilimi günlük haber bülteni")
    parser.add_argument("--no-email", action="store_true", help="E-posta gönderme, sadece HTML kaydet")
    parser.add_argument("--no-llm", action="store_true", help="Sadece kaynakları test et")
    parser.add_argument("--preview", action="store_true",
                        help="Deneme: daha önce gönderilenleri de dahil et, hiçbir şeyi 'gönderildi' diye kaydetme")
    parser.add_argument("--check-email", action="store_true", help="Sadece Gmail girişini test et")
    parser.add_argument("--lookback-hours", type=int, help="Kaç saat geriye bakılsın")
    args = parser.parse_args()

    (ROOT / "data").mkdir(exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)-7s %(message)s",
        datefmt="%H:%M:%S",
        handlers=[logging.StreamHandler(sys.stdout),
                  logging.FileHandler(ROOT / "data" / "run.log", encoding="utf-8")],
    )
    logging.getLogger("httpx").setLevel(logging.WARNING)
    logging.getLogger("google_genai").setLevel(logging.WARNING)
    try:
        if args.check_email:
            load_dotenv(ROOT / ".env")
            from app.mailer import check_login
            check_login()
            return 0
        return run(args)
    except Exception:
        log.exception("Çalışma başarısız oldu")
        notify_failure()
        return 1


if __name__ == "__main__":
    sys.exit(main())
