# 拾光家 · 家庭资料库（`data/`）说明

> 虚构演示资料，不构成医疗建议。所有人物、电话、邮箱、地址、医疗与订单信息均为课程设计虚构，仅用于演示；邮箱统一使用保留域名 `example.com`，电话使用 `0000` 虚构号段。

本目录是「拾光家」家庭生活小助手的**家庭资料库与首页配置**，是 RAG 入库、成员卡片、首页日程和快捷提问的直接数据来源。内容依据 `../docs/FAMILY_CANON.md`（唯一事实来源）编写，章节结构与 `../docs/API_CONTRACT.md` 对齐，包含 **12 章 / 28 节** 的手册正文、**5 位成员** 的结构化资料，以及后端首页使用的周日程、缴费提醒规则、纪念日、快捷提问和天气兜底。

---

## 1. 文件清单

| 文件 | 类型 | 说明 |
| --- | --- | --- |
| `family_handbook.md` | Markdown 原文 | 《拾光家·家庭生活手册》主可读原文，也是 RAG 入库的源文档。当前**中文汉字 10,889 个**（含标题；正文不含标题行 10,469 个），共 12 章 28 节。 |
| `family_handbook.json` | 结构化索引 | 由 md 机械拆分生成：`family_name / version / source / disclaimer / chapters[]`，每章 `{id, number, title, sections[]}`，每节 `{id, title, content, tags}`；`content` 与 md 正文逐字一致。 |
| `family_members.json` | 成员数据 | `family_name / version / members[]`，5 位成员（dad / mom / child / grandpa / grandma）的完整资料。 |
| `home_config.json` | 首页配置 | 后端 `/api/home` 所需：`weekly_schedule`、`upcoming_rules`、`anniversaries`、`quick_prompts`、`today_weather_fallback`，并附 `daily_medications`、`health_checks` 两个可选补充。 |
| `build_handbook_json.py` | 生成脚本 | 从 `family_handbook.md` 解析标题与正文，结合脚本内 `TAGS` 标签表，生成/覆盖 `family_handbook.json`。仅用标准库。 |
| `validate_data.py` | 校验脚本 | 仅用标准库的全量校验：字数、禁词、JSON 合法性与结构、md↔json 对应、关键事实、14 条测试口径、home 配置与规则日期计算。运行后写入 `validation_report.txt`。 |
| `validation_report.txt` | 校验报告 | 最近一次 `validate_data.py` 的输出（自动生成、可覆盖）。 |
| `README.md` | 文档 | 本说明。 |

当前交付统计（以 `validation_report.txt` 为准）：**12 章、28 节、5 位成员、18 条 upcoming 规则（11 条周期 + 7 条一次性）、6 条纪念日、6 条快捷提问**；中文正文 10,889 个汉字，处于 10,000–12,000 目标区间。

---

## 2. 事实来源、虚构声明与内容边界

- **唯一事实来源**：`../docs/FAMILY_CANON.md`（张先生一家 · 设定与事实基准）。手册、成员 JSON、首页配置里的姓名、日期、电话、金额、药名、型号、订单号与规则，全部以 canon 为准；`validate_data.py` 用 `MANDATORY_FACTS`、`EXPECTED_MEMBERS`、规则日期计算等逐项复核。
- **虚构声明**：手册首部、`family_handbook.json.disclaimer`、`validation_report.txt` 与本文件均注明“虚构演示资料，不构成医疗建议”。手册正文也写有“手册内容仅作为家庭内部提醒”。
- **隐私与安全**：只使用 canon 中的虚构姓名与联系方式；邮箱统一为 `example.com`，手机号为 `138-0000-xxxx` 等 `0000` 段，座机为 `0311-0000-xxxx`，订单、航班、住址均为课程演示虚构。请勿替换为任何真实个人、医疗或订单信息。
- **库外内容**：资料库只覆盖家庭生活事务，刻意不写与家庭成员、生活事务无关的库外话题；遇到资料库以外的提问，后端 RAG 应返回 fallback，不编造答案。手册、结构化数据、README 中不应出现任务列出的禁词。
- **医学边界**：药名、剂量、频次、漏服与就医提示均按 canon 原文整理；手册中的健康内容只是家庭提醒，用药与就医以医生、药师和药品说明书为准。

---

## 3. 手册结构（`family_handbook.md` ↔ `family_handbook.json`）

### 3.1 Markdown 约定

```text
# 拾光家·家庭生活手册
（导语与虚构声明）

## 第一章 家庭成员与通讯录      ← 章：## 第X章 章题目
### 1.1 家庭成员一览            ← 节：### X.Y 节题目
（本节正文，可为段落、列表、表格）

### 1.2 成员偏好与相处约定
...
```

- 只使用三级标题：`#` 总标题、`## 第X章`、`### X.Y`；章与第一个小节之间、以及各节之间不放未归属的正文。
- 全篇 12 章、28 节；节编号连续（`1.1`…`12.1`），与章号对应。
- 正文按“生活场景”分散组织：答案不集中堆在一个问答区，而是落在对应小节；关键药名、型号、电话、金额、日期在相关章节与交叉引用处重复出现，便于向量召回与重排。

### 3.2 章节与小节总览

| 章 | chapter id | 章题目 | 小节 |
| --- | --- | --- | --- |
| 第一章 | `ch-01` | 家庭成员与通讯录 | 1.1 家庭成员一览；1.2 成员偏好与相处约定；1.3 亲属联络、纪念日与社区信息 |
| 第二章 | `ch-02` | 常用药品与用药说明 | 2.1 家庭药箱、就医与医保；2.2 张爷爷的降压药；2.3 王奶奶的降糖药与过敏史；2.4 李婉清的花粉过敏；2.5 张小雨的退烧药与芒果过敏 |
| 第三章 | `ch-03` | 缴费、账单与家庭预算 | 3.1 固定缴费日历；3.2 水电气与物业缴费说明；3.3 家庭月度预算与记账 |
| 第四章 | `ch-04` | 家电保修与维修 | 4.1 家电保修档案；4.2 报修流程与养护日历 |
| 第五章 | `ch-05` | 孩子学校与兴趣班 | 5.1 学校、班级与接送安排；5.2 钢琴课、足球社团与假期安排 |
| 第六章 | `ch-06` | 寒假旅行：西双版纳亲子五日游 | 6.1 行程、交通与住宿；6.2 预算、预订与行前待办；6.3 行李、药品与注意事项 |
| 第七章 | `ch-07` | 一周菜单与家常菜谱 | 7.1 番茄牛腩；7.2 清蒸鲈鱼、香菇鸡汤与虾仁蒸蛋；7.3 蒜蓉西兰花、小米南瓜粥与一周菜单 |
| 第八章 | `ch-08` | 家务分工与家庭规则 | 8.1 做饭、洗碗与日常分工；8.2 家庭会议、生活服务与出门检查 |
| 第九章 | `ch-09` | 家庭安全与应急 | 9.1 燃气、火情与用电安全；9.2 老人跌倒、异物窒息与应急联络 |
| 第十章 | `ch-10` | 家庭网络与智能设备 | 10.1 家庭网络与智能设备 |
| 第十一章 | `ch-11` | 重要资料与信息安全 | 11.1 重要资料、密码与备份 |
| 第十二章 | `ch-12` | 家庭活动与年度计划 | 12.1 固定活动、年度关键词与 2027 年目标 |

### 3.3 JSON 结构与字段

```json
{
  "family_name": "张先生一家",
  "version": "1.0.0",
  "source": "family_handbook.md",
  "disclaimer": "本手册为虚构演示资料，不构成医疗建议，仅作为家庭内部提醒；……",
  "chapters": [
    {
      "id": "ch-01",
      "number": "第一章",
      "title": "家庭成员与通讯录",
      "sections": [
        {
          "id": "1.1",
          "title": "家庭成员一览",
          "content": "张先生一家有五口人：……",
          "tags": ["家庭成员", "通讯录", "出生日期", "职业", "联系电话"]
        }
      ]
    }
  ]
}
```

- `chapter.id`：`ch-01`…`ch-12`；`chapter.number`：`第一章`…`第十二章`；`chapter.title` 与 md 章题目逐字一致。
- `section.id`：`1.1`…`12.1`；`section.title` 不带编号，与 md 的三级标题去掉编号后一致。
- `section.content`：该节正文纯文本（不含标题，保留 Markdown 表格/列表写法），与 md 对应正文逐字一致。
- `section.tags`：2–6 个检索关键词（去重），共 146 个；用于向量检索的元数据、来源卡片标签与过滤。
- `source` 指向主可读原文 `family_handbook.md`；`version` 为 `1.0.0`。
- 后端生成 `sources[].section` 时，建议拼接为 `f"{section.id} {section.title}"`（如 `2.2 张爷爷的降压药`），与 `docs/API_CONTRACT.md` 的示例一致。

### 3.4 再生成关系

- **md 是主可读原文，json 是结构化索引**；不要手改 `family_handbook.json`。
- `build_handbook_json.py` 解析 `family_handbook.md`，按小节 id 从脚本内 `TAGS` 取标签后写 json；脚本会检查章数、节编号连续、每节正文非空、标签 2–6 个。
- 修改流程：改 `family_handbook.md` → 如增删小节则同步改 `build_handbook_json.py` 的 `TAGS` → 运行 `build_handbook_json.py` → 运行 `validate_data.py`。
- `validate_data.py` 用独立解析器重新读 md，与 json 逐章逐节比对标题与正文；md 与 json 不一致会明确报错。

---

## 4. `family_members.json`

顶层为 `family_name`、`version`、`members[]`。成员顺序固定为 `dad`、`mom`、`child`、`grandpa`、`grandma`。

| 字段 | 类型 | 说明 |
| --- | --- | --- |
| `id` | string | `dad` / `mom` / `child` / `grandpa` / `grandma`，与 API、`thread_id` 对齐 |
| `role` | string | 爸爸 / 妈妈 / 孩子 / 爷爷 / 奶奶 |
| `name` | string | 张明远 / 李婉清 / 张小雨 / 张建国 / 王秀兰 |
| `avatar` | string | 单字头像：张 / 李 / 雨 / 张 / 王 |
| `color` | string | 品牌主题色（见下表） |
| `tagline` | string | 首页成员卡片一句话 |
| `email` | string | `example.com` 演示邮箱 |
| `phone` | string | `0000` 虚构手机号；小雨为“无（联系家长）” |
| `birthday` | string | `YYYY-MM-DD`，与 canon 一致 |
| `age` | number | 按 2026-12 口径：41 / 39 / 9 / 68 / 66 |
| `occupation` | string | 职业 / 身份（小雨为学校班级） |
| `interests` | string[] | 兴趣与稳定偏好，均可在手册 md 中检索到 |
| `allergies` | string[] | 过敏项：妈妈 `["花粉"]`、小雨 `["芒果"]`、奶奶 `["青霉素类抗生素"]`，其余为空数组 |
| `thread_id` | string | 默认与 `id` 相同；新会话可另生成 thread，长期记忆仍按 `member_id` 关联 |
| `dietary_notes` | string | 附加：饮食忌口 / 注意事项（如小雨不吃香菜、爷爷少盐） |
| `health_notes` | string | 附加：健康摘要（用药、监测、过敏），与手册对应小节一致 |

| id | 姓名 | avatar | color | 色系 |
| --- | --- | --- | --- | --- |
| `dad` | 张明远 | 张 | `#D86F45` | 赤陶橙 |
| `mom` | 李婉清 | 李 | `#C97B84` | 玫瑰 |
| `child` | 张小雨 | 雨 | `#E7B15F` | 暖金 |
| `grandpa` | 张建国 | 张 | `#213C33` | 森林绿 |
| `grandma` | 王秀兰 | 王 | `#8FA897` | 鼠尾草绿 |

> `/api/members` 的成员卡片直接取 `id / role / name / avatar / color / tagline / thread_id / email`；`profile_count` 由后端按长期记忆条数补上。`phone`、`birthday`、`age`、`occupation`、`interests`、`allergies` 可用于成员详情、记忆初始化与 RAG 元数据。

---

## 5. `home_config.json`（后端首页配置）

所有日期按 `Asia/Shanghai` 计算；基准演示日为 **2026-12-28（周一）**，与 `docs/API_CONTRACT.md` 的 `/api/home` 示例一致。JSON 中不含“今天”的硬编码日期，由后端运行时计算。

### 5.1 顶层字段

| 字段 | 说明 |
| --- | --- |
| `family_name` / `version` | 张先生一家 / 1.0.0 |
| `timezone` | `Asia/Shanghai` |
| `weekday_order` | `["monday", …, "sunday"]`；Python 取当天：`weekday_order[date.today().weekday()]` |
| `weekday_labels` | `monday`→周一 … `sunday`→周日 |
| `weekly_schedule` | 按星期分组的每周日程模板；周一至周日各 4 条，共 28 条 |
| `daily_medications` | 可选补充：3 条每日服药提醒（覆盖奶奶 19:30 晚间剂量） |
| `health_checks` | 可选补充：2 条监测提醒（爷爷周一/三/五 08:00；奶奶每日 06:30–07:00） |
| `upcoming_rules` | 缴费、复诊、家庭会议/家庭日、年度体检、家长会、寒假、旅行待办等 18 条规则 |
| `anniversaries` | 5 位成员生日 + 父母结婚纪念日，共 6 条 |
| `quick_prompts` | 首页快捷提问 6 条，字段与 `/api/home.quick_prompts` 对齐 |
| `today_weather_fallback` | 天气工具不可用时的兜底，字段与 `/api/home.today_weather` 对齐 |

### 5.2 `weekly_schedule`

```json
"monday": [
  {"time": "07:30", "title": "爷爷早餐后服降压药", "tag": "用药", "member_id": "grandpa", "status": "todo"},
  {"time": "08:00", "title": "奶奶早餐后服二甲双胍", "tag": "用药", "member_id": "grandma", "status": "todo"},
  {"time": "16:10", "title": "接小雨放学", "tag": "接送", "member_id": "child", "status": "todo"},
  {"time": "19:00", "title": "作业辅导", "tag": "学习", "member_id": "child", "status": "todo"}
]
```

- 每个条目字段固定为 `time`（`HH:MM`）、`title`、`tag`、`member_id`、`status`。`status` 模板值均为 `todo`；后端可按当前时间与完成记录改为 `done`（`docs/API_CONTRACT.md` 示例中 07:30 为 `done`、16:10 为 `todo`）。
- `member_id` 取该事项的“对象成员”，与 API 示例保持一致：接小雨 / 作业 / 钢琴课 → `child`；老人服药 → `grandpa` / `grandma`；大扫除 / 买菜 → `mom`；对账 → `dad`。全员事项可在 UI 上按 `tag` 展示。
- 每日关键安排：
  - 每天 07:30 爷爷早餐后服降压药（7 天）；周一、二、四、五、六、日 08:00 奶奶早餐后服二甲双胍（周三早晨由 `daily_medications` 补足）。
  - 周一 / 二 / 四 16:10 接小雨放学、19:00 作业辅导；周五 15:40 接小雨、16:30 校园足球社团。
  - **周三完整链路**：16:40 爷爷接小雨（17:10 妈妈送琴行）→ 17:30 钢琴课（博雅琴行 3 楼 302 琴房）→ 18:30 爸爸从琴行接小雨；早上 07:30 爷爷服药。
  - 周六 09:00 家庭大扫除、19:00 周六晚餐（爸爸下厨）；周日 09:00 买菜与准备一周水果、20:00 爸爸本周对账。
- 取当天日程：`home["weekly_schedule"][home["weekday_order"][date.today().weekday()]]`。若还需展示奶奶 19:30 的二甲双胍、爷爷周一/三/五 08:00 测血压和奶奶 06:30–07:00 空腹血糖，可读取 `daily_medications` / `health_checks` 合并展示，或直接忽略这两个可选字段。

### 5.3 `upcoming_rules`

共 18 条：11 条周期规则 + 7 条一次性日期。字段：

| 字段 | 说明 |
| --- | --- |
| `id` | 规则唯一 id（见下表） |
| `title` | 待办 / 账单标题；`property-parking-fee` 另有 `title_template` |
| `tag` | 前端标签，如 水费 / 电费 / 燃气 / 物业 / 通讯 / 宽带 / 学校 / 健康 / 家庭 / 旅行 |
| `amount` | 金额字符串（两位小数，如 `"540.00"`）或 `null`（按账单 / 无固定金额） |
| `member_id` | 负责人 / 关联成员 |
| `rule` | 人类可读规则；一次性条目带 `date` 时可为 `null` 或“某日前完成”的补充说明 |
| `schedule` | 周期规则的计算参数（见下）；一次性条目无此字段 |
| `date` | 一次性条目的 `YYYY-MM-DD`；周期规则为 `null` |
| `time` / `location` | 可选：具体时间、地点 |
| `note` | 补充说明（户号、电话、金额构成、注意事项） |
| `title_template` | 仅物业费：`"物业费 · {year} 年{quarter_name}"`；`{quarter_name}` 取 `第一季度`…`第四季度` |

`schedule.frequency` 取值与含义（星期名一律小写 `monday`…`sunday`，`monday=0`）：

| frequency | 参数 | 例子 | 计算含义 |
| --- | --- | --- | --- |
| `monthly` | `day` | `{"frequency":"monthly","day":10}` | 每月第 `day` 日；当月天数不足时取月末（如 2 月按 28/29 日） |
| `quarterly` | `months[]`, `day` | `{"frequency":"quarterly","months":[1,4,7,10],"day":10}` | 指定月份的第 `day` 日 |
| `monthly_last_weekday` | `weekday`, `time?` | `{"frequency":"monthly_last_weekday","weekday":"friday","time":"08:30"}` | 每月最后一个指定星期几 |
| `monthly_first_weekday` | `weekday`, `time?` | `{"frequency":"monthly_first_weekday","weekday":"sunday","time":"19:30"}` | 每月第一个指定星期几 |
| `yearly` | `month`, `day` | `{"frequency":"yearly","month":10,"day":1}` | 每年指定月日 |

规则清单（锚点 `2026-12-28` 计算出的下一次日期，已由 `validate_data.py` 验证）：

| id | 事项 | 规则 / 日期 | 下一次（锚点 2026-12-28） |
| --- | --- | --- | --- |
| `water-bill` | 水费 | 每月 10 日前缴上月水费 | 2027-01-10 |
| `electricity-bill` | 电费 | 每月 15 日前缴上月电费 | 2027-01-15 |
| `gas-bill` | 燃气费 | 每月 20 日前缴上月燃气费 | 2027-01-20 |
| `property-parking-fee` | 物业费及车位管理费（540.00 元） | 每季度首月（1/4/7/10 月）10 日前 | 2027-01-10 |
| `phone-plan` | 张明远手机套餐（129.00 元） | 每月 28 日自动扣款 | 2026-12-28 |
| `broadband` | 联通宽带 | 每月 30 日前自动扣款 | 2026-12-30 |
| `school-meal` | 小雨学校餐费 | 每月 1–5 日（`day=5` 为截止日） | 2027-01-05 |
| `grandpa-followup` | 爷爷复诊续方 · 李静医生 | 每月最后一个周五 08:30 | 2027-01-29 |
| `family-meeting` | 家庭会议 | 每月第一个周日 19:30，客厅 | 2027-01-03 |
| `family-day` | 家庭日 | 每月最后一个周日 | 2027-01-31 |
| `annual-checkup` | 全家年度体检 | 每年 10 月 | 2027-10-01 |
| `parent-meeting-2027` | 小雨家长会 | `date: 2027-01-08` 18:30 | 一次性 |
| `winter-break-start` | 小雨寒假开始 | `date: 2027-01-24` | 一次性 |
| `travel-insurance` | 购买旅游意外险（旅行待办） | `date: 2027-01-25`（25 日前） | 一次性 |
| `travel-tickets` | 预订景区门票（旅行待办） | `date: 2027-01-26`（26 日前） | 一次性 |
| `travel-car` | 确认当地包车（旅行待办） | `date: 2027-01-28` | 一次性 |
| `travel-departure` | 寒假旅行出发 · 西双版纳亲子 5 日游 | `date: 2027-01-30`，08:10，amount 20000.00 | 一次性 |
| `winter-break-end` | 寒假结束 · 新学期开学 | `date: 2027-02-22` | 一次性 |

**与 `/api/home.upcoming` 对齐方式**：后端对每条规则算出下一次（或一次性）日期后，补充 `date`（ISO，如 `2027-01-10`）、`date_label`（如 `1月10日`）、`days_left`（`(date - today).days`）、`urgency`（`soon | normal`）；`title`、`tag`、`amount` 可直接取。`docs/API_CONTRACT.md` 示例中物业费 `days_left=13` 仍为 `soon`，可参考该口径把 `0 ≤ days_left ≤ 14` 视为 `soon`；`bills_due_soon` 可统计 7 天内到期的缴费类规则（锚点 2026-12-28 下为 2 条：手机套餐 12-28、宽带 12-30）。上述阈值是建议实现，可按产品实际调整。

### 5.4 `anniversaries`

6 条年周期纪念日：`id`、`title`、`member_id`、`date`（生日为出生年份，结婚纪念日为 2011-05-20）、`month`、`day`、`recurring: "yearly"`、`next_date`（相对 2026-12-28 的下一次 2027 年日期）、`note`。

| id | 事项 | 月 / 日 | next_date |
| --- | --- | --- | --- |
| `dad-birthday` | 爸爸生日 | 10 / 16 | 2027-10-16 |
| `mom-birthday` | 妈妈生日 | 5 / 8 | 2027-05-08 |
| `child-birthday` | 小雨生日 | 9 / 2 | 2027-09-02 |
| `grandpa-birthday` | 爷爷生日 | 8 / 20 | 2027-08-20 |
| `grandma-birthday` | 奶奶生日 | 11 / 3 | 2027-11-03 |
| `parents-wedding-anniversary` | 爸爸妈妈结婚纪念日 | 5 / 20 | 2027-05-20 |

家庭会议与家庭日属于每月周期事项，放在 `upcoming_rules`（`family-meeting`、`family-day`），不重复放进纪念日。

### 5.5 `quick_prompts`（6 条）

字段与 `/api/home.quick_prompts` 一致：`label`、`prompt`、`hint`、`icon`、`member_id`；`icon` 限定为 API 约定枚举 `sunny | cloudy | rain | snow | umbrella | pill | book | receipt | sparkles | mail | calendar`。

| 主题 | label | prompt | hint | icon | member_id |
| --- | --- | --- | --- | --- | --- |
| 天气 | 明天要带伞吗？ | 明天石家庄天气怎么样？要不要带伞？ | 天气与出行 | `umbrella` | `dad` |
| 爷爷降压药 | 爷爷的降压药怎么吃？ | 爷爷的降压药怎么吃？ | 用药与健康 | `pill` | `grandpa` |
| 缴费 | 这个月还有哪些账单？ | 这个月还有哪些账单要交？ | 账单与缴费 | `receipt` | `dad` |
| 旅行 | 寒假旅行怎么安排？ | 寒假旅行去哪里？一共几天？预算多少？ | 旅行计划 | `sparkles` | `dad` |
| 番茄牛腩 | 番茄牛腩怎么做？ | 番茄牛腩怎么做？爸爸能吃吗？ | 家常菜谱 | `book` | `mom` |
| 给妈妈发提醒邮件 | 给妈妈发提醒邮件 | 给妈妈发一封邮件，提醒她周三 17:10 送小雨去博雅琴行上钢琴课。 | 邮件通知 | `mail` | `mom` |

> 邮件的收件地址由后端按 `member_id=mom` 从 `family_members.json` 取 `li.wanqing@example.com`；演示默认 `EMAIL_MODE=dry_run`，不真正发信。首次使用前可按需替换 prompt 里的提醒内容，但请保持 `member_id` 与主题对应。

### 5.6 `today_weather_fallback`

```json
{
  "city": "石家庄",
  "condition": "晴",
  "temp_low": -3,
  "temp_high": 6,
  "advice": "早晚温差大，出门加一件外套",
  "icon": "sunny"
}
```

字段与 `/api/home.today_weather` 完全一致；当天气工具不可用或返回空时作为兜底。`icon` 属于 API 枚举。

---

## 6. 测试口径映射（canon 第 13 节，原文编号 1–14）

> 说明：canon 第 13 节实际列出 **14 条编号问题（1–14）**；任务描述中的“13 条”按该节理解。本资料库 **14 条全部覆盖**，并在 `validate_data.py` 的 `TEST_CASES` 中逐条要求关键词在原文及对应小节命中。答案分散在各章，不设集中问答区。

| # | 问题摘要 | 主要命中章节 | 关键事实（示例） |
| --- | --- | --- | --- |
| 1 | 老人的降压药怎么吃？ | 2.2 张爷爷的降压药 | 苯磺酸氨氯地平片 5mg/片，每次 1 片、每日 1 次、早餐后约 07:30 整片吞服；漏服不可一次两片；每周一、三、五 08:00 测血压；每月最后一个周五复诊 |
| 2 | 奶奶的降糖药怎么吃？她有什么药物过敏？ | 2.3 王奶奶的降糖药与过敏史 | 二甲双胍片 0.5g/片，每次 1 片、每日 2 次、早餐后和晚餐后半小时；青霉素类抗生素过敏 |
| 3 | 孩子发烧了退烧药怎么用？ | 2.5 张小雨的退烧药与芒果过敏 | 布洛芬混悬液 20mg/ml；≥38.5℃ 或明显不适；5–10mg/kg/次，30kg 约 7.5–15ml；间隔 ≥6 小时，24 小时 ≤4 次 |
| 4 | 妈妈对什么过敏？春天要注意什么？ | 2.4 李婉清的花粉过敏 | 花粉过敏（3–5 月为主）；氯雷他定片 10mg 每晚 1 次；生理盐水洗鼻；口罩、护目镜；回家换外衣、洗脸、清洗鼻腔 |
| 5 | 电费每月几号交？户号是什么？ | 3.1 固定缴费日历；3.2 水电气与物业缴费说明 | 每月 15 日前缴上月电费；户号 HE-0000-2203；网上国网 App / 微信；95598 |
| 6 | 物业费什么时候交？一个季度多少钱？ | 3.1；3.2 | 每季度第一个月 10 日前；物业费 360 元/季度 + 车位管理费 180 元/季度 = 540 元/季度；2027 年第一季度截止 2027-01-10 |
| 7 | 孩子周三有什么安排？几点上钢琴课？ | 5.1 学校、班级与接送安排；5.2 钢琴课、足球社团与假期安排 | 周三 16:10 放学，16:40 爷爷接，17:10 妈妈送琴行，17:30–18:30 钢琴课（博雅琴行裕华万达店 3 楼 302 琴房，陈老师），18:30 爸爸接回 |
| 8 | 洗衣机坏了打什么电话？ | 4.1 家电保修档案；4.2 报修流程与养护日历 | 小天鹅售后 400-822-8228；TG100V88WMUIADY5；整机已过保、电机保修 10 年；先拍铭牌型号、记工单号 |
| 9 | 冰箱还在保修期吗？ | 4.1 家电保修档案 | 海尔 BCD-501WGHFD14S9U1；2024-11-11 购买；整机 3 年至 2027-11-10、压缩机 10 年；售后 400-699-9999 |
| 10 | 寒假旅行去哪里？一共几天？预算多少？ | 6.1 行程、交通与住宿；6.2 预算、预订与行前待办 | 西双版纳亲子 5 日游；2027-01-30 至 2027-02-03，5 天 4 晚；总预算 20,000 元（18,600 + 机动 1,400）；机票、酒店、接送机已订 |
| 11 | 番茄牛腩怎么做？爸爸能吃吗？ | 7.1 番茄牛腩 | 牛腩 500g、番茄 3 个、土豆 1 个、番茄酱 2 汤匙等；小火炖 50 分钟再加土豆与剩余番茄炖 15 分钟，约 75 分钟；全程不放辣椒，爸爸能吃；爷爷少盐 |
| 12 | 燃气泄漏怎么办？ | 9.1 燃气、火情与用电安全 | 关闭灶前阀和燃气总阀、轻开门窗；不开关电器、不用手机、不点火；到室外拨 0311-0000-5678；危险时拨 119 |
| 13 | 家庭 WiFi 密码是多少？ | 10.1 家庭网络与智能设备 | `ShiguangHome` / `Family2026!`；访客 `Shiguang-Guest` / `Welcome2026` |
| 14 | 小雨对什么过敏？她不吃什么？ | 1.2 成员偏好与相处约定；2.5 张小雨的退烧药与芒果过敏 | 芒果过敏；不吃香菜；最喜欢番茄牛腩 |

`validation_report.txt` 会逐条打印 `T01…T14` 的关键词命中数与所属小节；`PASS` 表示全部关键词既在全文命中、也在对应小节内命中。

---

## 7. 再生成与校验命令

环境：Python 3.10+（仅标准库，无需安装第三方包）。在 `data/` 目录下执行：

> 编码说明：本目录所有文本文件（含 `validation_report.txt`）均为 **UTF-8 无 BOM**。Windows PowerShell 5.1 若直接 `Get-Content` 可能按系统 ANSI 代码页显示为乱码，请用 `Get-Content validation_report.txt -Encoding UTF8`、`chcp 65001` 后查看，或直接运行 `python -X utf8 validate_data.py`；用 Python 读取时统一指定 `encoding="utf-8"` 即可。

```powershell
cd "01.项目源码\family-life-assistant\data"

# 1) 由 md 重新生成 family_handbook.json（覆盖写）
python -X utf8 build_handbook_json.py

# 2) 全量校验，并覆盖写 validation_report.txt
python -X utf8 validate_data.py
```

- 成功时终端末尾显示 `结果：全部通过（PASS）`，进程退出码为 `0`；失败时列出 `[FAIL]` 项并返回非 0。
- `validation_report.txt` 含：文件清单与 SHA-256 短指纹、中文字符计数（全文/正文）、禁词扫描、JSON 合法性、成员字段与色值、12 章 28 节 md↔json 对应、关键事实与重复次数、14 条测试口径、`home_config` 的规则日期计算（锚点 2026-12-28）、README 与脚本自检。
- 若只改 `family_handbook.md` 的文字（不改标题/小节增删），只需运行第 1、2 步；若新增或调整小节，请同时更新 `build_handbook_json.py` 里的 `TAGS`。
- 校验脚本只读取本目录数据，不会联网；校验报告由脚本覆盖写，请勿手工编辑。

### 7.1 校验项速览

| 校验 | 判定 |
| --- | --- |
| 中文字符数 | 全文 ≥ 8000 且正文（不含标题行）≥ 8000；当前 10,889 / 10,469，处于 10,000–12,000 目标区间 |
| 禁词 | 6 类禁词在 md、3 个数据 JSON、README、生成脚本中 0 命中 |
| JSON | 3 个数据 JSON 均为合法 UTF-8、无 BOM、无重复键 |
| 成员 | 5 位成员、14 个必需字段 + 2 个附加字段；身份/生日/年龄/职业/偏好/过敏/色值/虚构联系方式与 canon 一致 |
| 结构 | 12 章 28 节；`ch-01…ch-12`、`1.1…12.1` 连续；每节 tags 2–6 个；md 与 JSON 逐字一致 |
| 事实 | 11 组关键事实字符串全部在 md 与 JSON 中命中；27 个关键实体/数字/日期/药名/型号/电话/金额重复 ≥2 次 |
| 测试口径 | 14/14 条全部命中，且关键词落在对应小节 |
| 首页配置 | 周一至周日各 4 条；关键日程；18 条 upcoming 规则与 11 条周期规则日期计算；6 条纪念日；6 条快捷提问；天气兜底字段 |
| 文档 | README 覆盖文件清单、结构、home 配置、测试映射与再生成/校验命令 |

> 当前实际通过项数与逐项明细见 `validation_report.txt`。

---

## 8. 与后端/前端对接的提示

- **RAG 入库**：以 `family_handbook.md` 为源（`TextLoader` → `RecursiveCharacterTextSplitter(chunk_size=300, chunk_overlap=100)` 等，具体以项目实现为准）；也可直接遍历 `family_handbook.json` 的 `chapters[].sections[]` 按节构建文档，`content` 作为正文、`id + title` 作为来源标题、`tags` 写入元数据。`docs/API_CONTRACT.md` 的 `chunk_count=66` 为示例值，实际 chunk 数由切分参数与入库结果决定；`chapter_count=12`、`section_count=28` 与本目录一致。
- **成员**：`family_members.json.members` 即 5 位成员；`avatar` 单字、`color` 主题色、`tagline` 可直接用于成员卡片；`thread_id` 默认等于 `id`。
- **首页**：`weekly_schedule[weekday]` → `today_schedule`；`upcoming_rules` 计算下一次日期 → `upcoming`；`quick_prompts`、`today_weather_fallback` 可原样返回。`daily_medications` 与 `health_checks` 为可选补充，按需合并进 `today_schedule`。
- **日期与金额**：所有日期使用 ISO `YYYY-MM-DD`（配置内）与中文日期（手册内）两种写法；金额均为字符串（如 `"540.00"`、`"20000.00"`），前端按需格式化。
- **不改写事实**：若后端/前端需要展示新字段，优先从现有 JSON 派生；涉及新家庭事实时先更新 `docs/FAMILY_CANON.md`，再同步本目录并重新校验。

---

## 9. 修改与维护约定

1. `docs/FAMILY_CANON.md` 是唯一事实来源；本目录任何事实性内容变更都必须先在 canon 中确认，不允许在手册里“顺手”改数字或日期。
2. 所有人物、电话、邮箱、地址、医疗与订单信息保持虚构；邮箱只用 `example.com`，电话只用 `0000` 段；不写真实个人或医疗信息。
3. 不在本目录出现与家庭资料无关的库外内容（含任务列出的禁词）；新增小节时同步检查 `validate_data.py` 的禁词扫描。
4. 手册正文修改后：运行 `build_handbook_json.py` → `validate_data.py`；直到 `validation_report.txt` 显示全部通过。
5. 不在 `family_handbook.json` 中手写正文；需要改正文时只改 md，再重建。
6. `home_config.json` 中若改规则，请同步更新 `validate_data.py` 的预期表（`EXPECTED_NEXT_OCCURRENCE`、`EXPECTED_ONEOFF_DATES` 等）并重新运行校验。

---

*本资料库为「拾光家」课程设计虚构演示数据；手册内容仅作为家庭内部提醒，不构成医疗建议。*
