# AI ChatBox

Terminal-style AI sohbet arayüzü. Birden fazla AI sağlayıcıyı destekler ve biri rate-limit'e ulaştığında otomatik olarak diğerine geçer.

**Desteklenen sağlayıcılar (öncelik sırasıyla):**

| Sağlayıcı   | Ücretsiz mi? | Notlar                            |
|-------------|:------------:|-----------------------------------|
| Ollama      | ✅ Ücretsiz  | Yerel, otomatik algılanır         |
| Groq        | ✅ Ücretsiz  | Hızlı, ücretsiz katman var        |
| OpenAI      | 💳 Ücretli   | GPT-4o-mini / Codex               |
| xAI Grok    | 💳 Ücretli   | grok-3-mini                       |
| Gemini      | ✅ Ücretsiz  | Ücretsiz katman mevcut            |
| Claude      | 💳 Ücretli   | claude-haiku                      |

## Kurulum

```bash
pip install -r requirements.txt
cp .env.example .env
# .env dosyasına API anahtarlarını ekle (Ollama varsa diğerleri isteğe bağlı)
python main.py
```

Tarayıcıda aç: **http://localhost:8000**

## Kısayollar

| Kısayol        | Eylem               |
|----------------|---------------------|
| `Enter`        | Mesaj gönder        |
| `Shift+Enter`  | Yeni satır          |
| `↑`            | Önceki mesaj        |
| `Ctrl+L`       | Sohbeti temizle     |

## Otomatik geçiş

Bir sağlayıcı rate-limit'e ulaştığında veya hata verdiğinde, sistem bir sonraki kullanılabilir sağlayıcıya otomatik geçer ve sohbet arayüzünde bildirim gösterir.
