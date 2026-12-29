"""Gemini stage: ranks articles, merges same-story duplicates, writes Turkish summaries.

Two calls per run keep the output small and the free tier comfortable:
  1. rank   — category + importance + duplicate grouping for every candidate (short output)
  2. summarize — Turkish title and summary only for the articles that made the cut
"""

import logging
import os
import time
from typing import Literal

import httpx
from google import genai
from google.genai import errors, types
from pydantic import BaseModel

from app.models import Article

log = logging.getLogger(__name__)

REQUEST_TIMEOUT_S = 120    # tek bir Gemini isteğinin en uzun süresi
GENERATE_BUDGET_S = 480    # bir aşamanın (puanlama / özet) toplam deneme süresi

CATEGORIES = (
    "Yeni Modeller",
    "Şirketler ve Sektör",
    "Araştırma",
    "Araçlar ve Sürümler",
    "Veri Bilimi",
    "Politika ve Düzenleme",
    "Finans ve Fintek",
    "Genel Teknoloji",
    "Diğer",
)
Category = Literal[CATEGORIES]


class Ranking(BaseModel):
    id: int
    category: Category
    importance: int
    duplicate_of: int | None = None


class Summary(BaseModel):
    id: int
    title_tr: str
    summary_tr: str


RANK_PROMPT = """Sen bir yapay zeka ve veri bilimi haber editörüsün. Aşağıda son 24 saatte toplanan haberler var.
Her haber için:
- category: şu kategorilerden biri: {categories}
  Finans sektörüyle ilgili her haber (yapay zeka içerse bile bankacılık/fintek/piyasa haberiyse) "Finans ve Fintek";
  yapay zeka ya da veri bilimiyle ilgisi olmayan teknoloji haberleri "Genel Teknoloji" olsun.
- importance: 1-10 arası önem puanı. Okuyucu profili:
{interests}
  10 = sektörü değiştiren gelişme (ör. büyük şirketten yeni amiral gemisi model), 7-9 = önemli,
  4-6 = ilginç ama sıradan, 1-3 = alakasız, reklam, ya da yapay zeka/veri bilimiyle ilgisiz.
- duplicate_of: Bu haber listede daha önce geçen başka bir haberle AYNI olayı anlatıyorsa,
  o haberin id'si; aynı olayın en bilgilendirici kaynağını asıl haber olarak bırak. Değilse null.

Her id için tam olarak bir sonuç döndür.

HABERLER:
{articles}
"""

SUMMARY_PROMPT = """Aşağıdaki yapay zeka / veri bilimi haberlerini Türkçe özetle.
Her haber için:
- title_tr: Kısa, net, Türkçe başlık (tık tuzağı yok, en fazla ~12 kelime).
- summary_tr: 3 cümlelik (yaklaşık 55-70 kelime) Türkçe özet. Ne oldu, kim yaptı, neden önemli. Sadece verilen bilgiye dayan,
  bilgi uydurma; içerikte eksik ya da anlaşılmayan bir ayrıntıyı çevirmeye çalışma, atla.
  Haberin nerede paylaşıldığını (ör. "Hacker News'te paylaşıldı") haber gibi anlatma, olayın kendisini anlat. Teknik terimleri (fine-tuning, benchmark, open-weight gibi) gerektiğinde İngilizce bırak.
  Nesnel ve akıcı yaz; madde işareti kullanma.

HABERLER:
{articles}
"""


def _format_articles(articles: dict[int, Article]) -> str:
    return "\n\n".join(
        f"[id={i}] Kaynak: {a.source}\nBaşlık: {a.title}\nİçerik: {a.snippet or '-'}"
        for i, a in articles.items()
    )


class Summarizer:
    def __init__(self, model: str, interests: str, fallback_models: list[str] | None = None):
        api_key = os.environ.get("GEMINI_API_KEY")
        if not api_key:
            raise RuntimeError("GEMINI_API_KEY bulunamadı. .env dosyasına ekle.")
        # Her istek için zaman aşımı: yanıt gelmezse sonsuza kadar beklemesin
        self.client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=REQUEST_TIMEOUT_S * 1000))
        self.models = [model, *(fallback_models or [])]
        self.interests = interests

    def _generate(self, prompt: str, schema, retries: int = 8):
        """Gemini yoğunsa (503) ya da yanıt vermezse bekleyip tekrar dener, sırayla yedek modellere geçer."""
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_schema=schema,
            temperature=0.2,
        )
        deadline = time.monotonic() + GENERATE_BUDGET_S
        for attempt in range(retries):
            model = self.models[attempt % len(self.models)]
            try:
                response = self.client.models.generate_content(model=model, contents=prompt, config=config)
                if response.parsed is None:
                    raise ValueError("Gemini yanıtı JSON olarak çözülemedi")
                if attempt:
                    log.info("Gemini yanıt verdi (model: %s, deneme %d)", model, attempt + 1)
                return response.parsed
            except (errors.APIError, ValueError, httpx.TransportError) as exc:
                retryable = (isinstance(exc, (ValueError, httpx.TransportError))
                             or exc.code in (429, 500, 503, 504)
                             # Model kapatılmışsa (404) sıradaki yedek modele geç
                             or (exc.code == 404 and len(self.models) > 1))
                wait = min(15 * (attempt + 1), 90)
                if not retryable or attempt == retries - 1 or time.monotonic() + wait > deadline:
                    raise
                log.warning("Gemini hatası (%s: %s), %d sn sonra %s ile tekrar denenecek",
                            model, str(exc)[:120], wait, self.models[(attempt + 1) % len(self.models)])
                time.sleep(wait)

    def rank(self, articles: list[Article]) -> list[Article]:
        """Fills category and importance; drops articles that duplicate another one."""
        by_id = dict(enumerate(articles))
        prompt = RANK_PROMPT.format(
            categories=", ".join(CATEGORIES),
            interests=self.interests.strip(),
            articles=_format_articles(by_id),
        )
        rankings: list[Ranking] = self._generate(prompt, list[Ranking])

        duplicates = set()
        for r in rankings:
            article = by_id.get(r.id)
            if article is None:
                continue
            article.category = r.category
            article.importance = max(1, min(10, r.importance))
            if r.duplicate_of is not None and r.duplicate_of != r.id and r.duplicate_of in by_id:
                by_id[r.duplicate_of].related_sources.append(article.source)
                duplicates.add(r.id)

        ranked = [a for i, a in by_id.items() if i not in duplicates and a.category]
        missing = len(articles) - len(ranked) - len(duplicates)
        if missing:
            log.warning("%d haber için Gemini puan döndürmedi, atlandı", missing)
        log.info("%d aynı-olay tekrarı birleştirildi", len(duplicates))
        return ranked

    def summarize(self, articles: list[Article]) -> None:
        by_id = dict(enumerate(articles))
        summaries: list[Summary] = self._generate(
            SUMMARY_PROMPT.format(articles=_format_articles(by_id)), list[Summary]
        )
        for s in summaries:
            if s.id in by_id:
                by_id[s.id].title_tr = s.title_tr.strip()
                by_id[s.id].summary_tr = s.summary_tr.strip()
        for article in articles:  # Fallback so a missing summary never breaks the email
            article.title_tr = article.title_tr or article.title
