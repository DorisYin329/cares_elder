
# CarePath — 智慧異常路徑分析平台

AI-Powered Elderly Mobility Monitoring and Behavioral Anomaly Detection System

結合 GPS 定位、機器學習、個人化行為建模與大型語言模型，建立以長者日常活動為核心的智慧照護平台。

本專案透過分析長者的移動軌跡、生活習慣及歷史行為資料，建立個人化的正常行為基準，辨識可能的異常活動，並透過風險分級、照護通知及自然語言摘要，協助家屬掌握長者的日常生活狀況。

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

傳統 GPS 定位系統主要提供即時位置查詢及地理圍欄功能，然而單純取得位置資訊，並無法充分理解長者目前的活動是否符合其平常的生活習慣。

例如：

- 長者今日外出時間明顯超過平常。
- 長時間停留於非經常活動的地點。
- 移動距離與日常活動範圍存在明顯差異。
- 前往陌生地點或偏離平常的移動路線。
- 因就醫、家庭聚會或旅遊而產生合理的行程變動。

若僅依賴固定距離或時間門檻，容易忽略不同長者之間的生活差異，亦可能產生大量不必要的異常通知。

因此，本專案希望透過機器學習建立個人化行為模型，結合生活習慣、活動情境及家屬回饋，使異常判斷不再只依賴固定規則，而能逐步適應不同使用者的生活模式。

CarePath 的核心概念為：

> 不只是知道長者目前在哪裡，而是理解目前的活動是否符合其日常生活習慣。

---

## 2. Project Objectives

本專案主要研究與開發目標如下：

| Objective | Description |
|---|---|
| Mobility Monitoring | 建立 GPS 定位接收與歷史軌跡查詢功能 |
| Behavioral Modeling | 透過歷史活動資料建立個人化行為模型 |
| Anomaly Detection | 辨識偏離正常生活模式的異常活動 |
| Cold Start | 解決新使用者缺乏歷史資料的問題 |
| Context Awareness | 結合生活習慣、預定行程與活動情境 |
| Risk Assessment | 建立異常風險分級與通知機制 |
| Explainable Care | 提供容易理解的異常原因與照護摘要 |
| Adaptive Learning | 透過歷史資料及家屬回饋改善後續分析 |
| Family Care Platform | 建立整合定位、通知與照護資訊的網頁平台 |

本系統定位為輔助照護與異常活動觀察工具，而非醫療診斷系統或緊急救援服務。

---

## 3. Technologies

### 3.1 Artificial Intelligence and Data Processing

| Technology | Application |
|---|---|
| Python | AI 演算法、資料處理及後端開發 |
| NumPy | 數值運算與特徵處理 |
| Pandas | 行為資料整理、分析與統計 |
| Scikit-learn | 機器學習模型訓練與驗證 |
| Gaussian Mixture Model | 正常行為分布建模與異常偵測 |
| Population Model | 新使用者冷啟動分析 |
| Personal Model | 個人化行為分布建模 |
| Anomaly Classifier | 異常情境分類 |
| Feature Engineering | GPS 與日常活動特徵萃取 |
| OpenAI API | 生活習慣訪談與自然語言摘要 |
| Prompt Engineering | LLM 輸出格式與分析規則控制 |

### 3.2 Frontend Development

| Technology | Application |
|---|---|
| React | 家屬照護平台開發 |
| TypeScript | 型別安全與前端邏輯 |
| Vite | 前端開發及建置工具 |
| Tailwind CSS | 響應式介面與樣式設計 |
| React Context | 登入狀態與長者選擇管理 |
| Leaflet | GPS 地圖與歷史軌跡呈現 |
| OpenStreetMap | 地理圖資與地圖底圖 |

### 3.3 Backend and Database

| Technology | Application |
|---|---|
| Flask | RESTful API 開發 |
| SQLite | 長者、定位、分析及照護資料儲存 |
| SQL | 資料查詢、關聯及統計 |
| REST API | 前後端資料交換 |
| JSON | API 與 LLM 結構化資料交換 |
| Database Migration | 資料庫版本管理與結構更新 |
| UUID | 系統資料識別與關聯管理 |

### 3.4 GPS and Development Tools

| Technology | Application |
|---|---|
| OwnTracks | 手機 GPS 定位資料來源 |
| HTTP | 定位資料與後端 API 傳輸 |
| HTTP Basic Authentication | GPS 裝置身分驗證 |
| SHA-256 | GPS 裝置金鑰雜湊儲存 |
| Git | 程式版本控制 |
| GitHub | 專案原始碼與技術文件管理 |
| PowerShell | Windows 開發環境與系統啟動 |

---

## 4. System Architecture

CarePath 採用前後端分離架構，將 GPS 資料接收、資料庫管理、機器學習分析、LLM 語意處理與家屬照護介面分為不同模組。

### 4.1 Overall Architecture

```mermaid
flowchart TD
    subgraph Input["Data Input Layer"]
        A["Elder Smartphone"]
        B["OwnTracks GPS"]
        C["Lifestyle Interview"]
        D["Family Feedback"]
        E["Scheduled Activities"]
        A --> B
    end

    subgraph Backend["Backend Service Layer"]
        F["Flask REST API"]
        G["Authentication"]
        H["GPS Ingestion"]
        I["Data Validation"]
        J["Care Management"]
        F --> G
        F --> H
        F --> J
        H --> I
    end

    subgraph Storage["Database Layer"]
        K[("SQLite Database")]
        L["GPS Records"]
        M["Elder Profiles"]
        N["Behavior Records"]
        O["Notifications and Feedback"]
        K --- L
        K --- M
        K --- N
        K --- O
    end

    subgraph AI["AI Analysis Layer"]
        P["Feature Engineering"]
        Q["Population GMM"]
        R["Personal GMM"]
        S["Anomaly Classifier"]
        T["Risk Assessment"]
        P --> Q
        P --> R
        Q --> S
        R --> S
        S --> T
    end

    subgraph LLM["LLM Service Layer"]
        U["Lifestyle Analysis"]
        V["Lifestyle Type Identification"]
        W["Natural Language Summary"]
        U --> V
    end

    subgraph Frontend["Frontend Application"]
        X["React and TypeScript"]
        Y["Location Dashboard"]
        Z["Risk Notifications"]
        AA["Care Summary"]
        AB["Family Management"]
        X --> Y
        X --> Z
        X --> AA
        X --> AB
    end

    B --> F
    C --> F
    D --> F
    E --> F

    I --> K
    J --> K

    K -.-> P
    K --> U
    V --> K
    T --> K
    K --> W
    W --> K

    K <--> F
    F <--> X
```

實線表示主要資料交換與功能關聯；GPS 資料至自動化行為分析的完整串接仍在開發與驗證中，因此以虛線表示。

### 4.2 Layer Responsibilities

| Layer | Responsibility |
|---|---|
| Data Input | 接收 GPS、生活習慣、行程與家屬回饋 |
| Backend Service | API、帳號驗證、資料處理及商業邏輯 |
| Database | 儲存定位、行為、模型、通知與照護資訊 |
| AI Analysis | 行為特徵分析、異常偵測及風險判斷 |
| LLM Service | 生活習慣理解與自然語言摘要 |
| Frontend | 資訊視覺化與家屬照護操作 |

系統將數值分析與自然語言分析分開處理。

GMM 與風險規則負責異常行為分析，LLM 則負責生活習慣理解及照護資訊的文字表達，避免直接由生成式 AI 決定安全風險。

---

## 5. System Features

### 5.1 Elder and Family Management

提供長者與家屬帳號管理功能，支援多位長者與多位家屬之間的照護關聯。

主要功能包含：

- 家屬帳號註冊與登入。
- 長者基本資料管理。
- 多位長者切換。
- 家屬與長者照護關係管理。
- 結束照護關係。
- GPS 裝置綁定與管理。
- 長者生活習慣設定。

### 5.2 GPS Location Monitoring

透過手機 GPS 定位資料，提供長者位置與活動資訊。

主要功能包含：

- 最新定位資訊。
- 歷史定位紀錄。
- 地圖軌跡呈現。
- 定位時間顯示。
- GPS 裝置電量。
- 裝置最後回報時間。
- 定位資料驗證與重複資料處理。

### 5.3 Behavioral Anomaly Detection

透過長者歷史活動資料建立正常行為分布，分析目前活動與正常生活模式之間的差異。

分析內容包含：

- 外出時間異常。
- 移動距離異常。
- 停留時間異常。
- 路線偏移。
- 陌生地點活動。
- 在外活動時間異常。

### 5.4 Lifestyle Interview

透過 LLM 進行生活習慣訪談，了解長者的日常活動、固定行程及生活型態，作為冷啟動分析與後續個人化建模的參考。

### 5.5 Risk Notification

根據異常分析結果及安全規則產生風險通知，並結合家屬回饋與已登記行程，降低合理活動變動造成的誤報。

### 5.6 Care Summary

整合行為分析、活動紀錄及風險資訊，提供容易理解的每日與每週照護摘要。

---

## 6. Data Processing and Feature Engineering

GPS 原始資料主要包含位置與時間資訊，無法直接表示長者的完整生活行為。

因此，系統將原始活動資料轉換為可供機器學習模型分析的行為特徵。

### 6.1 GPS Data Processing Pipeline

```mermaid
flowchart LR
    A["Raw GPS Data"] --> B["Data Validation"]
    B --> C["Timestamp Processing"]
    C --> D["Duplicate Handling"]
    D --> E["Trajectory Reconstruction"]
    E --> F["Activity Segmentation"]
    F --> G["Feature Extraction"]
    G --> H["Behavior Vector"]
    H --> I["AI Analysis"]
```

上述為完整 GPS 行為分析的設計流程，目前 GPS 接收與儲存功能已完成第一階段開發，活動切分、資料品質判斷及正式模型串接仍需進一步整合。

### 6.2 Behavioral Features

本專案使用六項主要行為特徵描述長者的日常活動。

| Feature | Description | Behavioral Meaning |
|---|---|---|
| Departure Time | 離家時間 | 是否符合平常的外出時間 |
| Total Distance | 總移動距離 | 活動範圍是否明顯改變 |
| Maximum Stay Duration | 最長停留時間 | 是否在特定地點停留過久 |
| Route Deviation | 路線偏移程度 | 是否偏離平常活動路線 |
| Unfamiliar Locations | 陌生地點數量 | 是否出現不熟悉的活動地點 |
| Outdoor Duration | 在外活動時間 | 是否超過平常外出時間 |

### 6.3 Feature Representation

將每日活動表示為六維行為特徵向量：

$$
\mathbf{x}_t =
[x_1,x_2,x_3,x_4,x_5,x_6]
$$

其中：

- $x_1$：離家時間。
- $x_2$：總移動距離。
- $x_3$：最長停留時間。
- $x_4$：路線偏移程度。
- $x_5$：陌生地點數量。
- $x_6$：在外活動時間。

透過多維度行為特徵，模型能夠綜合考慮不同活動因素，而不是只依賴單一 GPS 距離或停留時間判斷異常。

### 6.4 Data Quality

真實 GPS 資料可能受到定位誤差、手機網路、電量及回報頻率影響。

因此，正式分析流程需考慮：

- 定位資料是否完整。
- GPS 精度是否足夠。
- 是否存在重複或延遲資料。
- 是否具有足夠的有效活動紀錄。
- 是否能可靠區分居家與外出活動。
- 測試資料與正式資料是否具有明確來源標記。

缺乏有效資料不應直接被視為正常行為，也不應直接納入個人模型的正常樣本。

---

## 7. Machine Learning

### 7.1 Gaussian Mixture Model

Gaussian Mixture Model（GMM）是一種機率式模型，透過多個高斯分布描述資料的整體分布。

相較於單一平均值或固定門檻，GMM 能夠表示具有多種正常活動模式的資料。

例如，同一位長者可能具有：

- 平日規律散步的活動模式。
- 固定日期前往市場的活動模式。
- 定期就醫的活動模式。
- 假日較少外出的活動模式。

上述行為可能具有不同的時間、距離及停留特徵，但皆可能屬於正常生活的一部分。

GMM 的機率密度函數為：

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
| $\pi_k$ | 第 k 個分布的混合權重 |
| $\boldsymbol{\mu}_k$ | 第 k 個分布的平均向量 |
| $\boldsymbol{\Sigma}_k$ | 第 k 個分布的共變異數矩陣 |
| $\mathcal{N}$ | 多變量高斯分布 |

混合權重需滿足：

$$
\sum_{k=1}^{K}\pi_k=1
$$

### 7.2 Expectation-Maximization

GMM 通常使用 Expectation-Maximization（EM）演算法估計模型參數。

```mermaid
flowchart TD
    A["Behavior Training Data"] --> B["Initialize GMM Parameters"]
    B --> C["E-Step"]
    C --> D["Estimate Component Responsibilities"]
    D --> E["M-Step"]
    E --> F["Update Model Parameters"]
    F --> G{"Converged?"}
    G -->|No| C
    G -->|Yes| H["Trained GMM"]
```

E-Step：

估計各筆資料屬於不同高斯分布的機率。

M-Step：

根據估計結果更新混合權重、平均值及共變異數矩陣。

透過反覆執行上述步驟，使模型逐步學習正常活動資料的機率分布。

### 7.3 Anomaly Detection

GMM 可透過行為資料在正常分布中的機率，衡量目前活動與歷史行為之間的差異。

其基本異常分數概念可表示為：

$$
S(\mathbf{x})=-\log p(\mathbf{x})
$$

當活動資料在正常行為分布中的機率較低時，異常分數通常較高。

基本判斷概念：

$$
\hat{y} =
\begin{cases}
0, & S(\mathbf{x}) \leq \tau \\
1, & S(\mathbf{x}) > \tau
\end{cases}
$$

其中：

- $\hat{y}=0$：正常行為。
- $\hat{y}=1$：潛在異常行為。
- $\tau$：異常判斷門檻。

上述公式用於說明 GMM 異常偵測的基本原理。CarePath 的實際風險判斷亦結合行為特徵、模型結果及安全規則。

### 7.4 Anomaly Classification

異常偵測與異常分類具有不同目的。

| Module | Purpose |
|---|---|
| Anomaly Detection | 判斷目前活動是否偏離正常行為分布 |
| Anomaly Classification | 進一步辨識可能的異常情境 |
| Risk Assessment | 結合異常結果與安全規則決定風險程度 |

透過異常分類，系統能提供更具體的活動異常資訊，而不是只回傳正常或異常的二元結果。

### 7.5 Model Persistence

模型訓練完成後儲存為模型檔案，供後續分析流程使用。

| Model File | Purpose |
|---|---|
| population_model.pkl | 族群行為模型 |
| anomaly_classifier.pkl | 異常情境分類模型 |
| E001_model.pkl | 個人行為模型 |
| E002_model.pkl | 個人行為模型 |
| E003_model.pkl | 個人行為模型 |
| E004_model.pkl | 個人行為模型 |
| E005_model.pkl | 個人行為模型 |
| E00X_model_timestamp.pkl | 個人模型版本紀錄 |

模型版本管理可保留不同訓練時間的模型，作為後續分析與模型更新的參考。

---

## 8. Cold Start and Personalization Strategy

### 8.1 Cold Start Problem

新加入系統的長者缺乏足夠的歷史活動資料，因此無法立即建立可靠的個人化行為模型。

若直接使用少量資料訓練個人模型，可能造成：

- 模型分布不穩定。
- 正常活動範圍估計不準確。
- 異常判斷過度敏感。
- 模型受到少數特殊活動影響。
- 大量不必要的風險通知。

因此，本專案採用族群模型與個人模型相結合的冷啟動策略。

### 8.2 Population Model

根據不同生活型態建立族群活動參考資料，作為新使用者尚未具有足夠個人資料時的分析基礎。

初始生活型態包含：

| Lifestyle Type | Behavioral Characteristics |
|---|---|
| 規律散步型 | 具有較固定的散步時間與活動範圍 |
| 居家少外出型 | 多數時間在家，外出頻率較低 |
| 市場採買型 | 經常前往市場或商店採買 |
| 經常就醫型 | 具有較頻繁的醫療院所活動 |
| 社區活動型 | 經常參與社區或團體活動 |

生活型態用於提供初期參考，不代表長者必須永久屬於某一固定類別。

### 8.3 Personal Model

隨著長者累積足夠的有效正常活動資料，系統逐步建立個人化行為模型。

個人模型以長者自身的歷史活動為主要依據，降低不同使用者生活差異造成的判斷誤差。

目前個人模型的訓練門檻設定為至少 20 個不同日期的有效正常行為樣本。

此門檻並非單純計算資料筆數，而需考慮日期、資料完整性及正常樣本條件。

### 8.4 Model Selection Workflow

```mermaid
flowchart TD
    A["New Elder Profile"] --> B["Lifestyle Interview"]
    B --> C["Lifestyle Type Analysis"]
    C --> D{"Suitable Existing Type?"}

    D -->|Yes| E["Population Reference"]
    D -->|No| F["New Lifestyle Candidate"]

    E --> G["Collect Behavior Data"]
    F --> H["Observation and Review"]
    H --> G

    G --> I["Validate Normal Behavior Samples"]
    I --> J{"At Least 20 Valid Normal Days?"}

    J -->|No| K["Continue Cold Start or Observation"]
    K --> G

    J -->|Yes| L["Train Personal GMM"]
    L --> M["Personalized Analysis"]
    M --> N["Collect New Behavior Data"]
    N --> O["Evaluate Model Update"]
```

新生活型態缺乏可信族群參考時，應採取觀察與資料累積策略，而非任意套用不相符的族群模型。

此流程包含目前已開發的模型訓練邏輯，以及仍需完成正式串接的觀察狀態與自動化模型選擇機制。

### 8.5 Model Adaptation

長者的生活習慣可能隨季節、健康狀況或家庭安排而改變。

因此，個人化模型需要具備持續更新的能力。

模型更新需考慮：

- 新增正常行為資料。
- 家屬回饋結果。
- 合理的行程變更。
- 異常樣本是否適合納入訓練。
- 模型版本與歷史紀錄。
- 生活習慣是否出現長期改變。

---

## 9. Large Language Model Integration

### 9.1 Lifestyle Interview

傳統生活型態分類通常依賴固定選項，難以完整描述每位長者的實際生活習慣。

CarePath 透過大型語言模型進行自然語言訪談，使使用者能夠以一般對話方式描述日常活動。

訪談內容包含：

- 平日與假日的生活安排。
- 固定外出時間。
- 經常前往的地點。
- 散步與運動習慣。
- 就醫與採買頻率。
- 工作或社區活動。
- 特殊行程與其他生活習慣。

### 9.2 Lifestyle Type Analysis

LLM 根據訪談內容分析長者的生活習慣，產生結構化的生活型態資訊。

```mermaid
flowchart TD
    A["Lifestyle Conversation"] --> B["Interview Context"]
    B --> C["Prompt Engineering"]
    C --> D["OpenAI API"]
    D --> E["Structured JSON Output"]
    E --> F["Backend Validation"]
    F --> G{"Existing Type Matches?"}
    G -->|Yes| H["Existing Lifestyle Profile"]
    G -->|No| I["New Type Candidate"]
    H --> J[("Database")]
    I --> J
    J --> K["Family Lifestyle Summary"]
```

LLM 分析結果需經過後端格式驗證，避免不符合資料結構的內容直接寫入資料庫。

### 9.3 Dynamic Lifestyle Type Discovery

固定的五種生活型態無法涵蓋所有使用者的生活模式。

例如，某位使用者可能具有固定通勤、平日工作、假日兼職及週末居家的生活習慣。

此類生活型態未必適合原有的散步、採買或就醫分類。

因此，本專案加入新生活型態候選機制。

當既有生活型態無法合理描述訪談內容時，LLM 可以提出新的候選型態，而非強制將使用者分配至不相符的類別。

新型態處理流程：

1. 根據訪談內容辨識生活習慣。
2. 評估既有型態是否具有合理依據。
3. 若無適合類別，建立新型態候選。
4. 將候選名稱及原因寫入資料庫。
5. 累積不同使用者的候選資料。
6. 進行候選型態審查。
7. 於具有足夠資料後評估建立新的族群模型。

目前新型態審查機制至少需要三位不同使用者的有效候選資料，作為進一步評估的基本條件之一。

此條件不代表僅有三位使用者便足以訓練可靠的族群模型。

### 9.4 Structured Output

新生活型態的概念性輸出範例如下：

```json
{
  "type_priority": [],
  "is_new_type_candidate": true,
  "candidate_name": "固定通勤工作型",
  "reason": "具有固定工作日、通勤及假日活動安排"
}
```

上述 JSON 為概念示意，實際欄位名稱及驗證規則以後端程式為準。

### 9.5 Prompt Engineering

LLM 提示詞設計著重以下原則：

| Principle | Purpose |
|---|---|
| Evidence-Based Analysis | 根據實際訪談內容分析 |
| Structured Output | 產生可由後端驗證的資料格式 |
| Dynamic Classification | 允許辨識新的生活型態 |
| No Forced Classification | 避免強制分配至不合理類別 |
| No Fabricated Evidence | 避免產生未提及的生活習慣 |
| Human-Readable Summary | 提供家屬容易理解的說明 |

### 9.6 Responsibility Separation

| Machine Learning | Large Language Model |
|---|---|
| 數值行為特徵分析 | 自然語言理解 |
| 正常行為分布建模 | 生活習慣訪談 |
| 異常偵測 | 生活型態辨識 |
| 異常情境分類 | 新型態候選建議 |
| 風險規則的分析依據 | 照護摘要生成 |

LLM 不應自行建立缺乏資料支持的正常活動範圍，也不直接決定長者的最終安全風險等級。

---

## 10. Risk Assessment and Notification

### 10.1 Risk Assessment

系統不應僅根據單一模型分數直接產生高風險通知，而需結合異常行為、活動情境與安全規則進行判斷。

```mermaid
flowchart TD
    A["Behavior Analysis"] --> B["Anomaly Detection"]
    B --> C["Anomaly Classification"]
    C --> D["Risk Rules"]
    D --> E["Activity Context"]
    E --> F{"Registered Schedule?"}

    F -->|Yes| G["Evaluate Contextual Suppression"]
    F -->|No| H["Evaluate Risk Level"]

    G --> H
    H --> I{"Notification Required?"}

    I -->|Yes| J["Create Notification"]
    I -->|No| K["Store Analysis Result"]

    J --> L["Family Feedback"]
    L --> M["Update Behavior Context"]
    M --> K
```

### 10.2 Risk Level Design

風險分級的設計概念如下：

| Risk Category | Description | Suggested Response |
|---|---|---|
| Normal | 活動符合正常生活模式 | 持續觀察 |
| Low Risk | 輕微偏離平常活動 | 提供活動資訊 |
| Medium Risk | 出現值得注意的異常行為 | 建議家屬確認 |
| High Risk | 出現較明顯的異常或安全疑慮 | 優先確認長者狀況 |

實際風險代碼、門檻及通知條件以系統設定與後端規則為準。

### 10.3 Real-Time and Daily Analysis

系統設計將即時定位安全檢查與每日行為分析分為不同流程。

| Analysis Type | Purpose |
|---|---|
| Real-Time Location Check | 根據定位事件與安全規則檢查可能風險 |
| Daily Behavior Analysis | 根據完整活動特徵分析當日生活行為 |
| Consecutive Anomaly | 觀察異常是否持續發生 |
| Daily Notification Merge | 整合重複或相關的照護通知 |

即時定位事件不需等待每日 GMM 分析才能進行安全檢查。

目前相關分析與通知規則已具有程式及模擬測試，真實 GPS 至自動通知的完整服務仍需整合。

### 10.4 Scheduled Activity Registration

長者可能因家庭聚會、旅遊、就醫或其他特殊行程而偏離平常的活動模式。

家屬可以事先登記行程，作為異常分析的情境參考。

例如：

| Scenario | Context |
|---|---|
| Family Trip | 家庭旅遊造成活動距離增加 |
| Medical Appointment | 就醫造成停留時間延長 |
| Family Gathering | 聚會造成返家時間改變 |
| Special Event | 特殊活動造成陌生地點增加 |

已登記的行程可降低合理活動變更造成的誤報，但不應無條件忽略所有安全風險。

### 10.5 Family Feedback

家屬可以針對異常活動提供回饋，協助系統理解該活動是否屬於合理的生活變動。

回饋資料可用於：

- 修正異常活動的判斷。
- 補充活動情境。
- 評估通知是否合理。
- 改善後續正常樣本選擇。
- 支援個人化模型更新。

---

## 11. Daily and Weekly Care Summary

### 11.1 Daily Summary

每日照護摘要整合長者當日的活動資料、行為分析結果及風險資訊。

摘要主要包含：

- 當日活動概況。
- 外出與返家情形。
- 與平常生活習慣的差異。
- 異常活動說明。
- 家屬需要注意的事項。

### 11.2 Weekly Summary

每週照護摘要將多日活動資訊整合，協助家屬觀察長期生活變化。

分析方向包含：

- 一週外出活動情形。
- 生活規律程度。
- 異常事件發生情形。
- 與過去生活習慣的差異。
- 值得持續觀察的活動趨勢。

### 11.3 Summary Generation Pipeline

```mermaid
flowchart LR
    A["Behavior Records"] --> D["Structured Care Context"]
    B["Risk Results"] --> D
    C["Family Feedback"] --> D
    D --> E["LLM Summary Generation"]
    E --> F["Format Validation"]
    F --> G["Safety Check"]
    G --> H[("Care Summary Database")]
    H --> I["Family Dashboard"]
```

### 11.4 Summary Safety

為降低生成式 AI 產生錯誤資訊的風險，照護摘要應以實際存在的分析結果及活動資料為基礎。

摘要不應：

- 捏造不存在的活動紀錄。
- 自行推測疾病或醫療診斷。
- 任意提高或降低模型判定的風險。
- 將缺乏資料解釋為活動正常。
- 提供超出系統分析能力的安全保證。

---

## 12. Database Design

### 12.1 Database Architecture

本專案使用 SQLite 建立關聯式資料庫，整合長者、家屬、GPS 裝置、定位資料、行為分析、模型資訊及照護通知。

主要資料領域包含：

| Data Domain | Description |
|---|---|
| Elder Profile | 長者基本資料 |
| Family Account | 家屬帳號資訊 |
| Care Relationship | 家屬與長者照護關係 |
| GPS Device | GPS 裝置綁定與驗證資訊 |
| Location Record | GPS 定位紀錄 |
| Behavior Record | 每日行為特徵 |
| Lifestyle Profile | 長者生活型態資訊 |
| New Type Candidate | 新生活型態候選 |
| Model Registry | 模型版本與訓練資訊 |
| Analysis Result | 異常分析與風險結果 |
| Notification | 照護通知 |
| Family Feedback | 家屬回饋 |
| Scheduled Activity | 已登記行程 |
| Care Summary | 每日及每週照護摘要 |

### 12.2 Entity Relationship Diagram

以下為主要資料實體的概念性關聯圖，完整資料表名稱、欄位及約束以 Schema 為準。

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

### 12.3 Database Design Principles

| Principle | Description |
|---|---|
| Unique Identification | 使用唯一識別碼管理資料 |
| Referential Integrity | 使用外鍵維持資料關聯 |
| Data Validation | 使用欄位限制及 CHECK 約束 |
| Indexing | 改善常用資料查詢效率 |
| Multi-Family Support | 支援多位家屬照護同一位長者 |
| Multi-Elder Support | 支援家屬管理多位長者 |
| Model Versioning | 保留模型訓練及版本資訊 |
| Notification Isolation | 依通知接收者管理通知狀態 |
| Data Retention | 規劃定位資料保存期限 |
| Migration Management | 透過 Migration 管理資料庫結構變更 |

### 12.4 Database Migration

| Migration | Purpose |
|---|---|
| 001_accounts.sql | 帳號與身分管理相關結構 |
| 002_weekly_summaries.sql | 每週照護摘要 |
| 003_devices.sql | GPS 裝置管理 |
| 004_analysis_status.sql | 分析狀態與分析路徑設計 |

Migration 004 已進行測試資料庫驗證，但尚未確認套用至正式資料庫。

### 12.5 Database Schema

完整資料庫結構與設計說明：

- [Database Schema](database_design/schema.sql)
- [Database Specification](database_design/schema_spec.md)
- [Database Migrations](database_design/migrations/)
- [Schema Specification](schema_spec.md)

正式資料庫與包含個人資料的定位紀錄不包含於 Git Repository。

---

## 13. GPS Integration

### 13.1 OwnTracks

本專案使用 OwnTracks 作為手機 GPS 定位資料來源，透過 HTTP 將位置資訊傳送至 Flask 後端。

GPS 接收 API：

```http
POST /api/gps/ingest
```

### 13.2 GPS Data Format

定位資料概念範例如下：

```json
{
  "_type": "location",
  "lat": 25.0000,
  "lon": 121.0000,
  "tst": 1700000000,
  "acc": 15,
  "batt": 85
}
```

上述為示意資料，不代表實際使用者的位置。

| Field | Description |
|---|---|
| _type | OwnTracks 資料類型 |
| lat | 緯度 |
| lon | 經度 |
| tst | 定位時間 |
| acc | 定位精度 |
| batt | 手機電量 |

### 13.3 GPS Ingestion Workflow

```mermaid
sequenceDiagram
    participant Phone as OwnTracks
    participant API as Flask GPS API
    participant Auth as Device Authentication
    participant DB as SQLite
    participant Web as Family Dashboard

    Phone->>API: POST /api/gps/ingest
    API->>Auth: Validate device credentials
    Auth->>DB: Verify registered device

    alt Authentication successful
        Auth-->>API: Device verified
        API->>API: Validate GPS payload
        API->>DB: Check duplicate record
        API->>DB: Store valid GPS record
        API->>DB: Update device status
        API-->>Phone: HTTP response
        Web->>API: Request location information
        API->>DB: Query latest and historical records
        DB-->>API: Location records
        API-->>Web: Location response
    else Authentication failed
        Auth-->>API: Invalid credentials
        API-->>Phone: Authentication error
    end
```

### 13.4 GPS Validation

GPS 接收流程包含以下資料檢查：

- 裝置身分驗證。
- GPS 資料格式驗證。
- 經緯度範圍檢查。
- 定位時間處理。
- 重複資料判斷。
- 非依序抵達的定位資料處理。
- 裝置電量更新。
- 最後回報時間更新。

### 13.5 Device Security

GPS 裝置透過獨立裝置金鑰進行身分驗證。

裝置金鑰以雜湊形式儲存，避免直接於資料庫保存原始金鑰。

正式部署時需搭配 HTTPS，避免 HTTP Basic Authentication 的憑證在未加密的網路中傳輸。

### 13.6 Integration Status

GPS 第一階段已完成 API 接收、資料驗證、裝置管理、資料儲存及前端定位顯示的開發與模擬驗證。

目前仍需完成：

- 實際手機長時間定位回報。
- 正式網路與 HTTPS 部署。
- 真實 GPS 活動切分。
- 六項行為特徵自動萃取。
- GPS 與 GMM 正式分析串接。
- 自動化風險通知。
- 真實資料品質與模型效能驗證。

---

## 14. Experiments and Results

### 14.1 Experimental Dataset

研究初期使用合成行為資料建立可控制的訓練與驗證環境。

透過模擬不同生活型態、正常活動及異常情境，評估模型對行為變化的辨識能力。

| Dataset | Description |
|---|---|
| Synthetic Behavior Data | 模擬長者日常行為 |
| Population Data | 不同生活型態的族群活動資料 |
| Personal Behavior Data | 個別長者的歷史行為資料 |
| Anomaly Validation Data | 異常情境驗證資料 |

使用合成資料的目的包含：

- 建立可重複的實驗環境。
- 控制正常與異常活動條件。
- 評估不同模型策略。
- 降低初期研究對真實個資的依賴。
- 在正式 GPS 資料累積前驗證分析流程。

### 14.2 Evaluation Metrics

#### Accuracy

$$
Accuracy =
\frac{TP+TN}{TP+TN+FP+FN}
$$

衡量整體分類正確的比例。

#### Precision

$$
Precision =
\frac{TP}{TP+FP}
$$

衡量被模型判斷為異常的資料中，實際為異常的比例。

#### Recall

$$
Recall =
\frac{TP}{TP+FN}
$$

衡量實際異常資料中，被模型成功辨識的比例。

#### F1-Score

$$
F_1 =
2 \times
\frac{Precision \times Recall}{Precision+Recall}
$$

綜合衡量 Precision 與 Recall。

| Metric | Meaning |
|---|---|
| TP | 正確辨識異常行為 |
| TN | 正確辨識正常行為 |
| FP | 將正常行為誤判為異常 |
| FN | 未成功辨識異常行為 |

在長者照護情境中，漏報與誤報皆具有重要影響。

漏報可能使家屬錯過值得注意的活動，而過多誤報則可能造成通知疲勞。

### 14.3 Training and Validation Results

目前研究包含五組模擬長者的個人模型訓練及驗證。

| Item | Result |
|---|---:|
| Simulated Elder Profiles | 5 |
| Training Records | 600 |
| Independent Validation Records | 120 |
| Validation Accuracy | 90% |
| Anomaly Recall | 100% |
| Historical Backtesting Accuracy | 95.83% |

上述數值為既有合成資料實驗紀錄的整理，並非真實長者場域的驗證結果。

歷史回測與獨立驗證具有不同的資料條件，因此不應直接視為相同的模型效能指標。

完整結果以 Repository 中的訓練紀錄與 CSV 為準。

### 14.4 Experiment Outputs

| File | Description |
|---|---|
| [train_real.log](train_real.log) | 模型訓練與驗證紀錄 |
| [training_results_v2.csv](data/results/training_results_v2.csv) | 個人模型訓練結果 |
| [validation_results.csv](data/results/validation_results.csv) | 模型驗證結果 |
| [anomaly_classifier_validation.csv](data/results/anomaly_classifier_validation.csv) | 異常分類驗證結果 |

### 14.5 Result Interpretation

目前實驗結果顯示，透過多維度行為特徵與個人化行為模型，具有辨識模擬異常活動的可行性。

然而，合成資料與真實 GPS 活動資料仍存在差異。

實際模型效能可能受到以下因素影響：

- GPS 定位誤差。
- 活動資料缺失。
- 個人生活習慣變動。
- 手機回報頻率。
- 正常與異常樣本定義。
- 模型訓練資料數量。
- 真實活動情境的複雜程度。

因此，後續仍需透過真實活動資料進行長期驗證。

---

## 15. Experiment Analysis

本專案除基本異常偵測模型外，亦針對冷啟動、個人化模型切換、生活型態及行程變更進行多項延伸實驗。

### Experiment 01 — Population Model

建立不同生活型態的族群活動參考資料，評估新使用者缺乏個人歷史資料時的異常分析方式。

相關程式：

- `model/train_population.py`
- `model/predict_population.py`
- `model/population_profiles.py`
- `scripts/generate_population_data.py`

### Experiment 02 — Personal GMM

使用個別長者的正常活動資料訓練 GMM，評估個人化模型對不同活動模式的辨識能力。

相關程式：

- `model/train.py`
- `model/common.py`
- `model/db_access.py`

### Experiment 03 — Cold Start Days

研究不同正常行為資料天數對個人模型建立與異常判斷的影響。

主要研究問題：

- 少量正常樣本是否足以建立穩定模型？
- 不同資料累積天數是否影響誤報率？
- 何時適合從族群模型切換至個人模型？

相關程式：

- `model/experiment_coldstart_days.py`
- `model/daily_cold_start_check.py`

### Experiment 04 — LLM Cold Start Prior

探索 LLM 生活習慣分析是否能作為冷啟動階段的生活型態參考。

此實驗用於研究自然語言生活資訊與族群行為模型之間的關聯。

LLM 不直接取代統計模型，也不應任意產生缺乏資料支持的正常活動範圍。

相關程式：

- `model/experiment_llm_coldstart_prior.py`
- `model/intake_interview.py`
- `model/type_profile.py`

### Experiment 05 — Shrinkage and Model Switchover

研究族群模型與個人模型之間的切換策略，探索不同資料量下的模型參考方式。

主要研究方向：

- 族群模型與個人資料的關係。
- 個人資料不足時的估計穩定性。
- 模型切換時機。
- 個人化程度與異常判斷的關聯。

相關程式：

- `model/experiment_shrinkage_switchover.py`

### Experiment 06 — Anomaly Classification

透過異常分類模型研究不同異常活動情境的辨識能力。

相關程式：

- `model/train_anomaly_classifier.py`

相關成果：

- `data/results/anomaly_classifier_validation.csv`

### Experiment 07 — Reschedule Threshold Sensitivity

研究已登記行程與異常判斷門檻之間的關係。

主要研究方向：

- 行程變更是否造成不必要的異常通知。
- 合理活動變動的通知抑制。
- 不同門檻設定對風險判斷的影響。
- 避免因已登記行程而忽略重要安全事件。

相關程式：

- `model/analyze_reschedule_threshold_sensitivity.py`
- `model/demo_registered_reschedule.py`
- `model/demo_reschedule_suppression.py`

### Experiment 08 — Notification Scenarios

透過模擬情境驗證異常通知、風險分級、連續異常及家屬回饋流程。

相關程式：

- `model/test_notification_scenarios.py`
- `model/simulate_notification_tiers.py`
- `model/demo_notification_digest.py`
- `model/demo_enhanced_notification.py`

### Experiment 09 — LLM Care Summary

驗證 LLM 是否能根據結構化活動資訊生成符合照護情境的自然語言摘要。

研究方向：

- 摘要內容是否符合原始資料。
- 是否產生未提供的活動資訊。
- 異常原因是否容易理解。
- 是否保留原始風險判斷。
- 輸出格式是否符合後端需求。

相關程式：

- `model/llm_daily_summary.py`
- `model/summaries_experiment.py`
- `model/test_daily_summary.py`
- `model/test_daily_summary_real_llm.py`
- `model/summary_safety.py`

### Experiment 10 — GPS Integration

驗證 GPS 裝置認證、資料接收、重複資料處理及定位查詢功能。

第一階段測試紀錄包含：

| Test Category | Result |
|---|---:|
| Backend GPS Tests | 53 passed |
| Simulated End-to-End Tests | 23 passed |

相關程式：

- `web/backend/gps_ingest.py`
- `web/backend/test_gps_ingest.py`
- `web/backend/check_gps.py`
- `model/simulate_gps_pipeline.py`

上述測試結果為開發階段紀錄，不代表已完成正式手機長期定位及真實場域驗證。

### 15.1 Experiment Overview

| Experiment | Research Focus |
|---|---|
| Population Model | 新使用者行為參考 |
| Personal GMM | 個人化正常行為分布 |
| Cold Start Days | 個人模型所需資料量 |
| LLM Cold Start Prior | 生活習慣語意資訊 |
| Shrinkage Switchover | 族群與個人模型切換 |
| Anomaly Classification | 異常情境辨識 |
| Reschedule Sensitivity | 行程變更與誤報控制 |
| Notification Scenarios | 風險通知與回饋 |
| LLM Care Summary | 照護資訊自然語言化 |
| GPS Integration | 定位接收與資料驗證 |

---

## 16. Web Application

### 16.1 Frontend Architecture

前端採用 React 與 TypeScript 開發，透過元件化設計管理不同照護功能。

```mermaid
flowchart TD
    A["React Application"] --> B["Authentication Context"]
    A --> C["Elder Context"]
    A --> D["Application Layout"]

    D --> E["Dashboard"]
    D --> F["Location Map"]
    D --> G["Analytics"]
    D --> H["Notifications"]
    D --> I["Lifestyle Interview"]
    D --> J["Care Summaries"]
    D --> K["Family Management"]
    D --> L["Settings"]

    E --> M["API Client"]
    F --> M
    G --> M
    H --> M
    I --> M
    J --> M
    K --> M
    L --> M

    M --> N["Flask REST API"]
```

### 16.2 Application Pages

| Page | Description |
|---|---|
| Dashboard | 長者照護資訊總覽 |
| Location Map | 最新定位與歷史軌跡 |
| Analytics | 行為分析與統計資訊 |
| Notifications | 異常活動與風險通知 |
| Interview | AI 生活習慣訪談 |
| Summaries | 每日與每週照護摘要 |
| Known Places | 熟悉地點管理 |
| Reschedule | 特殊行程登記 |
| Feedback | 家屬回饋 |
| Elder Profile | 長者基本資料 |
| Manage Elders | 多位長者管理 |
| Manage Family | 家屬照護關係管理 |
| Settings | 帳號與系統設定 |

### 16.3 Backend Architecture

後端使用 Flask 建立 RESTful API，並將不同業務功能拆分為獨立模組。

| Module | Responsibility |
|---|---|
| app.py | Flask 應用程式與主要 API |
| accounts.py | 帳號與照護關係管理 |
| gps_ingest.py | GPS 接收與裝置驗證 |
| intake_web.py | LLM 訪談與生活型態分析 |
| notif_brief.py | 通知摘要 |
| weekly_summary.py | 每週照護摘要 |
| db_access.py | AI 模組資料庫存取 |
| feedback_db.py | 家屬回饋資料管理 |
| notify_db.py | 通知資料管理 |
| summaries_db.py | 照護摘要資料管理 |

### 16.4 Frontend and Backend Communication

```mermaid
sequenceDiagram
    participant User as Family User
    participant React as React Frontend
    participant Flask as Flask Backend
    participant DB as SQLite Database
    participant AI as AI and LLM Modules

    User->>React: Request care information
    React->>Flask: REST API request
    Flask->>Flask: Authentication and validation
    Flask->>DB: Query authorized elder data
    DB-->>Flask: Return records

    opt AI analysis or summary requested
        Flask->>AI: Execute analysis service
        AI-->>Flask: Structured result
    end

    Flask-->>React: JSON response
    React-->>User: Render care information
```

---

## 17. Project Structure

```text
CarePath/
│
├── data/
│   └── results/
│       ├── training_results_v2.csv
│       ├── validation_results.csv
│       └── anomaly_classifier_validation.csv
│
├── database_design/
│   ├── schema.sql
│   ├── schema_spec.md
│   ├── create_database.py
│   ├── family_db.py
│   ├── load_simulated_data.py
│   ├── load_type_definitions.py
│   ├── load_safety_landmarks.py
│   └── migrations/
│       ├── 001_accounts.sql
│       ├── 002_weekly_summaries.sql
│       ├── 003_devices.sql
│       ├── 004_analysis_status.sql
│       └── apply_migration.py
│
├── model/
│   ├── common.py
│   ├── train.py
│   ├── train_population.py
│   ├── train_anomaly_classifier.py
│   ├── predict_population.py
│   ├── daily_cold_start_check.py
│   ├── intake_interview.py
│   ├── type_profile.py
│   ├── review_new_type_candidates.py
│   ├── llm_client.py
│   ├── llm_daily_summary.py
│   ├── summary_safety.py
│   ├── db_access.py
│   ├── feedback_db.py
│   ├── notify_db.py
│   ├── summaries_db.py
│   ├── run_daily_from_gps.py
│   └── experiment_*.py
│
├── models/
│   ├── population_model.pkl
│   ├── anomaly_classifier.pkl
│   ├── E001_model.pkl
│   ├── E002_model.pkl
│   ├── E003_model.pkl
│   ├── E004_model.pkl
│   └── E005_model.pkl
│
├── prompts/
│   └── generate_elderly_data.txt
│
├── scripts/
│   ├── generate_population_data.py
│   ├── generate_synthetic_data.py
│   └── build_safety_landmarks.py
│
├── web/
│   ├── backend/
│   │   ├── app.py
│   │   ├── accounts.py
│   │   ├── gps_ingest.py
│   │   ├── intake_web.py
│   │   ├── notif_brief.py
│   │   ├── weekly_summary.py
│   │   └── test_*.py
│   │
│   ├── frontend/
│   │   ├── src/
│   │   │   ├── components/
│   │   │   ├── context/
│   │   │   ├── layout/
│   │   │   ├── pages/
│   │   │   ├── utils/
│   │   │   ├── App.tsx
│   │   │   └── api.ts
│   │   ├── package.json
│   │   └── vite.config.ts
│   │
│   ├── requirements-web.txt
│   ├── start_backend.bat
│   ├── start_backend_real.bat
│   ├── start_frontend.bat
│   └── start_carepath.bat
│
├── requirements.txt
├── train_real.log
├── PRIVACY_POLICY_DRAFT.md
├── schema_spec.md
├── .gitignore
└── README.md
```

上述目錄為主要功能模組的簡化呈現，未列出所有測試程式與模型版本檔案。

---

## 18. Installation and Setup

### 18.1 Prerequisites

| Requirement | Purpose |
|---|---|
| Python | AI 模型及 Flask 後端 |
| Node.js | React 前端開發環境 |
| npm | 前端套件管理 |
| Git | 原始碼下載與版本控制 |
| SQLite | 系統資料庫 |
| OpenAI API Key | LLM 相關功能 |

### 18.2 Clone Repository

```bash
git clone https://github.com/DorisYin329/cares_elder.git
cd cares_elder
```

### 18.3 Python Environment

建立 Python 虛擬環境：

```powershell
python -m venv .venv
```

啟用虛擬環境：

```powershell
.\.venv\Scripts\Activate.ps1
```

安裝 AI 與後端所需套件：

```powershell
python -m pip install -r requirements.txt
python -m pip install -r web/requirements-web.txt
```

### 18.4 Database Initialization

資料庫初始化相關程式位於：

```text
database_design/
```

包含：

- 資料庫 Schema。
- 資料庫建立程式。
- 生活型態初始化程式。
- 模擬資料載入程式。
- 資料庫 Migration。

由於正式資料庫及部分初始化資料不包含於 Repository，需先準備符合 Schema 的開發資料庫與必要的初始化資料，再啟動系統。

完整的全新環境初始化流程仍需進一步整理與驗證。

### 18.5 OpenAI API Configuration

使用 PowerShell 設定目前工作階段的 OpenAI API Key：

```powershell
$secret = Read-Host "Enter OpenAI API Key" -AsSecureString

$env:OPENAI_API_KEY = `
    [System.Net.NetworkCredential]::new("", $secret).Password
```

API Key 僅供目前 PowerShell 工作階段及其子程序使用。

請勿將實際 API Key 寫入原始碼、README 或 Git Repository。

### 18.6 Start Backend

完成資料庫與環境設定後，於專案根目錄執行：

```powershell
.\web\start_backend_real.bat
```

預設後端服務：

```text
http://localhost:5000
```

### 18.7 Start Frontend

開啟另一個 PowerShell 視窗：

```powershell
cd web/frontend
npm.cmd ci
npm.cmd run dev
```

預設前端服務：

```text
http://localhost:5173
```

### 18.8 Production Build

建立前端正式建置檔案：

```powershell
cd web/frontend
npm.cmd run build
```

前端建置結果通常位於：

```text
web/frontend/dist/
```

正式部署需另外設定後端服務、HTTPS、網路權限、資料庫位置及環境變數。

目前提供的 Flask 與 Vite 啟動方式主要供開發及測試使用，不應直接視為正式生產環境部署方案。

---

## 19. Security and Privacy

CarePath 涉及長者位置、生活習慣及照護資訊，因此資訊安全與個人資料保護為重要設計考量。

### 19.1 Authentication and Authorization

系統安全設計包含：

- 家屬帳號身分驗證。
- 密碼雜湊儲存。
- 家屬與長者照護關係驗證。
- GPS 裝置獨立身分驗證。
- 長者資料存取權限管理。
- 通知接收者與回饋關聯管理。

### 19.2 Sensitive Data Management

以下資料不應直接上傳至 Git Repository：

- 正式使用者資料庫。
- 真實 GPS 定位紀錄。
- 個人姓名、聯絡方式及住址。
- OpenAI API Key。
- GPS 裝置原始金鑰。
- 帳號密碼。
- 未去識別化的照護紀錄。
- 包含敏感資料的備份檔案。

### 19.3 Data Retention

GPS 定位資料具有高度隱私性。

系統規劃以 60 天作為原始定位資料的保存期限，後續需搭配正式的資料清理機制與資料保存政策。

### 19.4 Deployment Security

正式部署需進一步完成：

- HTTPS 加密傳輸。
- 網路存取限制。
- 安全的環境變數管理。
- 資料庫存取權限設定。
- 裝置金鑰撤銷與更新機制。
- 服務監控與錯誤紀錄。
- 資料備份與復原政策。
- 個人資料保護與使用者同意機制。

### 19.5 Privacy Policy

相關隱私政策草案：

[Privacy Policy Draft](PRIVACY_POLICY_DRAFT.md)

目前隱私政策仍為開發階段草案，正式使用前需依實際部署情境進行審查。

---

## 20. Development Status

| Module | Status |
|---|---|
| Synthetic Data Generation | Implemented |
| Behavioral Feature Modeling | Implemented |
| Population GMM | Implemented |
| Personal GMM | Implemented |
| Anomaly Classification | Implemented |
| Cold Start Strategy | Implemented / Under Validation |
| Lifestyle Interview | Implemented |
| Dynamic Lifestyle Type Discovery | Implemented / Under Validation |
| New Type Candidate Review | Implemented / Under Validation |
| Family Account Management | Implemented |
| Elder Management | Implemented |
| Risk Notification Logic | Implemented / Simulated Testing |
| Scheduled Activity Registration | Implemented |
| Family Feedback | Implemented |
| Daily Care Summary | Implemented |
| Weekly Care Summary | Implemented |
| GPS Ingestion API | Implemented |
| GPS Device Authentication | Implemented |
| GPS History and Map | Implemented |
| Physical Smartphone Integration | Pending Validation |
| Real GPS Feature Extraction | In Progress |
| Automated GPS-to-AI Pipeline | In Progress |
| Automated Real-Time Notification | In Progress |
| Production Deployment | Planned |
| Real-World Long-Term Validation | Planned |

Implemented 表示相關功能已有程式實作，不代表所有功能皆已完成正式部署或真實場域驗證。

---

## 21. Limitations and Future Work

### 21.1 Current Limitations

目前研究與系統仍具有以下限制：

- 主要模型成果來自合成行為資料。
- 真實 GPS 長期活動資料尚未充分累積。
- GPS 定位精度可能影響活動特徵計算。
- 新使用者仍需累積足夠正常活動資料。
- 新生活型態需要更多樣本與審查。
- 真實 GPS 至自動化 AI 分析尚未完整整合。
- LLM 可能產生不符合預期的分類或摘要。
- 正式部署與長期服務穩定性尚未驗證。
- 系統無法僅透過 GPS 確認長者是否實際處於危險中。

### 21.2 Future Work

#### Phase 1 — GPS Integration

- 完成實際手機 GPS 定位測試。
- 驗證長時間定位回報穩定性。
- 建立正式網路與 HTTPS 服務。
- 改善裝置狀態與定位品質監控。

#### Phase 2 — Real-World Behavioral Modeling

- 建立真實 GPS 活動切分流程。
- 自動萃取六項行為特徵。
- 區分測試資料與正式活動資料。
- 累積有效正常行為樣本。
- 驗證個人 GMM 的真實活動分析能力。

#### Phase 3 — Adaptive Intelligence

- 改善族群與個人模型切換策略。
- 建立新生活型態的審查與資料累積流程。
- 評估新型態族群模型的建立條件。
- 改善家屬回饋與模型更新機制。
- 研究長期生活習慣變化。

#### Phase 4 — Care Platform Enhancement

- 完善即時風險通知。
- 改善通知整合與重複通知控制。
- 建立系統管理後台。
- 改善照護摘要與資訊視覺化。
- 完善多使用者與多裝置管理。

#### Phase 5 — Production Deployment

- 建立正式服務部署架構。
- 完善環境設定與資料庫初始化流程。
- 建立系統監控及錯誤處理。
- 驗證長時間服務穩定性。
- 進行真實使用情境與安全性評估。

### 21.3 Development Roadmap

```mermaid
flowchart LR
    A["Synthetic Data Research"]
    B["Population and Personal GMM"]
    C["LLM Lifestyle Analysis"]
    D["Family Care Platform"]
    E["GPS Ingestion"]
    F["Real GPS Feature Extraction"]
    G["Automated AI Analysis"]
    H["Real-World Validation"]
    I["Production Deployment"]

    A --> B --> C --> D --> E
    E -.-> F
    F -.-> G
    G -.-> H
    H -.-> I

    classDef completed fill:#dcfce7,stroke:#16a34a,color:#14532d
    classDef developing fill:#fef3c7,stroke:#d97706,color:#78350f
    classDef planned fill:#e2e8f0,stroke:#64748b,color:#334155

    class A,B,C,D,E completed
    class F,G developing
    class H,I planned
```

---

## 22. References

### Machine Learning

- [Scikit-learn — Gaussian Mixture Models](https://scikit-learn.org/stable/modules/mixture.html)
- [Scikit-learn — GaussianMixture](https://scikit-learn.org/stable/modules/generated/sklearn.mixture.GaussianMixture.html)
- [Scikit-learn — Model Evaluation](https://scikit-learn.org/stable/modules/model_evaluation.html)
- Gaussian Mixture Model (GMM)
- Expectation-Maximization Algorithm (EM)
- Behavioral Anomaly Detection
- Cold Start and Personalized Modeling

### Large Language Models

- [OpenAI API Documentation](https://platform.openai.com/docs)
- Prompt Engineering
- Structured Output
- Natural Language Summarization

### Web Development

- [React](https://react.dev/)
- [TypeScript](https://www.typescriptlang.org/)
- [Vite](https://vite.dev/)
- [Tailwind CSS](https://tailwindcss.com/)
- [Flask](https://flask.palletsprojects.com/)
- [SQLite](https://www.sqlite.org/)

### GPS and Geographic Information

- [OwnTracks](https://owntracks.org/)
- [OwnTracks Documentation](https://owntracks.org/booklet/)
- [Leaflet](https://leafletjs.com/)
- [OpenStreetMap](https://www.openstreetmap.org/)

---

## Author

CarePath — Intelligent Elderly Care and Behavioral Anomaly Detection Project

Research and Development Project

### Research Areas

- Artificial Intelligence
- Machine Learning
- Behavioral Anomaly Detection
- Personalized Modeling
- Large Language Models
- GPS Trajectory Analysis
- Intelligent Healthcare Applications
- Full-Stack Web Development

---

CarePath aims to transform location data into meaningful behavioral insights, supporting families in understanding elderly daily activities through personalized and context-aware intelligent care.
