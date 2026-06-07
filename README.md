# Finance Middleware — Dönem Sonu Ödevi

> Gerçek zamanlı log işleme ara katmanı: KVKK anonimleştirme, zenginleştirme, biçimlendirme ve performans filtreleme.

---

## Mimari Genel Bakış

```
┌─────────────────────────────────────────────────────────────────┐
│  Docker Network: middleware-project_default                     │
│                                                                 │
│  ┌───────────────┐   TCP:9000   ┌─────────────────────────┐    │
│  │   producer    │ ──────────►  │      middleware         │    │
│  │               │  JSON lines  │                         │    │
│  │ Simüle edilmiş│              │  Chain of Responsibility │    │
│  │ borsa logları │              │  ┌──────────────────┐   │    │
│  └───────────────┘              │  │ PerformanceFilter│   │    │
│                                 │  │ KVKKAnonymizer   │   │    │
│                                 │  │ LogEnricher      │   │    │
│                                 │  │ FormatHandler    │   │    │
│                                 │  └──────────────────┘   │    │
│                                 │                         │    │
│                                 │  HTTP:8080 /metrics     │    │
│                                 │             /dropped    │    │
│                                 └────────────┬────────────┘    │
│                                              │                 │
│                                    /output/  │                 │
│                               ┌─────────────▼──────────┐      │
│                               │  sysadmin.html          │      │
│                               │  cybersec.csv           │      │
│                               │  dev.json               │      │
│                               └────────────────────────┘      │
└─────────────────────────────────────────────────────────────────┘
```

---

## Kurulum ve Çalıştırma

### Gereksinimler
- Docker Engine 20+
- Docker Compose v2+

### Başlatma

```bash
# Projeyi klonla / dizine gir
cd veri_arakatman_projesi

# İki konteyneri derle ve başlat
docker compose up --build

# Arka planda çalıştır
docker compose up --build -d
```

### Çıktıları İzle

```bash
# Gerçek zamanlı log akışı
docker compose logs -f

# İşlenen logları gör
tail -f output/dev.json          # Geliştirici (JSON)
tail -f output/cybersec.csv      # Güvenlik (CSV)
tail -f output/sysadmin.html     # Sistem Yöneticisi (HTML)
```

### Metrikler

```bash
# Pipeline istatistikleri (TPS, drop rate, vb.)
curl http://localhost:8080/metrics

# Son düşürülen loglar (neden filtrelendiler)
curl http://localhost:8080/dropped
```

### Performans Testi

`docker-compose.yml` dosyasında `producer-perf` servisinin yorumunu kaldır:

```yaml
producer-perf:
  environment:
    BATCH_SIZE: "20"   # her tick'te 20 log
    DELAY_MS: "10"     # 10ms aralık → ~2000 TPS
```

```bash
docker compose up --build producer-perf
# Ardından metrikleri izle:
watch -n 1 'curl -s http://localhost:8080/metrics'
```

---

## Tasarım Kalıpları

### 1. Chain of Responsibility (Sorumluluk Zinciri)

**Nerede:** `middleware/patterns/chain.py`, pipeline akışı

**Amacı:** Her işlem adımı bağımsız bir `LogHandler` nesnesidir. Zincir:
```
PerformanceFilter → KVKKAnonymizer → LogEnricher → FormatHandler
```
Her halka logu işler veya `None` döndürerek zinciri keser (log düşürülür).
Yeni bir adım eklemek için sadece bir `LogHandler` alt sınıfı yazıp zincire eklenir; mevcut kod değişmez.

```python
perf.set_next(anon).set_next(enrich).set_next(fmt)
result = perf(log)   # None → düşürüldü
```

### 2. Strategy (Strateji)

**Nerede:** `middleware/patterns/strategy.py`, `FormatterContext`

**Amacı:** Biçimlendirme algoritmasını çalışma zamanında seçmek.
`FormatterContext.get("dev")` → `JSONFormatter`  
`FormatterContext.get("cybersec")` → `CSVFormatter`  
`FormatterContext.get("sysadmin")` → `HTMLFormatter`

Tüm formatter'lar aynı `format(log)` arayüzünü uygular. Yeni bir rol eklemek için sadece yeni bir `FormatterStrategy` alt sınıfı yazılır.

### 3. Observer (Gözlemci)

**Nerede:** `middleware/patterns/observer.py`, `EventBus`

**Amacı:** Pipeline, işlediği/düşürdüğü logları `EventBus` üzerinden yayınlar. İki observer dinler:
- `MetricsObserver`: TPS, drop rate, uptime gibi istatistikleri toplar → `/metrics`
- `DroppedLogObserver`: Son 500 düşürülen logu saklar → `/dropped`

Pipeline kodu observer'lardan habersizdir; tamamen ayrıştırılmıştır.

---

## Pipeline Detayları

### 1. Performans Filtresi (`PerformanceFilter`)
Şu logları **düşürür**:
- `DEBUG` ve `INFO` seviyeli loglar (downstream için değersiz)
- Docker/sistem gürültüsü: health check, GC pause, heartbeat, config reload

Drop nedeni `/dropped` endpoint'inde görülebilir.

### 2. KVKK Anonimleştirici (`KVKKAnonymizer`)
KVKK kapsamındaki hassas verileri maskeler:

| Alan | Örnek Ham | Sonuç |
|------|-----------|-------|
| TC Kimlik No | `34521876543` | `*******543` |
| Kredi Kartı | `4111-2345-6789-1234` | `****-****-****-1234` |
| IBAN | `TR340001001234567890123456` | `**************************3456` |
| E-posta | `ali.yilmaz45@gmail.com` | `a***@gmail.com` |
| Telefon | `05321234567` | `*******4567` |

Şehir, IP gibi genel veriler **maskelenmez**.

### 3. Log Zenginleştirici (`LogEnricher`)
Anahtar kelime tabanlı kurallarla log kategorizasyonu:

| Kategori | Anahtar Kelimeler |
|----------|-------------------|
| `ACCESS_ERROR` | ACCESS_ERROR, unauthorized, 401, 403 |
| `DATETIME_MISMATCH` | DATETIME_MISMATCH, timestamp differ |
| `TRANSFER` | TRANSFER_LOG, IBAN |
| `PAYMENT` | payment, card: |
| `TRANSACTION` | TXN-, txnId |
| `AUTHENTICATION` | login, session, auth |
| `SYSTEM_ERROR` | 500, 503, internal server |

Ayrıca ekler: `severity_score`, `sender_id`, `enriched_at`, `tags[]`

### 4. Biçim Dönüştürücü (`FormatHandler` + Strategy)

| Rol | Format | Dosya |
|-----|--------|-------|
| `dev` | JSON | `output/dev.json` |
| `cybersec` | CSV | `output/cybersec.csv` |
| `sysadmin` | HTML | `output/sysadmin.html` |

---

## Üretilen Log Senaryoları

Producer aşağıdaki senaryoları rastgele üretir:

1. **PII içeren transaction logu** — TC, kart, email, telefon → KVKK maskesi
2. **Erişim hatası** — `ACCESS_ERROR` → `security`, `audit-required` etiketleri
3. **Datetime uyumsuzluğu** — `DATETIME_MISMATCH` → `time-sync-issue` etiketi
4. **IBAN transferi** — `TRANSFER_LOG`, IBAN'lar → maskelenir
5. **Docker/sistem gürültüsü** — health check, GC → **düşürülür**
6. **Genel bilgi logu** — `INFO` → **düşürülür**

---

## Proje Dosya Yapısı

```
middleware-project/
├── .gitignore                 ← Python/Docker best practices
├── README.md                  ← Bu dosya (Türkçe dokümantasyon)
├── STRUCTURE.md               ← Detaylı yapı ve değişiklik geçmişi
├── docker-compose.yml         ← Docker Compose orchestration
│
├── middleware/                ← Ana processing layer
│   ├── Dockerfile             ← Python 3.11 slim image
│   ├── middleware.py          ← TCP server + HTTP endpoints + pipeline
│   ├── patterns/              ← Design patterns implementation
│   │   ├── __init__.py
│   │   ├── chain.py           ← Chain of Responsibility pattern
│   │   ├── strategy.py        ← Strategy pattern
│   │   └── observer.py        ← Observer pattern (EventBus, Metrics)
│   ├── filters/               ← Processing filters
│   │   ├── __init__.py
│   │   ├── performance.py     ← DEBUG/INFO/gürültü filtresi
│   │   └── anonymizer.py      ← KVKK anonimleştirici
│   ├── enrichers/             ← Log enrichment
│   │   ├── __init__.py
│   │   └── enricher.py        ← Sınıflandırma + etiketleme
│   └── formatters/            ← Output formatting
│       ├── __init__.py
│       └── format_handler.py  ← Strateji sarmalayıcı
│
├── producer/                  ← Test data generator
│   ├── Dockerfile             ← Python 3.11 slim image
│   └── producer.py            ← Gerçekçi borsa log simülasyonu
│
└── output/                    ← Volume mount (işlenmiş loglar)
    ├── .gitkeep               ← Boş klasör i çin git marker
    ├── dev.json               ← Geliştirici çıktısı (JSON)
    ├── cybersec.csv           ← Güvenlik ekibi (CSV)
    └── sysadmin.html          ← Sistem yöneticisi (HTML)
```

---

## Araç Kullanımı

Bu projede **Claude AI** kod üretimi için kullanılmıştır. Mimari tasarım, tasarım kalıplarının seçimi ve iş mantığı geliştiriciye aittir.

---
