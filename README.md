# Huawei LTE Router SMS to E-mail Sender

![Python](https://img.shields.io/badge/Python-3.10%2B-blue)
![License](https://img.shields.io/badge/License-MIT-green.svg)
![Status](https://img.shields.io/badge/status-active-success)
![Notifications](https://img.shields.io/badge/notify-Email%20%2B%20Telegram-informational)

這是一個用來監看華為 LTE 路由器簡訊收件匣的 Python 工具。程式會定期輪詢路由器中的最新簡訊，並將符合條件的內容轉寄到 Email，也可同步發送 Telegram 通知。

此專案適合用於：

- 接收門號驗證碼或設備告警通知
- 將路由器上的 SMS 集中轉送到信箱
- 透過 Telegram 快速收到簡訊內容提醒
- 長時間背景執行簡訊監控任務

## 功能特色

- 透過 `huawei_lte_api` 讀取華為 LTE 路由器收件匣簡訊
- 將最新未讀簡訊轉寄到一個或多個 Email 收件人
- 可選擇同步發送 Telegram 訊息通知
- 支援關鍵字略過，不轉寄指定內容的簡訊
- 每次輪詢前自動檢查收件匣容量，達門檻時刪除最舊簡訊
- 提供最新簡訊測試模式，可忽略已讀狀態反覆驗證通知流程
- 透過 `.env` 管理設定，部署與搬移較方便
- 支援 `zh_TW`、`zh_HK`、`zh_CN`、`en_US` 語系切換

## 專案結構

```text
.
├── check-sms.py          # 根目錄入口點
├── README.md
├── LICENSE
├── src/
│   ├── check_sms.py      # 主流程
│   ├── app_config.py     # 設定解析與驗證
│   ├── sms_flow.py       # 簡訊輪詢與通知流程
│   ├── sms_cleanup.py    # 收件匣清理
│   ├── smtp_auth.py      # SMTP 驗證
│   └── router_session.py # 路由器登出與連線清理
├── tests/                # 單元測試
├── docs/images/          # README 圖示資產
├── .env.example          # 設定範例
└── requirements.txt      # 相依套件
```

## 專案流程圖

![SMS polling flow](docs/images/sms-flow.svg)

## 通知示意圖

![Notification preview](docs/images/notification-preview.svg)

## 執行需求

- Python 3.10 以上
- 可連線的華為 LTE 路由器
- 路由器管理帳號與密碼
- 可用的 SMTP 伺服器
- 可選的 Telegram Bot Token 與 Chat ID

## 安裝方式

1. 複製專案

```bash
git clone https://github.com/husan42/huawei-router-sms-notifier.git
cd Huawei-LTE-Router-SMS-to-E-mail-Sender
```

2. 建立並啟用虛擬環境

```bash
python3 -m venv .venv
source .venv/bin/activate
```

3. 安裝相依套件

```bash
pip install -r requirements.txt
```

4. 建立設定檔

```bash
cp .env.example .env
```

## 設定說明

請依照你的環境修改 `.env`。

### 路由器設定

| 變數 | 說明 |
| --- | --- |
| `HUAWEI_ROUTER_IP_ADDRESS` | 路由器 IP，例如 `192.168.8.1` |
| `HUAWEI_ROUTER_ACCOUNT` | 路由器管理帳號 |
| `HUAWEI_ROUTER_PASSWORD` | 路由器管理密碼 |
| `ROUTER_TIMEOUT` | 路由器連線逾時秒數，預設 `10` |

### Email / SMTP 設定

| 變數 | 說明 |
| --- | --- |
| `SMTP_HOST` | SMTP 主機 |
| `SMTP_PORT` | SMTP 連接埠 |
| `SMTP_SECURITY` | `ssl`、`starttls` 或 `none` |
| `SMTP_USERNAME` | SMTP 登入帳號 |
| `SMTP_PASSWORD` | SMTP 登入密碼 |
| `SMTP_AUTH_MODE` | `auto`、`required` 或 `disabled` |
| `SMTP_AUTH_TIMEOUT` | SMTP 驗證逾時秒數 |
| `SMTP_TIMEOUT` | SMTP 操作逾時秒數 |
| `MAIL_SENDER` | 寄件者 Email |
| `MAIL_RECIPIENT` | 收件者清單，使用逗號分隔 |

### Telegram 設定

| 變數 | 說明 |
| --- | --- |
| `TELEGRAM_TOKEN` | Telegram Bot Token |
| `TELEGRAM_CHAT_ID` | 接收通知的 Chat ID |

若 `TELEGRAM_TOKEN` 或 `TELEGRAM_CHAT_ID` 留空，程式仍可正常執行，但不會送出 Telegram 通知。

### 輪詢與過濾設定

| 變數 | 說明 |
| --- | --- |
| `DELAY_SECOND` | 每次輪詢間隔秒數 |
| `MAX_SMS_INBOX` | 本機收件匣清理門檻，預設 `450`；若路由器回報的實際容量更小，會自動以實際容量為準 |
| `SKIP_KEYWORDS` | 要略過的關鍵字，使用逗號分隔 |
| `LOCALE` | 語系，例如 `zh_TW` |

### 測試模式

| 變數 | 說明 |
| --- | --- |
| `TEST_MODE_LATEST_SMS` | 設為 `true` 時，會直接處理最新一封簡訊，不論是否已讀，且不會將該簡訊標記為已讀 |

這個模式適合在沒有新簡訊時重複測試 Email 或 Telegram 通知流程。

## 使用方式

完成 `.env` 設定後，直接執行：

```bash
python check-sms.py
```

程式會持續輪詢，不會自動結束。

## 運作流程

每一輪輪詢大致如下：

1. 連線到華為 LTE 路由器
2. 檢查收件匣數量，必要時刪除最舊簡訊
3. 取得最新一封收件匣簡訊
4. 判斷是否已讀，或是否啟用測試模式
5. 檢查是否命中略過關鍵字
6. 發送 Email 通知
7. 若已設定 Telegram，額外發送 Telegram 訊息
8. 非測試模式下，將該簡訊標記為已讀
9. 登出路由器並等待下一次輪詢

## 測試

可使用內建單元測試驗證主要流程：

```bash
python -m unittest discover -s tests
```

## 注意事項

- `.env` 含有敏感資訊，不應提交到公開版本庫
- 若路由器帳密含有特殊字元，程式已自動進行 URL 編碼處理
- 清理門檻取「`MAX_SMS_INBOX`」與「路由器回報容量扣掉保留空間」兩者的較小值，避免簡訊儲存空間塞滿後收不到新簡訊
- 清理會優先刪除最舊的已讀簡訊；只有在儲存空間真的達到容量上限時，才會刪除最舊的未讀簡訊以恢復收訊
- 若路由器將簡訊存在 SIM 卡，SIM 儲存區也會一併納入清理
- 單次輪詢最多刪除 50 封，超量時會在後續輪詢繼續清理
- Telegram 通知採非阻塞設計，即使 Telegram 發送失敗，Email 流程仍會繼續
- 測試模式不會把簡訊標為已讀，正式使用時請確認已將 `TEST_MODE_LATEST_SMS=false`

## 相依套件

- `huawei-lte-api`
- `python-dotenv`
- `requests`

## 授權

本專案使用 `MIT License`。你可以自由使用、修改、散布與整合到其他專案中，但需保留原始授權聲明。

詳細內容請參考 `LICENSE`。
