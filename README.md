
# CarePath — 智慧異常路徑分析平台

AI-Powered Elderly Mobility Monitoring and Behavioral Anomaly Detection System

結合 GPS 定位、機器學習與大型語言模型，建立以長者日常活動為核心的智慧照護平台。

本專案透過分析長者的移動軌跡、生活習慣及歷史行為資料，建立個人化的正常行為模型，辨識潛在異常活動，並透過風險分級、照護通知與自然語言摘要，協助家屬掌握長者的日常生活狀況。

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![React](https://img.shields.io/badge/React-20232A?style=flat-square&logo=react)
![TypeScript](https://img.shields.io/badge/TypeScript-3178C6?style=flat-square&logo=typescript&logoColor=white)
![Flask](https://img.shields.io/badge/Flask-000000?style=flat-square&logo=flask)
![SQLite](https://img.shields.io/badge/SQLite-003B57?style=flat-square&logo=sqlite)
![Scikit-learn](https://img.shields.io/badge/Scikit--learn-F7931E?style=flat-square&logo=scikitlearn&logoColor=white)
![OpenAI](https://img.shields.io/badge/OpenAI-412991?style=flat-square&logo=openai)
![Leaflet](https://img.shields.io/badge/Leaflet-199900?style=flat-square&logo=leaflet&logoColor=white)

---

## 1. Project Background

隨著高齡化社會的發展，長者獨立生活、外出活動與居家照護的安全問題逐漸受到重視。

傳統 GPS 定位系統主要提供位置查詢與地理圍欄功能，然而單純取得位置資訊，並無法充分理解長者目前的活動是否符合其平常的生活習慣。

不同長者具有不同的活動範圍、外出時間及生活模式。若僅依賴固定距離或時間門檻，容易忽略個人差異，並產生不必要的異常通知。

因此，CarePath 希望透過機器學習與個人化行為分析，建立具有情境理解能力的智慧照護系統。

### Project Objectives

- 建立 GPS 定位接收與歷史軌跡查詢功能。
- 透過機器學習建立個人化正常行為模型。
- 解決新使用者缺乏歷史資料的冷啟動問題。
- 結合生活習慣、特殊行程及家屬回饋進行異常分析。
- 建立風險分級與照護通知機制。
- 利用 LLM 提供容易理解的生活習慣分析與照護摘要。

> CarePath 不只是知道長者目前在哪裡，而是理解目前的活動是否符合其日常生活習慣。

---

## 2. Technologies

| Category | Technology | Application |
|---|---|---|
| AI / ML | Python | AI 演算法與資料分析 |
| AI / ML | Scikit-learn | 模型訓練與驗證 |
| AI / ML | Gaussian Mixture Model | 正常行為建模與異常偵測 |
| AI / ML | NumPy / Pandas | 數值運算與特徵處理 |
| Generative AI | OpenAI API | 生活習慣訪談與照護摘要 |
| Generative AI | Prompt Engineering | 結構化輸出與語意分析 |
| Frontend | React | 家屬照護平台 |
| Frontend | TypeScript | 前端邏輯與型別管理 |
| Frontend | Vite | 前端開發與建置 |
| Frontend | Tailwind CSS | 使用者介面設計 |
| Backend | Flask | RESTful API 與業務邏輯 |
| Database | SQLite | 系統資料儲存與關聯管理 |
| Map | Leaflet / OpenStreetMap | 地圖與移動軌跡視覺化 |
| GPS | OwnTracks | 手機定位資料接收 |
| Security | HTTP Basic Auth / SHA-256 | GPS 裝置驗證與金鑰管理 |
| Development | Git / GitHub | 版本控制與專案管理 |

---

## 3. System Architecture

CarePath 採用前後端分離架構，將資料接收、行為分析、語意理解及照護資訊呈現拆分為不同模組。

### 3.1 Overall Architecture

```mermaid
flowchart TD
    subgraph Input["Data Input"]
        A["OwnTracks GPS"]
        B["Lifestyle Interview"]
        C["Family Feedback"]
        D["Scheduled Activities"]
    end

    subgraph Backend["Backend Service"]
        E["Flask REST API"]
        F["Authentication and Validation"]
    end

    G[("SQLite Database")]

    subgraph AI["Machine Learning"]
        H["Feature Engineering"]
        I["Population / Personal GMM"]
        J["Anomaly Classification"]
        K["Risk Assessment"]

        H --> I --> J --> K
    end

    subgraph LLM["Large Language Model"]
        L["Lifestyle Analysis"]
        M["Care Summary Generation"]
    end

    subgraph Frontend["React Web Application"]
        N["Location and Trajectory"]
        O["Behavior Analytics"]
        P["Risk Notifications"]
        Q["Care Summaries"]
    end

    A --> E
    B --> E
    C --> E
    D --> E

    E <--> F
    F <--> G

    G -.-> H
    K --> G

    G <--> L
    G <--> M

    E <--> N
    E <--> O
    E <--> P
    E <--> Q

    classDef input fill:#e0f2fe,stroke:#0284c7,color:#0c4a6e
    classDef backend fill:#e2e8f0,stroke:#64748b,color:#334155
    classDef database fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef ai fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef llm fill:#f3e8ff,stroke:#9333ea,color:#581c87
    classDef frontend fill:#dbeafe,stroke:#2563eb,color:#1e3a8a

    class A,B,C,D input
    class E,F backend
    class G database
    class H,I,J,K ai
    class L,M llm
    class N,O,P,Q frontend
```

虛線表示真實 GPS 資料至自動化行為分析的串接仍需完成。

### 3.2 Architecture Design

| Module | Responsibility |
|---|---|
| Data Input | GPS、生活習慣、行程及家屬回饋 |
| Backend | 身分驗證、資料處理及 API |
| Database | 定位、行為、模型及照護資訊 |
| Machine Learning | 異常偵測、分類與風險分析 |
| LLM | 生活習慣理解與自然語言摘要 |
| Frontend | 地圖、分析結果及照護資訊呈現 |

系統將機器學習與 LLM 的責任分開處理，避免直接由生成式 AI 決定長者的安全風險。

---

## 4. System Features

### 4.1 GPS Location Monitoring

透過 OwnTracks 接收手機 GPS 定位資料，提供最新位置、歷史軌跡及裝置狀態查詢。

主要功能包含：

- 最新定位與歷史軌跡。
- GPS 裝置綁定及身分驗證。
- 定位精度與時間處理。
- 重複定位資料判斷。
- 手機電量及最後回報時間。

GPS 接收 API：

`POST /api/gps/ingest`

目前已完成後端接收、資料儲存及前端顯示的模擬驗證，實際手機長期定位仍待測試。

### 4.2 Behavioral Anomaly Detection

根據長者歷史活動資料建立正常行為模型，辨識與日常生活模式存在明顯差異的活動。

分析結果結合異常情境分類及安全規則，提供不同程度的風險資訊。

### 4.3 Risk Notification and Context Awareness

系統設計將即時定位安全檢查與每日行為分析分為不同流程。

| Mechanism | Purpose |
|---|---|
| Real-Time Check | 定位事件與安全規則檢查 |
| Daily Analysis | 每日完整行為特徵分析 |
| Consecutive Anomaly | 持續異常活動的風險升級 |
| Scheduled Activities | 降低合理行程變更造成的誤報 |
| Family Feedback | 補充活動情境與修正判斷 |
| Notification Merge | 整合重複或相關通知 |

已登記的特殊行程可作為異常分析的參考，但不應無條件忽略重要安全事件。

### 4.4 Family Care Platform

家屬照護平台整合以下功能：

| Feature | Description |
|---|---|
| Dashboard | 長者照護資訊總覽 |
| Location History | 定位地圖與歷史軌跡 |
| Behavior Analytics | 行為分析與統計資訊 |
| Notifications | 異常活動與風險通知 |
| AI Interview | AI 生活習慣訪談 |
| Care Summary | 每日及每週照護摘要 |
| Known Places | 熟悉地點管理 |
| Scheduled Activities | 特殊行程登記 |
| Family Management | 家屬與長者照護關係管理 |
| Device Management | GPS 裝置管理 |

支援多位家屬照護同一位長者，以及單一家屬管理多位長者。

---

## 5. Machine Learning

### 5.1 Behavioral Features

系統將長者每日活動轉換為六項主要行為特徵，作為機器學習模型的分析依據。

| Feature | Description |
|---|---|
| Departure Time | 離家時間 |
| Total Distance | 總移動距離 |
| Maximum Stay Duration | 最長停留時間 |
| Route Deviation | 路線偏移程度 |
| Unfamiliar Locations | 陌生地點數量 |
| Outdoor Duration | 在外活動時間 |

每日活動可表示為六維特徵向量：

$$
\mathbf{x}_t = [x_1,x_2,x_3,x_4,x_5,x_6]
$$

透過多維度特徵分析，避免僅依賴單一距離或時間門檻判斷異常。

### 5.2 Gaussian Mixture Model

Gaussian Mixture Model（GMM）是一種機率式模型，透過多個高斯分布描述資料的整體分布。

相較於固定門檻，GMM 能夠描述同一位長者具有多種正常活動模式的情況，例如散步、採買、就醫及假日居家。

其機率密度函數為：

$$
p(\mathbf{x}) =
\sum_{k=1}^{K}
\pi_k
\mathcal{N}
(\mathbf{x}\mid\boldsymbol{\mu}_k,\boldsymbol{\Sigma}_k)
$$

| Parameter | Description |
|---|---|
| $\mathbf{x}$ | 行為特徵向量 |
| $K$ | 高斯分布數量 |
| $\pi_k$ | 混合權重 |
| $\boldsymbol{\mu}_k$ | 平均向量 |
| $\boldsymbol{\Sigma}_k$ | 共變異數矩陣 |

GMM 異常分數的基本概念可表示為：

$$
S(\mathbf{x})=-\log p(\mathbf{x})
$$

當活動資料在正常行為分布中的機率密度較低時，通常代表該活動與既有生活模式存在較大差異。

上述公式為 GMM 異常偵測原理，實際系統判斷亦結合模型結果、行為特徵與安全規則。

### 5.3 Cold Start Strategy

新加入系統的長者缺乏足夠的歷史活動資料，因此採用族群模型與個人模型相結合的冷啟動策略。

初始族群生活型態包含：

| Lifestyle Type | Characteristics |
|---|---|
| 規律散步型 | 具有固定散步時間及活動範圍 |
| 居家少外出型 | 多數時間在家，外出頻率較低 |
| 市場採買型 | 經常前往市場或商店採買 |
| 經常就醫型 | 具有較頻繁的醫療院所活動 |
| 社區活動型 | 經常參與社區或團體活動 |

生活型態僅作為初期行為分析參考，不代表使用者必須永久屬於某一固定類別。

### 5.4 Population and Personal Model

```mermaid
flowchart TD
    A["New Elder"] --> B["AI Lifestyle Interview"]
    B --> C{"Suitable Existing Type?"}

    C -->|Yes| D["Population Model"]
    C -->|No| E["New Type Candidate"]
    E --> F["Observation and Review"]

    D --> G["Collect Daily Behavior"]
    F --> G

    G --> H{"20 Valid Normal Days?"}

    H -->|No| I["Cold Start or Observation"]
    I --> G

    H -->|Yes| J["Train Personal GMM"]
    J --> K["Personalized Anomaly Detection"]
    K --> L["Risk Assessment"]
    L --> M["Notification and Feedback"]
    M --> N["Evaluate Model Update"]
    N --> K

    classDef population fill:#dbeafe,stroke:#2563eb,color:#1e3a8a
    classDef personal fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef observation fill:#fef3c7,stroke:#d97706,color:#78350f

    class D,I population
    class J,K,N personal
    class E,F observation
```

目前個人模型的訓練門檻設定為至少 **20 個不同日期的有效正常行為樣本**。

資料不足時，使用適合的族群模型作為參考；若缺乏可信的族群參考，則應採取觀察與資料累積策略。

新型態的觀察狀態與自動化模型切換仍需完成正式整合。

### 5.5 Anomaly Classification

| Module | Purpose |
|---|---|
| Population GMM | 新使用者的初期行為參考 |
| Personal GMM | 個人化正常行為建模 |
| Anomaly Classifier | 異常活動情境分類 |
| Risk Rules | 風險分級與通知判斷 |

模型訓練完成後儲存於 `models/`，供後續分析及模型版本管理使用。

---

## 6. Large Language Model Integration

### 6.1 AI Lifestyle Interview

透過 OpenAI API 進行自然語言訪談，了解長者的日常活動、固定行程及生活習慣。

訪談內容包含外出時間、經常前往的地點、運動、採買、就醫、工作及假日活動等資訊。

LLM 根據訪談內容產生結構化分析結果，經過後端驗證後儲存至資料庫。

### 6.2 Dynamic Lifestyle Type Discovery

既有生活型態無法涵蓋所有使用者的生活模式，因此系統允許 LLM 提出新的生活型態候選。

例如，具有固定工作與通勤習慣的使用者，不應被強制歸類為散步型或經常就醫型。

```mermaid
flowchart TD
    A["Lifestyle Conversation"] --> B["Prompt Engineering"]
    B --> C["OpenAI API"]
    C --> D["Structured JSON Output"]
    D --> E["Backend Validation"]

    E --> F{"Existing Type Matches?"}

    F -->|Yes| G["Existing Lifestyle Profile"]
    F -->|No| H["New Type Candidate"]

    H --> I["Candidate Review"]

    G --> J[("Database")]
    I --> J

    J --> K["Family Lifestyle Summary"]

    classDef llm fill:#f3e8ff,stroke:#9333ea,color:#581c87
    classDef existing fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef candidate fill:#fef3c7,stroke:#d97706,color:#78350f

    class B,C,D llm
    class G existing
    class H,I candidate
```

新型態審查目前至少需要三位不同使用者的有效候選資料，作為進一步評估的基本條件之一。

此條件不代表三位使用者的資料已足以建立可靠的族群模型。

### 6.3 Daily and Weekly Care Summary

LLM 根據結構化行為分析、風險結果及活動紀錄，生成容易理解的照護摘要。

摘要主要包含：

- 每日活動概況與異常原因。
- 一週生活規律與活動變化。
- 值得家屬持續觀察的事項。

### 6.4 Responsibility Separation

| Machine Learning | Large Language Model |
|---|---|
| 行為特徵分析 | 自然語言理解 |
| 正常行為分布建模 | 生活習慣訪談 |
| 異常偵測與分類 | 生活型態辨識 |
| 提供風險判斷依據 | 新型態候選建議 |
| 結合安全規則進行分析 | 每日及每週照護摘要 |

LLM 不直接決定最終安全風險，也不應自行建立缺乏統計資料支持的正常活動範圍。

---

## 7. Database Design

本專案使用 SQLite 建立關聯式資料庫，整合長者、家屬、GPS 裝置、行為分析、模型及照護資訊。

### 7.1 Entity Relationship Diagram

```mermaid
erDiagram
    FAMILY ||--o{ CARE_RELATIONSHIP : manages
    ELDER ||--o{ CARE_RELATIONSHIP : receives

    ELDER ||--o{ GPS_DEVICE : binds
    ELDER ||--o{ LOCATION_RECORD : generates
    ELDER ||--o{ BEHAVIOR_RECORD : produces

    ELDER ||--o{ LIFESTYLE_PROFILE : has
    ELDER ||--o{ NEW_TYPE_CANDIDATE : proposes
    ELDER ||--o{ MODEL_REGISTRY : owns

    ELDER ||--o{ ANALYSIS_RESULT : receives
    ELDER ||--o{ SCHEDULED_ACTIVITY : registers
    ELDER ||--o{ CARE_SUMMARY : has

    ANALYSIS_RESULT ||--o{ NOTIFICATION : generates
    FAMILY ||--o{ NOTIFICATION : receives
    FAMILY ||--o{ FAMILY_FEEDBACK : submits
    NOTIFICATION ||--o{ FAMILY_FEEDBACK : receives
```

上述為主要資料實體的概念性關聯圖，實際資料表名稱與欄位以 Database Schema 為準。

### 7.2 Design Principles

| Principle | Description |
|---|---|
| UUIDv7 | 資料唯一識別與關聯管理 |
| Referential Integrity | 外鍵與資料完整性 |
| Data Validation | 欄位限制與 CHECK 約束 |
| Indexing | 改善常用資料查詢效率 |
| Many-to-Many Relationship | 多長者與多家屬照護關係 |
| Model Versioning | 模型版本與訓練紀錄 |
| Notification Isolation | 依通知接收者管理狀態 |
| Database Migration | 資料庫結構版本管理 |
| Data Retention | 原始 GPS 資料保存期限規劃 |

### 7.3 Database Documentation

- [Database Schema](database_design/schema.sql)
- [Database Specification](database_design/schema_spec.md)
- [Database Migrations](database_design/migrations/)

正式使用者資料庫、真實定位紀錄及個人資料不包含於 Git Repository。

GPS 裝置金鑰以雜湊形式儲存，正式部署需搭配 HTTPS 與適當的資料存取權限。

---

## 8. Experiments and Results

### 8.1 Experimental Dataset

研究初期使用合成行為資料建立可重複的實驗環境，模擬不同生活型態、正常活動及異常情境，驗證模型的行為分析能力。

### 8.2 Model Performance

| Metric | Result |
|---|---:|
| Simulated Elder Profiles | 5 |
| Training Records | 600 |
| Independent Validation Records | 120 |
| Validation Accuracy | 90% |
| Anomaly Recall | 100% |
| Historical Backtesting Accuracy | 95.83% |

以上為既有合成資料實驗紀錄，並非真實長者場域的驗證結果。

歷史回測與獨立驗證具有不同資料條件，不應直接視為相同的模型效能指標。

### 8.3 Experiment Overview

| Experiment | Research Focus |
|---|---|
| Population Model | 新使用者冷啟動行為參考 |
| Personal GMM | 個人化正常行為分布 |
| Cold Start Days | 不同正常資料天數對模型的影響 |
| LLM Cold Start Prior | 生活習慣資訊與冷啟動策略 |
| Shrinkage Switchover | 族群模型與個人模型切換 |
| Anomaly Classification | 不同異常情境辨識 |
| Reschedule Sensitivity | 特殊行程與異常判斷門檻 |
| Notification Scenarios | 風險分級、通知及家屬回饋 |
| LLM Care Summary | 摘要生成與內容安全性 |
| GPS Integration | 裝置驗證、定位接收及資料處理 |

### 8.4 GPS Integration Tests

| Test Category | Result |
|---|---:|
| Backend GPS Tests | 53 passed |
| Simulated End-to-End Tests | 23 passed |

GPS 測試主要驗證裝置身分認證、資料格式、重複資料處理、定位儲存及查詢流程。

### 8.5 Experiment Outputs

- [Training Log](train_real.log)
- [Training Results](data/results/training_results_v2.csv)
- [Validation Results](data/results/validation_results.csv)
- [Anomaly Classification Results](data/results/anomaly_classifier_validation.csv)

### 8.6 Experiment Analysis

目前實驗顯示，多維度行為特徵與個人化模型具有辨識模擬異常活動的可行性。

然而，實際模型效能仍可能受到 GPS 定位誤差、資料缺失、生活習慣變動及正常樣本數量影響，因此仍需進行真實活動資料的長期驗證。

---

## 9. Installation and Setup

### 9.1 Project Structure

```text
CarePath/
├── data/
│   └── results/           # 模型訓練與實驗成果
├── database_design/       # 資料庫 Schema 與 Migration
├── model/                 # AI 模型、LLM 與分析邏輯
├── models/                # 訓練完成的模型
├── prompts/               # LLM Prompt
├── scripts/               # 資料產生與輔助工具
├── web/
│   ├── backend/           # Flask REST API
│   ├── frontend/          # React + TypeScript
│   └── requirements-web.txt
├── requirements.txt
├── train_real.log
├── PRIVACY_POLICY_DRAFT.md
└── README.md
```

### 9.2 Prerequisites

- Python
- Node.js / npm
- Git
- OpenAI API Key（LLM 功能使用）

### 9.3 Clone Repository

```bash
git clone https://github.com/DorisYin329/cares_elder.git
cd cares_elder
```

### 9.4 Install Python Dependencies

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1

python -m pip install -r requirements.txt
python -m pip install -r web/requirements-web.txt
```

### 9.5 Database Preparation

資料庫建立與初始化相關程式位於：

`database_design/`

由於正式資料庫及部分初始化資料未包含於 Repository，啟動前需準備符合 Schema 的開發資料庫與必要的初始化資料。

全新環境的完整初始化流程仍需進一步驗證。

### 9.6 OpenAI API Configuration

於 PowerShell 設定目前工作階段的 API Key：

```powershell
$secret = Read-Host "Enter OpenAI API Key" -AsSecureString

$env:OPENAI_API_KEY = `
    [System.Net.NetworkCredential]::new("", $secret).Password
```

請勿將實際 API Key 寫入原始碼或上傳至 GitHub。

### 9.7 Start Backend

完成資料庫與環境設定後，於專案根目錄執行：

```powershell
.\web\start_backend_real.bat
```

Backend: `http://localhost:5000`

### 9.8 Start Frontend

開啟另一個 PowerShell 視窗：

```powershell
cd web/frontend
npm.cmd ci
npm.cmd run dev
```

Frontend: `http://localhost:5173`

目前啟動方式主要供開發與測試使用，正式部署需另外設定 HTTPS、網路權限及後端服務環境。

---

## 10. Development Status and Future Work

### 10.1 Development Status

| Module | Status |
|---|---|
| Population and Personal GMM | Implemented |
| Anomaly Classification | Implemented |
| Cold Start Strategy | Under Validation |
| AI Lifestyle Interview | Implemented |
| Dynamic Lifestyle Type Discovery | Under Validation |
| Family and Elder Management | Implemented |
| Daily and Weekly Care Summary | Implemented |
| Risk Notification Logic | Simulated Testing |
| GPS Ingestion and Device Management | Implemented |
| GPS Location and History | Implemented |
| Physical Smartphone Integration | Pending Validation |
| Real GPS Feature Extraction | In Progress |
| Automated GPS-to-AI Pipeline | In Progress |
| Production Deployment | Planned |
| Real-World Validation | Planned |

Implemented 表示已有相關程式實作，不代表已完成正式部署或真實場域驗證。

### 10.2 Limitations and Future Work

- 完成實際手機 GPS 定位與長時間回報測試。
- 建立真實 GPS 資料品質判斷與活動切分流程。
- 完成六項行為特徵的自動萃取。
- 整合 GPS、GMM 與自動化風險通知。
- 累積真實正常行為資料並驗證個人模型。
- 完善新生活型態審查與族群模型更新機制。
- 建立系統管理後台與正式部署環境。
- 持續改善資訊安全與個人資料保護。

CarePath 為輔助照護與異常活動觀察工具，不應取代醫療診斷、人工照護或緊急救援服務。

---

## References

- [Scikit-learn — Gaussian Mixture Models](https://scikit-learn.org/stable/modules/mixture.html)
- [OpenAI API Documentation](https://platform.openai.com/docs)
- [OwnTracks Documentation](https://owntracks.org/booklet/)
- [React](https://react.dev/)
- [Flask](https://flask.palletsprojects.com/)
- [SQLite](https://www.sqlite.org/)
- [Leaflet](https://leafletjs.com/)
- [OpenStreetMap](https://www.openstreetmap.org/)

---

## Privacy

[Privacy Policy Draft](PRIVACY_POLICY_DRAFT.md)

---

**CarePath — Intelligent Elderly Care through Personalized Behavioral Analysis**

Transforming location data into meaningful behavioral insights.
