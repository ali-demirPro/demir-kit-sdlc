# Ajans Bot Kataloğu (`delivery/automations/`)

Bu klasördeki tüm şablonlar **varsayılan olarak kapalı** (`--disabled`) kurulur; yalnızca seçtikleriniz `--enable` ile aktif vardiyaya alınır. Her bot `precheck` ile korunur; bekleyen iş yoksa uyanmaz ve maliyet üretmez.

## 1. Rol Sorumluları (`rol-sorumlulari`)

| Bot | Rol | Model / Efor | Sorumluluk |
|---|---|---|---|
| `head-of-product` | Ürün Lideri (`Pilot`) | Antigravity · `neon` (`medium`) | Yeni talepleri süzer, eksik kapsamı netleştirir, insan onayı öncesi tek soruluk karar özeti hazırlar |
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

## Kurulum

```bash
python3 delivery/scripts/automations.py templates --json
python3 delivery/scripts/automations.py create --template head-of-product --apply --enable
```
