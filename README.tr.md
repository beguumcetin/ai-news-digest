[English](README.md) | Türkçe
# AI & Veri Bilimi Haber Bülteni

Her sabah yapay zeka, yazılım ve veri bilimi haberlerini toplayan, Gemini ile Türkçe özetleyip
önem sırasına koyan ve e-posta ile gönderen kişisel haber ajanı.

```
Kaynaklar (RSS + API) → Tekrar ayıklama → Gemini: puanla + aynı olayları birleştir → Gemini: Türkçe özet → HTML e-posta
```

## Kaynaklar
- **Şirketler:** OpenAI (+ Developers), Anthropic (News, Research, Engineering, Claude blog), Google DeepMind,
  Google AI, Meta AI, xAI, Mistral, Cohere, Perplexity, NVIDIA, Microsoft Research, Hugging Face
  (X/Twitter ücretsiz okunamadığı için şirketlerin X'te duyurduğu lansmanlar kendi duyuru sayfalarından alınıyor)
- **Haber:** TechCrunch AI, The Verge AI, VentureBeat AI, MIT Technology Review, Webrazzi
- **Veri bilimi:** Towards Data Science, KDnuggets, Simon Willison
- **Topluluk:** Hacker News (100+ puan, AI ile ilgili), r/MachineLearning
- **Araştırma ve modeller:** Hugging Face Daily Papers, Hugging Face trend olan yeni modeller
- **Sürümler:** pandas, scikit-learn, PyTorch, Polars, NumPy, transformers, Ollama, LangChain, matplotlib, Streamlit

Kaynak eklemek, çıkarmak ya da ilgi profilini değiştirmek için: `config/sources.yaml`

## Kurulum (bulutta, Mac kapalıyken de çalışır)
Bülten **GitHub Actions** üzerinde her sabah çalışır (`.github/workflows/daily-digest.yml`):
04:30 UTC'de (07:30 TR) tetiklenir, GitHub'ın olağan gecikmesiyle e-posta ~08:00 civarı gelir.

1. Bu depoyu fork'la ya da kendi depona yükle. Anahtarların GitHub Secrets'ta gizli kalır; gönderilen haberlerin listesini (`data/news.db`) depoyu görebilen herkes görür.
2. Depo → Settings → Secrets and variables → Actions → şu gizli değişkenleri ekle:
   `GEMINI_API_KEY`, `SMTP_USER`, `SMTP_PASSWORD`, (isteğe bağlı) `MAIL_TO`
3. Actions sekmesi → "Günlük AI Bülteni" → **Run workflow** ile hemen bir test çalıştır.

Her çalışmadan sonra gönderilen haberler `data/news.db` dosyasına kaydedilip depoya geri yazılır,
böylece aynı haber ertesi gün tekrar gelmez. Üretilen HTML, Actions sayfasında 14 gün saklanır.

## Yerelde deneme
```bash
cp .env.example .env   # ve doldur
.venv/bin/python main.py --no-llm     # sadece kaynakları dener
.venv/bin/python main.py --no-email   # bülteni üretir, output/ klasörüne kaydeder
.venv/bin/python main.py              # her şey + e-posta
```
(`com.begumcetin.ai-news-digest.plist` ve `run_digest.sh`, bulut yerine Mac'te çalıştırmak istersen yedek seçenek.)

## Dosyalar
| Yol | İçerik |
|---|---|
| `app/fetchers.py` | RSS, Hacker News, Hugging Face, GitHub toplayıcıları |
| `app/dedupe.py` | URL ve başlık benzerliğiyle tekrar ayıklama |
| `app/summarizer.py` | Gemini: puanlama, aynı olay birleştirme, Türkçe özet |
| `app/digest.py` | E-posta HTML şablonu |
| `app/mailer.py` | Gmail SMTP gönderimi |
| `app/storage.py` | SQLite: gönderilmiş haberler + bülten arşivi (`data/news.db`) |
| `data/run.log` | Çalışma kayıtları |

## İletişim

Begüm Çetin · begumcetin22@gmail.com · [GitHub](https://github.com/beguumcetin)
