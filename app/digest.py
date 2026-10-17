"""Renders the email-friendly HTML digest (inline styles only, since email clients drop <style>)."""

from datetime import date
from html import escape

from app.models import Article
from app.summarizer import CATEGORIES

MONTHS_TR = ["Ocak", "Şubat", "Mart", "Nisan", "Mayıs", "Haziran",
             "Temmuz", "Ağustos", "Eylül", "Ekim", "Kasım", "Aralık"]
DAYS_TR = ["Pazartesi", "Salı", "Çarşamba", "Perşembe", "Cuma", "Cumartesi", "Pazar"]

CATEGORY_ICONS = {
    "Yeni Modeller": "🧠",
    "Şirketler ve Sektör": "🏢",
    "Araştırma": "📄",
    "Araçlar ve Sürümler": "🛠️",
    "Veri Bilimi": "📊",
    "Politika ve Düzenleme": "⚖️",
    "Finans ve Fintek": "💳",
    "Genel Teknoloji": "💻",
    "Diğer": "📌",
}

ACCENT = "#4f46e5"
TEXT = "#1f2937"
MUTED = "#6b7280"


WORDS_PER_MINUTE = 180


def reading_minutes(articles: list[Article]) -> int:
    words = sum(len(f"{a.title_tr} {a.summary_tr}".split()) for a in articles)
    return max(1, round(words / WORDS_PER_MINUTE))


def format_date_tr(day: date) -> str:
    return f"{day.day} {MONTHS_TR[day.month - 1]} {day.year}, {DAYS_TR[day.weekday()]}"


def _render_item(article: Article) -> str:
    sources = [article.source] + sorted(set(article.related_sources) - {article.source})
    source_line = escape(sources[0])
    if len(sources) > 1:
        source_line += f" · ayrıca: {escape(', '.join(sources[1:]))}"
    original = ""
    if article.title_tr.strip().lower() != article.title.strip().lower():
        original = (f'<div style="font-size:12px;color:{MUTED};margin-top:6px;font-style:italic">'
                    f'{escape(article.title)}</div>')
    return f"""
    <div style="padding:14px 0;border-bottom:1px solid #e5e7eb">
      <a href="{escape(article.url)}" style="font-size:16px;font-weight:600;color:{TEXT};text-decoration:none">{escape(article.title_tr)}</a>
      <div style="font-size:12px;color:{MUTED};margin:4px 0 8px">{source_line} · önem {article.importance}/10</div>
      <div style="font-size:14px;line-height:1.55;color:{TEXT}">{escape(article.summary_tr)}</div>
      {original}
    </div>"""


def _render_section(title: str, articles: list[Article]) -> str:
    items = "".join(_render_item(a) for a in articles)
    return f"""
    <h2 style="font-size:18px;color:{ACCENT};margin:28px 0 4px;padding-bottom:6px;border-bottom:2px solid {ACCENT}">{title}</h2>
    {items}"""


def render_digest(articles: list[Article], day: date, highlight_importance: int, stats: dict) -> str:
    highlights = [a for a in articles if a.importance >= highlight_importance]
    rest = [a for a in articles if a.importance < highlight_importance]

    sections = []
    if highlights:
        sections.append(_render_section("⭐ Günün Öne Çıkanları", highlights))
    for category in CATEGORIES:
        in_category = [a for a in rest if a.category == category]
        if in_category:
            sections.append(_render_section(f"{CATEGORY_ICONS[category]} {category}", in_category))
    if not articles:
        sections.append(f'<p style="color:{MUTED}">Bugün eşiği geçen yeni haber çıkmadı.</p>')

    failed = ""
    if stats.get("failed_sources"):
        failed = f"<br>Ulaşılamayan kaynaklar: {escape(', '.join(stats['failed_sources']))}"

    return f"""<!doctype html>
<html lang="tr"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>AI, Veri Bilimi & Finans Bülteni · {format_date_tr(day)}</title></head>
<body style="margin:0;padding:0;background:#f3f4f6;font-family:-apple-system,BlinkMacSystemFont,'Segoe UI',Roboto,Helvetica,Arial,sans-serif">
  <div style="max-width:680px;margin:0 auto;background:#ffffff;padding:28px 24px">
    <div style="font-size:12px;letter-spacing:1px;text-transform:uppercase;color:{MUTED}">Günlük Bülten</div>
    <h1 style="font-size:24px;color:{TEXT};margin:4px 0 2px">AI, Veri Bilimi & Finans</h1>
    <div style="font-size:14px;color:{MUTED}">{format_date_tr(day)} · {len(articles)} haber · ~{reading_minutes(articles)} dk okuma</div>
    {''.join(sections)}
    <div style="font-size:11px;color:{MUTED};margin-top:28px;line-height:1.5">
      {stats.get('collected', 0)} haber tarandı, {stats.get('candidates', 0)} tanesi değerlendirildi.
      Özetler Gemini ile otomatik üretilmiştir; ayrıntı için orijinal kaynağa bakın.{failed}
    </div>
  </div>
</body></html>"""
