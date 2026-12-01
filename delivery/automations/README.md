# Ajans Bot Kataloğu (`delivery/automations/`)

Bu klasördeki tüm şablonlar **varsayılan olarak kapalı** (`--disabled`) kurulur; yalnızca seçtikleriniz `--enable` ile aktif vardiyaya alınır. Her bot `precheck` ile korunur; bekleyen iş yoksa uyanmaz ve maliyet üretmez.

## 1. Rol Sorumluları (`rol-sorumlulari`)

| Bot | Rol | Model / Efor | Sorumluluk |
|---|---|---|---|
| `head-of-product` | Ürün Lideri (`Pilot`) | Cursor · `grok-4.7` (`medium`) | Yeni talepleri süzer, eksik kapsamı netleştirir, insan onayı öncesi tek soruluk karar özeti hazırlar |
| `architect-watch` | Mimar | Antigravity · `neon` (`high`) | Mimari sınırları ve maliyet/katman kurallarını korur, uyumsuzlukları raporlar |
| `design-watch` | Tasarım Lideri (`Design Lead`) | Cursor · `composer-2.5` (`medium`) | UI/UX ve tasarım sistemi tutarlılığını kontrol edip görsel inceleme özetleri hazırlar |
| `marketing-watch` | Pazarlama (`Growth Marketer`) | Cursor · `grok-4.7` (`medium`) | Mağaza, landing ve fiyatlama işlerinin konumlandırma ve büyüme hedefleriyle uyumunu denetler |

## 2. Hat Bakımı (`hat-bakimi`)

| Bot | Rol | Sorumluluk |
|---|---|---|
| `stale-lease` | Hat Operatörü | Takılı kalan işleri kuyruğa geri bırakır |
| `approval-sweep` | Hat Operatörü | Süresi dolan düşük/orta riskli onaylarda vekâlet akışını işletir |
| `pr-queue` | Sürüm Operatörü | Açık teslimat kuyruğundaki kırmızı kontrolleri ve bekleyen kararları toplar |
| `worktree-hygiene` | Hat Operatörü | Kapanmış projelerin artık çalışma alanlarını temizler |

## 3. Kalite ve Sağlık (`kalite-ve-saglik`)

| Bot | Rol | Sorumluluk |
|---|---|---|
| `weekly-doctor` | Kalite Denetçisi | Sözleşme, şema ve proje kurallarının bozulmadığını haftalık doğrular |
| `fleet-learnings` | Öğrenim Küratörü | Projelerden çıkan dersleri toplayıp ortak kurallara taslak öneri olarak taşır |

## 4. Maliyet ve Yönetim Özeti (`maliyet-ve-verimlilik` · `yonetim-ozeti`)

| Bot | Rol | Sorumluluk |
|---|---|---|
| `weekly-audit` | Maliyet Denetçisi | Tüm projelerde harcanan zamanı, maliyeti ve asılı oturumları raporlar |
| `weekly-report` | Ürün Lideri | Açık projelerin teslimat hızını, engellerini ve maliyetini haftalık özetler |

## Pilot: sohbet vs derin düşünme

Pilot senin en çok konuşacağın kapı; **Neon güçlü ama kota/limit yakan model**. Kurgu iki katmanlıdır:

| Katman | Ne zaman | Model | Neden |
|--------|----------|-------|--------|
| **Günlük Pilot** | Fikir, öncelik, portföy, kısa beyin fırtınası, rutin triage | **Grok 4.7** (Cursor) veya Pilot sohbetinin varsayılanı aynı | Abonelik havuzu; uzun sohbete dayanır |
| **Derin Pilot** | Çoklu proje trade-off, zor KEEP/DEFER/CUT, “şimdi gerçekten düşün” | **Neon** (Antigravity), `high` effort | Kota; yalnızca bilinçli tetiklenir |

**Orca’da Pilot botunun kendisi** (Home sohbeti): varsayılan ajanı **Cursor + Grok 4.7** yap; böylece senin kafa patlatma trafiği Antigravity kotasından düşmez. Zamanlanmış `head-of-product` ve `weekly-report` görevleri de şablonda Grok’a bağlıdır — Pilot adına arka planda uyanınca Neon harcamaz.

**Neon’u nerede bırakıyoruz?** Yalnızca seyrek ve pahalı iş: `architect-watch` (mimari uyarı, `precheck` ile nadir). İstersen Pilot sohbetinde tek cümleyle Neon’a geçişi manuel iste (“bunu Neon ile derin özetle”); ayrı şablon eklemeden kota kontrolü sende kalır.

`kit.config.yaml` içinde `orca.inherit_session_model: true` — Pilot’u ucuz modelde tutarsan üretim işçileri de gereksiz Neon’a çekilmez.

## Kurulum

```bash
python3 delivery/scripts/automations.py templates --json
python3 delivery/scripts/automations.py create --template head-of-product --apply --enable
```
