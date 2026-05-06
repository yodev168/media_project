# YTRV 嚴格版分析報告

來源檔案：`D:/OHOToNight00/Downloads/youtube_transcripts_combined (1).md`

產出日期：2026-05-06

執行規則：依 `$YTRV` / Game Media Short Video Triage Skill。先做全批次快速篩選，只對 P0/P1 做完整分析；P2 僅做備用摘要；P3 僅做暫緩或丟棄判斷。所有發售日、價格、折扣、平台、規格、銷量、評價、法規與版本內容皆標記為「需查證」。

---

# 快速篩選表

| 排名 | 原序 | 影片標題 | 類型 | 核心題材 | 病毒潛力 | 優先級 | 3 秒鉤子 | 主要製作風險 | 下一步 |
|---:|---:|---|---|---|---|---|---|---|---|
| 1 | 22 | 007 First Light - 15 NEW Details You Need To Know Before You Purchase | 購買前資訊 / 大 IP | 007 不是 Hitman，Bond 的英雄定位影響玩法設計 | S | P0 | 這款 007 不能讓你像 Hitman 一樣亂玩 | 發售、預覽內容、官方素材需查證 | 先做 45-60 秒購買前短片 |
| 2 | 26 | Oblivion Remastered is STILL kinda busted?? | 大 IP 爭議 / 回顧 | 熱賣重製版一年後仍有問題 | S | P0 | 賣爆的重製神作，為什麼一年後還是被罵 | Steam 評價、patch、銷售資料需查證 | 做爭議型短片 |
| 3 | 8 | Is Forza Horizon 6 Skipping PS5 At Launch A Mistake? | 平台策略 / 大 IP | Forza 是否不該跳過 PS5 首發 | S | P0 | Forza 去日本了，但 PS5 玩家還要等 | 內容高度時事，需全面查證 | 查證後做平台策略短片 |
| 4 | 33 | Steam's Deckbuilding Games Sale is INCREDIBLE! | Steam 特賣 / 清單 | Deckbuilding Fest 折扣推薦 | A | P0 | Steam 這波牌組構築特賣，先看這幾款 | 價格與活動時效需查證 | 做限時推薦短片或圖文 |
| 5 | 17 | Digimon Storytime Stranger: Release & Editions! | IP 購買指南 | Digimon 新作發售、版本、平台 | A | P0 | Digimon 新作買哪版，Switch 玩家先看 | 發售日、版本、平台需查證 | 合併其他 Digimon 素材做購買指南 |
| 6 | 24 | Master Digimon Stranger's Gameplay Mechanics! | 攻略 / IP | 掃描、convert、進化、養成 | A | P1 | 這代 Digimon 先別急著收服，掃描到 200% 才賺 | 機制數字需查證 | 作為 Digimon 第二支攻略 |
| 7 | 30 | Heroes of Might and Magic: Olden Era | Early Access 評估 / 經典 IP | 經典策略 IP 回歸是否值得玩 | A | P1 | Heroes 老玩家等的回歸，早鳥版能不能買 | EA 狀態、版本、售價需查證 | 做老玩家購買判斷 |
| 8 | 6 | The BEST Deckbuilders Actually Worth Your Money | 常青清單 | Deckbuilder 不只是 Slay the Spire clone | A | P1 | 你以為牌組構築都像 Slay the Spire，其實差很多 | 清單與價格需查證 | 做常青清單 |
| 9 | 7 | 5 RPGs to Steal on GOG Sale | 折扣推薦 | GOG RPG 特賣推薦 | A | P1 | GOG 這幾款 RPG 折扣低到可以先入庫 | 折扣期限與價格需查證 | 若折扣仍有效，做圖文 |
| 10 | 9 | Dead as Disco | Review / 小眾黑馬 | 節奏動作黑馬，可能接住 Hi-Fi Rush 受眾 | B | P1 | Hi-Fi Rush 後，下一款節奏動作黑馬是它嗎 | EA/發售狀態需查證 | 合併 #11/#38 做一支 |
| 11 | 5 | In The Black | Review / 小眾評估 | 硬核太空戰鬥宣傳與實際街機感落差 | B | P1 | 它看起來超硬核，但可能比你想的更街機 | 玩法定位與版本需查證 | 做反差評測 |
| 12 | 27 | A Brief History Of Runescape | 歷史 / 長青 | MMO 歷史、社群、復興 | B | P1 | 一個臥室專案，怎麼活成二十多年 MMO | 歷史細節需查證 | 做敘事型圖文或旁白短片 |
| 13 | 18 | Wuchang Fallen Feathers 2026 Review | Review / 購買判斷 | PS Plus 是否值得玩 | B | P1 | 免費入庫不代表值得打開，Wuchang 到底行不行 | 平台、版本、評價需查證 | 先查證再決定 |
| 14 | 34 | TOP 10 Greatest Arcade Beat 'em Ups of All Time | 懷舊清單 | 經典清版動作排行 | B | P1 | 街機清版動作的天花板是哪幾款 | 低，素材授權仍需注意 | 做常青懷舊清單 |
| 15 | 4 | Deep Dive: Digimon Storytime Stranger's Story! | IP 補充 | Digimon 故事與世界觀 | B | P2 | 這次 Digimon 的數碼世界不是你熟的那個 | 需查證 | 作為 #17 補充 |
| 16 | 25 | Digimon Stranger on Switch: Tech Specs & More! | 平台規格 | Switch / Switch 2 模式與升級 | B | P2 | Switch 玩家該選畫質還是 60 FPS | 強需查證 | 查證後才可使用 |
| 17 | 21 | Digimon Stranger Combat: Attributes & Elements! | 攻略補充 | 屬性、元素、倍率 | B | P2 | 屬性和元素疊起來，傷害差很大 | 需查證 | 補入攻略 |
| 18 | 29 | Dominate Digimon Stranger Battles: Tips & Demo! | Demo / 攻略補充 | Demo、進度繼承、Cross Arts | B | P2 | Demo 不是試玩而已，可能能帶進正式版 | 需查證 | 補入購買指南 |
| 19 | 1 | Five More Minutes | Indie spotlight | Steam Deckbuilding Fest demo | B | P2 | 一款把遊戲類型變成牌的 deckbuilder | 需查證 | 當特賣清單備選 |
| 20 | 10 | Five More Minutes | Demo 實玩 | 按鈕能量系統與地圖路線 | B | P2 | 不是只有抽牌，連按鈕本身都是資源 | 需查證 | 與 #1 合併 |
| 21 | 11 | Dead as Disco Review | Review 補充 | EA 內容量與節奏戰鬥 | B | P2 | 它不是 Hi-Fi Rush，但可能更適合沒節奏感的人 | 需查證 | 作為 #9 補充 |
| 22 | 38 | Dead as Disco Review Demo Impressions | Review 補充 | 自動同步節拍，降低門檻 | B | P2 | 不用會打節奏，也能打出節奏動作爽感 | 需查證 | 作為 #9 補充 |
| 23 | 31 | Boardlike Early Access Review | Indie review | Board game roguelite，有缺點但黏人 | B | P2 | 它很多系統都粗糙，但就是停不下來 | 需查證 | 等口碑再做 |
| 24 | 15 | Match Morphosis | Indie review | Match-3 加 roguelike deckbuilding | B | P2 | Slay the Spire 遇上 Candy Crush，但沒有倒數壓力 | 需查證 | 備用短片 |
| 25 | 16 | SLAY THE SPIRE Meets Candy Crush? | Short 重複素材 | #15 短版 | C | P2 | 三消也能做成 roguelike | 需查證 | 與 #15 合併 |
| 26 | 2 | An Isopod Ronin | Indie spotlight | 等足目武士、忍者平台動作 | C | P2 | 一隻等足目武士，要砍爆妖魔將軍 | 需查證 | 視覺強才做 |
| 27 | 3 | Junk-Fu-Vania | Indie spotlight | Cthulhu 功夫清潔工 | C | P2 | 克蘇魯當清潔工，用功夫打掃末世 | 需查證 | 視覺強才做 |
| 28 | 12 | Kill the Witch | Indie spotlight | 女巫拿球棒打怪 | C | P2 | 女巫不用魔法，直接拿球棒開砸 | 需查證 | 備用 |
| 29 | 13 | Cralon | Demo 實玩 | 現代 dungeon crawler | C | P2 | 經典地城爬行，換上現代手感 | 需查證 | 小眾備用 |
| 30 | 19 | Aether & Iron | First impressions | Deco-punk 空中紐約 RPG | C | P2 | 1930 年代紐約飄在空中，RPG 會變成什麼樣 | 需查證 | 等結論更明確 |
| 31 | 20 | Nocturne | Wishlist | 節奏 RPG、數位死後世界 | C | P2 | 100 首音樂、10 小時流程，這款 RPG 很克制 | 需查證 | 發售前備用 |
| 32 | 28 | Chain Staff | Indie spotlight | 寄生頭部、變形長矛平台動作 | C | P2 | 外星寄生在臉上，武器還能當鉤索 | 需查證 | 視覺強才做 |
| 33 | 36 | Gore | Indie design hook | Boss 順序影響強度 | C | P2 | Boss 晚打會變強，順序就是難度選擇 | 需查證 | 設計點短片 |
| 34 | 35 | Dungeon Hack Episode 3 | 實況續集 | 連載段落，缺獨立鉤子 | C | P3 | 舊遊戲實況續集，缺少可獨立傳播鉤子 | 低 | 不做 |
| 35 | 14 | Raccoin High Scores Explained | 工具教學 | E 計分法解釋 | C | P3 | E 後面的數字才是重點 | 低 | 除非已有玩家社群 |
| 36 | 23 | Unravel the Mysteries: Digimon Story Stranger! | 重複素材 | 與 #17 高度重複 | C | P3 | 重複版本資訊 | 需查證 | 合併，不單做 |
| 37 | 32 | Saros Review | 疑似錯配 | 標題 Saros，但字幕提 Souldiers / Returnal | C | P3 | 標題和內容不一致 | 強需查證 | 暫緩 |
| 38 | 37 | The US is Going After VPNs Now | 非遊戲新聞 | VPN / Utah age verification law | B | P3 | VPN 不是被禁，但平台可能被逼著擋 | 強需查證 | 除非頻道做科技法規 |

---

# 批次製作決策摘要

## P0 必做

- #22 `007 First Light`：最大眾 IP，差異化敘事強，適合短片開頭製造「不是 Hitman」的反差。
- #26 `Oblivion Remastered`：大 IP + 爭議 + 一年後回顧，天然具備留言戰場。
- #8 `Forza Horizon 6`：平台策略衝突明確，但必須先查證事實。
- #33 `Steam Deckbuilding Fest`：特賣題材有即時價值，適合短片與圖文。
- #17 `Digimon Storytime Stranger`：IP 辨識度高，適合購買指南。

## P1 有產能再做

- #24 `Digimon Gameplay Mechanics`
- #30 `Heroes of Might and Magic: Olden Era`
- #6 `Best Deckbuilders Worth Your Money`
- #7 `GOG RPG Sale`
- #9 `Dead as Disco`
- #5 `In The Black`
- #27 `RuneScape History`
- #18 `Wuchang Fallen Feathers`
- #34 `Arcade Beat 'em Ups`

## P2 備用

- Digimon 補充：#4、#21、#25、#29。
- Dead as Disco 補充：#11、#38。
- Indie 備用：#1、#2、#3、#10、#12、#13、#15、#16、#19、#20、#28、#31、#36。

## P3 暫緩或丟棄

- #35 `Dungeon Hack Episode 3`
- #14 `Raccoin High Scores Explained`
- #23 `Unravel the Mysteries: Digimon Story Stranger`
- #32 `Saros Review`
- #37 `US VPN Law`

## 最值得先做的 3 支

1. `007 First Light`
2. `Oblivion Remastered`
3. `Digimon Storytime Stranger`

## 批次風險

- 這批字幕大量涉及 2026 年發售、折扣、平台規格與評論狀態，發布前必須查證。
- 多支 Digimon 影片內容重複，拆太多會稀釋頻道質感。
- Indie demo 題材很多，但大多缺少大眾辨識度，應作為備用或社群貼文。

---

# P0 / P1 完整分析

## #22 007 First Light - 15 NEW Details You Need To Know Before You Purchase

### 基本資訊

- 原序：22
- 頻道：字幕檔顯示亂碼，未可靠辨識
- 主題：007 新作購買前資訊
- 字幕語言：英文
- 字幕來源：YouTube 自動字幕
- 優先級：P0
- 病毒潛力：S
- 查證狀態：需查證

### 影片一句話

這支影片把 `007 First Light` 的核心賣點放在「James Bond 不是 Agent 47」，因此玩法不是單純 Hitman 沙盒，而是服務 Bond 英雄形象的間諜動作冒險。

### 3 秒鉤子

「這款 007 不能讓你像 Hitman 一樣亂殺，因為你要演的是 Bond。」

### 可提煉重點

1. Bond 的角色定位會限制玩家行為，不是純自由暗殺。
2. 線性電影感與分支選擇可以並存。
3. 遊戲賣點應放在「讓玩家像 Bond 一樣 improvising」。

### 適合製作形式

- 45-60 秒購買前短片。
- YouTube Shorts / Reels / TikTok。
- 社群圖文可做成「它和 Hitman 差在哪」。

### 製作風險

- 發售時間、實機預覽、開發者說法都需查證。
- 不應直接重用其他媒體 preview 畫面。
- 需使用官方 trailer、官方 gameplay、press kit 或 Steam/官網素材。

### 短片方向

- 標題方向：`007 First Light 不是 Hitman，這點可能決定你買不買`
- 開頭：先用「大家以為它是 Hitman 換皮」建立誤解。
- 中段：解釋 Bond 必須保持角色感，玩法因此更受約束。
- 結尾：轉成購買判斷，喜歡沙盒暗殺的人要先調整期待。

### 下一步

- 查官方預告與官方 gameplay。
- 查發售日與平台。
- 確認是否已有媒體 hands-on 並只引用事實摘要。

---

## #26 Oblivion Remastered is STILL kinda busted?? | 1 Year Later

### 基本資訊

- 原序：26
- 主題：Oblivion Remastered 一年後回顧
- 字幕語言：英文
- 字幕來源：YouTube 自動字幕
- 優先級：P0
- 病毒潛力：S
- 查證狀態：需查證

### 影片一句話

這支影片主張 `Oblivion Remastered` 雖然商業表現強，但一年後仍存在技術、評價與修補爭議。

### 3 秒鉤子

「這款重製版賣爆了，但一年後玩家還在問：到底修好了沒？」

### 可提煉重點

1. 情懷與銷售成功不等於品質問題消失。
2. Shadow drop 策略可能帶來短期熱度，也會放大修補壓力。
3. Steam 近期評價、patch notes、玩家痛點是內容核心。

### 適合製作形式

- 60 秒爭議短片。
- Facebook / Threads 討論貼文。
- YouTube 長片可做成「一年後是否值得回鍋」。

### 製作風險

- 字幕提到的銷售排名、Steam 評價、補丁與年份都需查證。
- 若查證後問題已改善，標題語氣要改成「曾經很糟，現在呢？」

### 短片方向

- 標題方向：`Oblivion Remastered 一年後，情懷還撐得住嗎`
- 開頭：先用「賣爆但仍被罵」製造衝突。
- 中段：分成技術問題、修補節奏、玩家評價。
- 結尾：給出是否現在值得玩的判斷。

### 下一步

- 查 Steam 最近評價與整體評價。
- 查官方 patch notes。
- 查是否仍有主要性能或 bug 問題。

---

## #8 Is Forza Horizon 6 Skipping PS5 At Launch A Mistake?

### 基本資訊

- 原序：8
- 主題：Forza Horizon 6 平台策略
- 字幕語言：英文
- 字幕來源：YouTube 自動字幕
- 優先級：P0
- 病毒潛力：S
- 查證狀態：強需查證

### 影片一句話

這支影片以 `Forza Horizon 6` 不在 PS5 首發作為平台策略討論點，連結 Xbox 多平台政策、Steam 熱度與 Game Pass。

### 3 秒鉤子

「Forza 去日本了，熱度爆了，但 PS5 玩家為什麼還要等？」

### 可提煉重點

1. Forza Horizon 的大眾辨識度強，平台討論會有留言。
2. 日本舞台是強視覺鉤子。
3. Xbox 是否應同步 PS5 是天然爭議。

### 適合製作形式

- 45 秒平台策略短片。
- 60 秒「Xbox 多平台策略」分析。
- 社群投票：`Forza 該不該首發 PS5？`

### 製作風險

- 這支字幕中的「gone gold、銷量、願望清單、Steam 排名、PS5 首發」都屬高風險資訊。
- 若任何前提不成立，應直接降級為 P3 或重寫成假設型討論。

### 短片方向

- 標題方向：`Forza Horizon 6 不首發 PS5，是保護 Xbox 還是錯失銷量`
- 開頭：用「日本舞台」接住大眾興趣。
- 中段：拆成 Game Pass、Steam、PS5 三個受眾。
- 結尾：用投票式問題引導留言。

### 下一步

- 查官方公告。
- 查是否真有 PS5 版本或首發平台資訊。
- 查可信媒體對 Xbox 多平台策略的說法。

---

## #33 Steam's Deckbuilding Games Sale is INCREDIBLE!

### 基本資訊

- 原序：33
- 主題：Steam Deckbuilding Fest 特賣推薦
- 字幕語言：英文
- 字幕來源：YouTube 自動字幕
- 優先級：P0
- 病毒潛力：A
- 查證狀態：需查證

### 影片一句話

這支影片整理 Steam Deckbuilding Fest 中值得看的牌組構築遊戲，兼具時效、實用與清單型傳播。

### 3 秒鉤子

「Steam 這波牌組構築特賣，不只 Slay the Spire 類值得買。」

### 可提煉重點

1. 特賣內容能直接幫觀眾做購買決策。
2. Deckbuilder 題材可切成戰術、RPG、怪奇、城市管理等子類。
3. 適合短片、圖文、Steam curator 三種平台重用。

### 適合製作形式

- 30-45 秒清單短片。
- Facebook / Threads 折扣推薦。
- Steam Curator 簡短評語。

### 製作風險

- 折扣、價格、活動時間會變，必須發布前查證。
- 不宜直接引用其他 YouTuber 排名作為自己的結論。

### 短片方向

- 標題方向：`Steam 牌組構築特賣，這幾款先看`
- 開頭：先說「不是只有 Slay the Spire clone」。
- 中段：用 3-5 款分不同玩家需求。
- 結尾：提醒折扣期限與先試 demo。

### 下一步

- 查 Steam 活動頁。
- 確認折扣仍有效。
- 選 5 款最適合頻道受眾的遊戲。

---

## #17 Digimon Storytime Stranger: Release & Editions!

### 基本資訊

- 原序：17
- 主題：Digimon 新作發售、版本、平台
- 字幕語言：英文
- 字幕來源：YouTube 自動字幕
- 優先級：P0
- 病毒潛力：A
- 查證狀態：強需查證

### 影片一句話

這支影片可作為 Digimon 新作購買指南骨架，整理發售日、版本、平台、預購與後續內容。

### 3 秒鉤子

「Digimon 新作不是只看情懷，買哪版和在哪台玩要先想清楚。」

### 可提煉重點

1. IP 辨識度足夠，粉絲會點。
2. 版本與平台選擇有實用價值。
3. 可合併戰鬥、Demo、Switch 規格做完整指南。

### 適合製作形式

- 60-90 秒購買指南。
- 社群圖文：版本差異表。
- YouTube 長片：購買前 5 件事。

### 製作風險

- 發售日、Switch / Switch 2、版本內容、季票、預購獎勵全部需查證。
- 字幕中 `Storytime Stranger` 可能是錯字，需確認正式名稱。

### 短片方向

- 標題方向：`Digimon 新作購買前，你要先知道這 5 件事`
- 開頭：先放版本選擇與平台焦慮。
- 中段：發售平台、版本、Demo、戰鬥特色。
- 結尾：粉絲必買、一般 RPG 玩家先等評測，分眾建議。

### 下一步

- 查 Bandai Namco 官方頁。
- 查正式標題、發售日、平台與版本內容。
- 合併 #24、#25、#29，不要拆成太多重複短片。

---

## #24 Master Digimon Stranger's Gameplay Mechanics!

### 基本資訊

- 原序：24
- 主題：Digimon 玩法機制
- 優先級：P1
- 病毒潛力：A
- 查證狀態：需查證

### 影片一句話

這支影片聚焦掃描率、convert、200% 強化、DigiFarm、bond points 與非線性進化，適合做攻略向補充。

### 3 秒鉤子

「這代 Digimon 先別急著收服，掃描到 200% 才可能更賺。」

### 可提煉重點

1. 掃描率和 convert 可以做成清楚教學。
2. 非線性進化和退化是老粉會在意的內容。
3. 可補強 #17 的購買指南深度。

### 製作風險

- 450+ Digimon、200% 掃描、bond points、agent skills 都需查證。

### 下一步

- 若官方資料確認，做第二支攻略短片。

---

## #30 Heroes of Might and Magic: Olden Era

### 基本資訊

- 原序：30
- 主題：經典策略 IP Early Access 評估
- 優先級：P1
- 病毒潛力：A
- 查證狀態：需查證

### 影片一句話

這支影片的價值在於判斷 `Heroes of Might and Magic: Olden Era` 是否真的回到 2、3 代老玩家想要的味道。

### 3 秒鉤子

「它不是要顛覆 Heroes，而是想把 2、3 代的感覺帶回來。」

### 可提煉重點

1. 老 IP 回歸有明確核心受眾。
2. Early Access 是否值得買是實用判斷。
3. 可切成老玩家、策略新手兩種觀眾。

### 製作風險

- 發行商、EA 狀態、售價、demo 與正式內容需查證。

### 下一步

- 做 60 秒「老玩家現在該不該買」。

---

## #6 The BEST Deckbuilders Actually Worth Your Money

### 基本資訊

- 原序：6
- 主題：Deckbuilder 常青推薦
- 優先級：P1
- 病毒潛力：A
- 查證狀態：部分需查證

### 影片一句話

這支影片適合把 deckbuilder 類型講寬，不只局限於 Slay the Spire 式 roguelike card battler。

### 3 秒鉤子

「如果你以為 deckbuilder 都像 Slay the Spire，你其實只看過一小角。」

### 可提煉重點

1. 類型教育有長尾價值。
2. 可把 One Step from Eden、Shogun Showdown 等放入不同子類。
3. 與 #33 的特賣題材可互相導流。

### 製作風險

- 若提到價格、折扣、更新狀態，必須查證。

### 下一步

- 做成常青片，不綁死折扣時間。

---

## #7 5 RPGs to Steal on GOG Sale

### 基本資訊

- 原序：7
- 主題：GOG RPG 折扣推薦
- 優先級：P1
- 病毒潛力：A
- 查證狀態：強需查證

### 影片一句話

這支影片可轉成折扣推薦，但只有在 GOG 活動與價格仍有效時才值得做。

### 3 秒鉤子

「GOG 這幾款 RPG 折扣低到可以先入庫。」

### 可提煉重點

1. Solasta、Rogue Trader 等 RPG 有明確受眾。
2. 折扣推薦可直接服務購買決策。
3. 內容更適合圖文或短清單。

### 製作風險

- 折扣期限、價格、區域價格、評分都需查證。

### 下一步

- 若折扣仍有效，做社群圖文；若已結束，降級為常青 RPG 推薦。

---

## #9 Dead as Disco | Worth Your Time and Money

### 基本資訊

- 原序：9
- 主題：節奏動作 review
- 優先級：P1
- 病毒潛力：B
- 查證狀態：需查證

### 影片一句話

這支影片可把 `Dead as Disco` 包裝成 Hi-Fi Rush 之後值得注意的節奏動作黑馬。

### 3 秒鉤子

「Hi-Fi Rush 後，下一個節奏動作黑馬可能不是你以為的那種。」

### 可提煉重點

1. 類型稀缺性強。
2. 可與 Hi-Fi Rush 做比較，但不能說是 clone。
3. #11 與 #38 可補充 Early Access 內容量和自動節拍設計。

### 製作風險

- 發售或 EA 狀態、內容量、評價需查證。

### 下一步

- 合併 #11、#38 做一支，不單獨拆三支。

---

## #5 In The Black | Worth Your Time and Money

### 基本資訊

- 原序：5
- 主題：太空戰鬥 review
- 優先級：P1
- 病毒潛力：B
- 查證狀態：需查證

### 影片一句話

這支影片的核心是「看起來像硬核 Newtonian 太空戰鬥，但實際可能更偏街機」的期待落差。

### 3 秒鉤子

「它看起來超硬核，但太空戰鬥迷可能反而會覺得不夠硬。」

### 可提煉重點

1. 可抓 Elite Dangerous / Star Citizen 受眾。
2. 反差角度比單純介紹更強。
3. 小眾但評測判斷力高。

### 製作風險

- 實際玩法、版本狀態、宣傳定位需查證。

### 下一步

- 做小眾評測，不排進主剪輯優先序前三。

---

## #27 A Brief History Of Runescape

### 基本資訊

- 原序：27
- 主題：RuneScape 歷史
- 優先級：P1
- 病毒潛力：B
- 查證狀態：低至中

### 影片一句話

這支影片適合做 MMO 歷史敘事，主軸是小型專案如何變成長壽線上世界。

### 3 秒鉤子

「一個臥室專案，怎麼活成二十多年 MMO？」

### 可提煉重點

1. 社群、錯誤、回歸是好故事。
2. 適合旁白型短片或長圖文。
3. 不如 P0 具即時流量，但長尾價值高。

### 製作風險

- 歷史細節與時間線需查證。

### 下一步

- 若頻道需要常青內容，可排入後續製作。

---

## #18 Wuchang Fallen Feathers 2026 Review

### 基本資訊

- 原序：18
- 主題：Wuchang 是否值得在 PS Plus 玩
- 優先級：P1
- 病毒潛力：B
- 查證狀態：強需查證

### 影片一句話

這支影片可做成「免費入庫但是否值得打開」的購買或遊玩判斷。

### 3 秒鉤子

「免費進 PS Plus 不代表值得玩，Wuchang 到底行不行？」

### 可提煉重點

1. Soulslike 受眾明確。
2. PS Plus 題材有實用性。
3. 可從戰鬥、boss、技術問題做判斷。

### 製作風險

- PS Plus 狀態、年份、版本、評價都需查證。

### 下一步

- 查證後再決定是否升級為 P0。

---

## #34 TOP 10 Greatest Arcade Beat 'em Ups of All Time

### 基本資訊

- 原序：34
- 主題：街機清版動作排行
- 優先級：P1
- 病毒潛力：B
- 查證狀態：低

### 影片一句話

這支影片是懷舊清單題材，適合用經典 IP 和情懷引發留言。

### 3 秒鉤子

「街機清版動作的天花板，到底是哪幾款？」

### 可提煉重點

1. Streets of Rage 2 等經典有辨識度。
2. 排名類內容容易引發不同意見。
3. 適合常青，不需追時效。

### 製作風險

- 遊戲畫面素材授權需注意。

### 下一步

- 做懷舊排行圖文或短片。

---

# P2 備用摘要

## #4 Deep Dive: Digimon Storytime Stranger's Story!

### 基本資訊

- 主題：Digimon 故事與世界觀
- 優先級：P2 備用

### 核心摘要

介紹雙世界、人類世界與數碼世界 Iliad、Homeros、Yuki、Merukimon 等設定。

### 備用價值

- 可補進 #17 的故事段落。
- 適合粉絲向，不適合單獨優先製作。

### 使用建議

- 做成「這次數碼世界不一樣」的 10 秒補充段。

### 查證需求

- 名稱與設定需查官方資料。

### 一句話判斷

不單做，當 Digimon 購買指南素材庫。

---

## #25 Digimon Stranger on Switch: Tech Specs & More!

### 基本資訊

- 主題：Switch / Switch 2 規格
- 優先級：P2 備用

### 核心摘要

字幕提到 Switch 2 quality / performance mode、HDR、60 FPS、原版 Switch 解析度與升級資料。

### 備用價值

- 若查證屬實，對 Switch 玩家很有用。

### 使用建議

- 作為 #17 的平台選擇段。

### 查證需求

- 強需查證。規格錯誤會直接傷害可信度。

### 一句話判斷

查證前不可發布。

---

## #21 Digimon Stranger Combat: Attributes & Elements!

### 基本資訊

- 主題：屬性、元素、倍率
- 優先級：P2 備用

### 核心摘要

說明 Data / Vaccine / Virus 等屬性與 11 種元素，以及倍率疊加概念。

### 備用價值

- 適合攻略補充。

### 使用建議

- 合併 #24 做戰鬥機制短片。

### 查證需求

- 屬性相剋與倍率需查官方或實機。

### 一句話判斷

有用，但不單做。

---

## #29 Dominate Digimon Stranger Battles: Tips & Demo!

### 基本資訊

- 主題：Demo、進度繼承、Cross Arts
- 優先級：P2 備用

### 核心摘要

字幕提到 analyze command、Cross Arts、demo 開放章節與進度繼承。

### 備用價值

- 若屬實，對購買指南非常實用。

### 使用建議

- 放進 #17 結尾，作為「先玩 Demo」行動呼籲。

### 查證需求

- Demo 內容與進度繼承需查官方。

### 一句話判斷

高價值補充，但仍是補充。

---

## #1 Five More Minutes | Game Spotlight

### 基本資訊

- 主題：Deckbuilder demo 短介紹
- 優先級：P2 備用

### 核心摘要

新 deckbuilder，亮點是不同遊戲類型、按鈕能量系統與復古遊戲情懷。

### 備用價值

- 可放入 Steam Deckbuilding Fest 推薦。

### 使用建議

- 不單做，除非能取得漂亮畫面。

### 查證需求

- Steam 頁、demo、活動狀態需查證。

### 一句話判斷

適合當清單中的一款，不適合主打。

---

## #10 Five More Minutes | Awesome Indie Deckbuilder!

### 基本資訊

- 主題：Five More Minutes demo 實玩
- 優先級：P2 備用

### 核心摘要

更長的實玩段落，說明按鈕顏色、地圖房間、memorabilia、戰鬥規則。

### 備用價值

- 可補 #1 的機制細節。

### 使用建議

- 與 #1 合併成一個短介紹。

### 查證需求

- 遊戲機制需以實機或 Steam 頁確認。

### 一句話判斷

合併，不單做。

---

## #11 Dead as Disco Review

### 基本資訊

- 主題：Dead as Disco review 補充
- 優先級：P2 備用

### 核心摘要

說明故事設定、EA 內容量、節奏打擊與目前內容限制。

### 備用價值

- 可補 #9 的內容量和評測判斷。

### 使用建議

- 與 #9 / #38 合併。

### 查證需求

- EA 狀態、內容量、價格需查證。

### 一句話判斷

是補充，不獨立製作。

---

## #38 Dead as Disco Review - Is It Worth Playing?

### 基本資訊

- 主題：Dead as Disco demo impressions
- 優先級：P2 備用

### 核心摘要

重點在自動同步節拍，讓不擅長節奏遊戲的玩家也能享受節奏動作。

### 備用價值

- 鉤子清楚，適合補強 #9。

### 使用建議

- 放在 Dead as Disco 短片的中段。

### 查證需求

- 實機機制需確認。

### 一句話判斷

是 #9 最好的補充角度。

---

## #31 Boardlike Early Access Review

### 基本資訊

- 主題：Board-game roguelite review
- 優先級：P2 備用

### 核心摘要

遊戲有 board game、deckbuilding、roguelite、RPG、城鎮建設等系統，雖有缺點但有一局接一局的吸引力。

### 備用價值

- 適合 niche indie 受眾。

### 使用建議

- 等口碑或版本更新再做。

### 查證需求

- EA 狀態、玩家評價需查證。

### 一句話判斷

有趣但優先度不足。

---

## #15 Match Morphosis

### 基本資訊

- 主題：Match-3 + roguelike deckbuilding
- 優先級：P2 備用

### 核心摘要

把三消、roguelike、deckbuilding 結合，無時間限制，可慢慢規劃回合。

### 備用價值

- 「Slay the Spire meets Candy Crush」鉤子明確。

### 使用建議

- 與 #16 合併。

### 查證需求

- 遊戲名稱、demo、售價需查證。

### 一句話判斷

可當 indie 備用推薦。

---

## #16 SLAY THE SPIRE Meets Candy Crush?

### 基本資訊

- 主題：Match Morphosis 短版
- 優先級：P2 備用

### 核心摘要

內容與 #15 重複，著重三消取代卡牌、不同 tile 類型有不同效果。

### 備用價值

- 可提供更短的口播角度。

### 使用建議

- 合併 #15。

### 查證需求

- 同 #15。

### 一句話判斷

重複素材。

---

## #2 An Isopod Ronin

### 基本資訊

- 主題：像 The Messenger / Ninja Gaiden 的 indie action platformer
- 優先級：P2 備用

### 核心摘要

玩家扮演等足目 ronin，對抗腐化軍隊，主打精準移動、dash、parry、pogo 與像素美術。

### 備用價值

- 視覺若強，短片開頭會有記憶點。

### 使用建議

- 等官方 trailer 或 gameplay。

### 查證需求

- 遊戲正式名稱疑似需確認。

### 一句話判斷

美術題材強，但 IP 弱。

---

## #3 Junk-Fu-Vania

### 基本資訊

- 主題：Iron Cthulhu Kung Fu Janitor
- 優先級：P2 備用

### 核心摘要

Cthulhu 當功夫清潔工，在後文明世界清理敵人，主打 hand-drawn art、combo、platform fighter 式 melee。

### 備用價值

- 概念荒誕，短片開頭好抓。

### 使用建議

- 只在有足夠官方素材時做。

### 查證需求

- 開發進度、正式名稱、素材需查證。

### 一句話判斷

有趣但等新聞。

---

## #12 Kill the Witch

### 基本資訊

- 主題：女巫拿球棒的動作遊戲
- 優先級：P2 備用

### 核心摘要

線性關卡、skill-based combat、棒球棒攻擊、變身、boss 與角色肖像。

### 備用價值

- 鉤子簡單。

### 使用建議

- 適合 20-30 秒短介紹。

### 查證需求

- 遊戲名稱與素材需查證。

### 一句話判斷

備用短片。

---

## #13 Cralon

### 基本資訊

- 主題：modern dungeon crawler demo
- 優先級：P2 備用

### 核心摘要

實玩 demo，傳統 dungeon crawler 氛圍，敘事與探索為主。

### 備用價值

- 小眾地城爬行受眾。

### 使用建議

- 不排主線，放社群或長尾內容。

### 查證需求

- 遊戲資訊與正式拼寫需查證。

### 一句話判斷

小眾備用。

---

## #19 Aether & Iron

### 基本資訊

- 主題：Deco-punk RPG first impressions
- 優先級：P2 備用

### 核心摘要

1930 年代 art deco 與高科技結合，空中紐約背景，小型 indie RPG 初印象。

### 備用價值

- 美術設定有差異化。

### 使用建議

- 等完整評測或明確結論。

### 查證需求

- 發售日、平台、評價需查證。

### 一句話判斷

有世界觀鉤子，但先留著。

---

## #20 Nocturne

### 基本資訊

- 主題：節奏 RPG wishlist
- 優先級：P2 備用

### 核心摘要

數位死後世界、節奏戰鬥、100+ 音樂、10 小時流程、交響樂 boss music。

### 備用價值

- 對節奏 RPG 受眾有吸引力。

### 使用建議

- 發售前或 demo 期做短推薦。

### 查證需求

- 發售日、音軌數、流程長度需查證。

### 一句話判斷

等時機。

---

## #28 Chain Staff

### 基本資訊

- 主題：2D action platformer
- 優先級：P2 備用

### 核心摘要

外星寄生頭部、變形長矛、遠程投擲、盾牌、鉤索、boss 戰。

### 備用價值

- 視覺與武器 gimmick 強。

### 使用建議

- 有畫面才做。

### 查證需求

- 遊戲名稱、平台、素材需查證。

### 一句話判斷

可當視覺型備用。

---

## #36 Gore

### 基本資訊

- 主題：Boss-focused action platformer
- 優先級：P2 備用

### 核心摘要

玩家可選 boss 順序，晚打的 boss 會變強，擊敗 boss 後獲得能力，接近 Mega Man 式風險回報。

### 備用價值

- 設計鉤子明確。

### 使用建議

- 做成 game design 短片比單純介紹更好。

### 查證需求

- 遊戲正式資訊需查證。

### 一句話判斷

適合設計觀察備用。

---

# P3 暫緩 / 丟棄

## #35 Dungeon Hack | Awesome Retro Crawler! | Episode 3

### 基本資訊

- 主題：連載實況
- 優先級：P3 暫緩或丟棄

### 不建議原因

- 第 3 集續集內容，缺少可獨立傳播的核心鉤子。
- 大多是探索與操作過程，不適合短片重製。

### 需要查證或補足

- 若要做，需重新包裝成「Dungeon Hack 為什麼值得懷舊玩家回頭」。

### 一句話判斷

不投入剪輯資源。

---

## #14 Raccoin High Scores Explained

### 基本資訊

- 主題：高分數 E 記法教學
- 優先級：P3 暫緩或丟棄

### 不建議原因

- 太工具型，除非頻道已有 Raccoin 玩家受眾。
- 缺少遊戲媒體大眾鉤子。

### 需要查證或補足

- 若做，需搭配遊戲本體介紹。

### 一句話判斷

不單做。

---

## #23 Unravel the Mysteries: Digimon Story Stranger!

### 基本資訊

- 主題：Digimon 版本資訊重複
- 優先級：P3 暫緩或丟棄

### 不建議原因

- 與 #17 高度重複。
- 單獨製作會稀釋 Digimon 主線內容。

### 需要查證或補足

- 內容可併入 #17。

### 一句話判斷

合併，不單做。

---

## #32 Saros Review | Is it worth it at Full Price?!

### 基本資訊

- 主題：疑似標題與字幕錯配
- 優先級：P3 暫緩或丟棄

### 不建議原因

- 標題寫 Saros，但字幕內容提到 Souldiers / Returnal，疑似資料錯配。
- 事實基礎不穩，不適合進入製作。

### 需要查證或補足

- 必須先確認影片實際主題。

### 一句話判斷

暫緩。

---

## #37 The US is Going After VPNs Now

### 基本資訊

- 主題：VPN / Utah 年齡驗證法
- 優先級：P3 暫緩或丟棄

### 不建議原因

- 非遊戲主題，偏科技法規。
- 需要高度法律查證，製作成本與頻道核心不匹配。

### 需要查證或補足

- 若頻道要做科技法規，需查 Utah SB 73 原文與法律分析。

### 一句話判斷

遊戲媒體頻道不做。

---

# 總結

## 優先製作路線

1. 先做 `007 First Light`：最大眾、最好包裝、最適合短片。
2. 接著做 `Oblivion Remastered`：爭議性與留言潛力最高。
3. 第三做 `Digimon Storytime Stranger`：整合 #17、#24、#25、#29，做購買指南。

## 不建議拆散的素材

- Digimon：#17 為主，#24、#25、#29、#4 作補充，#23 丟棄。
- Dead as Disco：#9 為主，#11、#38 作補充。
- Five More Minutes：#1 與 #10 合併。
- Match Morphosis：#15 與 #16 合併。

## 發布前查證清單

- 官方標題與平台。
- 發售日、版本、售價、預購內容。
- Steam / GOG 折扣是否仍有效。
- Steam 評價、更新紀錄、patch notes。
- 官方 trailer、press kit、Steam 頁可用素材。
