"""离线演示（LLM_MODE=scripted）的确定性 RAG 回答器。

真实模式由 ChatOpenAI 根据同一份检索上下文生成回答；离线模式没有 API Key，
因此用“受证据约束的演示回答模板”代替大模型，方便课程设计在无外网 / 无 Key
环境下复现完整链路。它不是生产回答生成器，也不会在 openai 模式被调用。

关键约束：每个模板都带有 evidence 关键词，只有这些关键词确实出现在本次
检索到的 <context> 中才允许输出；否则一律返回固定拒答，避免“脚本硬编码答案”。
"""

from __future__ import annotations

import html as _html
import re
from dataclasses import dataclass
from typing import Iterable

from app.guard import FALLBACK_ANSWER, normalize_for_match


@dataclass(frozen=True)
class DemoAnswer:
    id: str
    patterns: tuple[str, ...]
    evidence: tuple[str, ...]
    answer: str
    min_evidence: int = 2


DEMO_ANSWERS: tuple[DemoAnswer, ...] = (
    DemoAnswer(
        id="grandpa-medication",
        patterns=(
            r"降压药", r"氨氯地平", r"老人.{0,6}(血压|降压)",
            r"(测|量)血压", r"血压.{0,6}(监测|记录|测量|怎么测)",
        ),
        evidence=("苯磺酸氨氯地平", "5mg", "早餐后", "12小时"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：张爷爷服用的是苯磺酸氨氯地平片（5mg/片），每天早餐后约 07:30 服 1 片，"
            "每日 1 次，整片吞服。不要自行停药、减量或加量，服药期间尽量少吃西柚。若漏服，当天想起可尽快补服；"
            "若已接近次日服药时间（不足 12 小时），就跳过当次，次日按原剂量服，不能一次吃两片。"
            "平时每周一、三、五 08:00 测血压并记录；每月最后一个周五 08:30 到社区医院找李静医生复诊续方。"
        ),
    ),
    DemoAnswer(
        id="grandpa-followup",
        patterns=(r"复诊", r"复查", r"续方", r"每月最后一个周五"),
        evidence=("复诊", "续方", "08:30", "最后一个周五"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：张爷爷每月最后一个周五 08:30 到裕华区槐安路社区卫生服务中心找李静医生复诊续方，"
            "2027 年 1 月复诊日是 1 月 29 日（周五）。药盒余量不足 5 天时提前续方；复诊时带上血压记录本和用药清单，"
            "医生调整方案后及时更新药盒标签。"
        ),
    ),
    DemoAnswer(
        id="grandma-medication",
        patterns=(r"降糖药", r"二甲双胍", r"奶奶.{0,8}(糖尿病|血糖|过敏).{0,10}(药|怎么|什么|注意)?"),
        evidence=("二甲双胍", "0.5g", "青霉素", "晚餐后"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：王奶奶服用二甲双胍片（0.5g/片），每天早餐后和晚餐后半小时各服 1 片，每日 2 次，"
            "整片吞服，不要自行停药或改量。她还有青霉素过敏史，就诊或用药前一定要主动告诉医生。"
            "若出现心慌、出汗、手抖等低血糖症状，意识清醒时立即吃约 15g 含糖食物，15 分钟后复测；"
            "意识不清时不要喂食，马上拨打 120。"
        ),
    ),
    DemoAnswer(
        id="child-fever",
        patterns=(r"退烧药", r"发烧.{0,8}(药|怎么办|怎么用)", r"布洛芬"),
        evidence=("布洛芬", "38.5", "6小时", "24小时"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨发热到 38.5℃ 或明显不舒服时，可用布洛芬混悬液（20mg/ml）。"
            "按体重每次 5–10mg/kg；小雨约 30kg，单次约 7.5–15ml，具体以说明书和医生指导为准。"
            "两次间隔不少于 6 小时，24 小时不超过 4 次，用前摇匀。不要与含相同成分的感冒药同服；"
            "若持续高热超过 3 天、精神差、抽搐或反复呕吐，请立即就医。"
        ),
    ),
    DemoAnswer(
        id="mom-allergy",
        patterns=(r"妈妈.{0,8}过敏", r"花粉", r"氯雷他定"),
        evidence=("花粉", "氯雷他定", "生理盐水", "戴口罩"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：李婉清是季节性花粉过敏，春季 3–5 月最明显，表现为打喷嚏、流清涕、鼻痒和眼痒。"
            "症状明显时可服氯雷他定片 10mg，每晚 1 次（遵医嘱），并用生理盐水洗鼻每日 1–2 次。"
            "花粉高峰减少外出，出门戴口罩和护目镜；回家换外衣、洗脸、清洗鼻腔。若出现喘息或呼吸困难，立即就医。"
        ),
    ),
    DemoAnswer(
        id="electricity-bill",
        patterns=(r"电费",),
        evidence=("HE-0000-2203", "每月15日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：电费每月 15 日前缴纳上月费用，户号是 HE-0000-2203。"
            "可以通过“网上国网”App 或微信缴纳；供电服务热线是 95598。建议提前 2 天缴，避免连续欠费被限电。"
        ),
    ),
    DemoAnswer(
        id="water-bill",
        patterns=(r"水费",),
        evidence=("SJZ-0000-1024", "每月10日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：水费每月 10 日前缴纳上月水费，户号是 SJZ-0000-1024。"
            "可通过“石家庄供水”公众号或支付宝生活缴费；欠费咨询电话 0311-0000-2333。"
        ),
    ),
    DemoAnswer(
        id="gas-bill",
        patterns=(r"燃气费",),
        evidence=("RQ-0000-2203", "每月20日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：燃气费每月 20 日前缴纳上月燃气费，户号是 RQ-0000-2203。"
            "可通过“石家庄燃气”公众号或营业厅缴纳；燃气抢修电话 0311-0000-5678。"
        ),
    ),
    DemoAnswer(
        id="property-fee",
        patterns=(r"物业费", r"车位管理费"),
        evidence=("540", "360", "1月10日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：物业费 360 元/季度，车位管理费 180 元/季度，合计 540 元/季度；"
            "每季度第一个月 10 日前缴纳，所以 2027 年第一季度需在 1 月 10 日前缴清。"
            "可在“拾光里物业”小程序缴费，有疑问拨打物业 24 小时值班电话 0311-0000-8888。"
        ),
    ),
    DemoAnswer(
        id="piano-wednesday",
        patterns=(r"钢琴", r"周三.{0,10}(安排|兴趣课|课)"),
        evidence=("17:30", "18:30", "博雅琴行"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨的钢琴课在每周三 17:30–18:30，地点是博雅琴行裕华万达店 3 楼 302 琴房，"
            "钢琴老师是陈老师。周三 16:10 放学后，16:40 爷爷到校门口接，17:10 妈妈送去琴行，18:30 爸爸接回。"
        ),
    ),
    DemoAnswer(
        id="school-routine",
        patterns=(r"几点放学", r"放学.{0,8}(几点|时间)", r"上学.{0,8}(几点|时间)", r"接送.{0,6}(安排|谁)"),
        evidence=("16:10", "16:40", "17:10", "07:40"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨周一至周五 07:40 前到校；周一至周四 16:10 放学，周五 15:40 放学。"
            "周一、二、四、五由爸爸接；周三 16:40 爷爷接回，17:10 妈妈送去琴行，18:30 爸爸从琴行接回。"
        ),
    ),
    DemoAnswer(
        id="teacher-parent-meeting",
        patterns=(r"班主任", r"家长会", r"王静"),
        evidence=("王静", "1月8日", "18:30"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨的班主任兼语文老师是王静老师，电话 138-0000-0201。"
            "期末家长会安排在 2027 年 1 月 8 日（周五）18:30，在三年级（2）班教室，由爸爸参加。"
        ),
    ),
    DemoAnswer(
        id="washing-machine",
        patterns=(r"洗衣机",),
        evidence=("400-822-8228", "TG100V88WMUIADY5"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：洗衣机是小天鹅 TG100V88WMUIADY5，售后电话 400-822-8228。整机 3 年保修已过保，"
            "电机保修 10 年。报修前先拍下故障现象和铭牌型号，拨打售后并记录工单号；"
            "过保维修超过 500 元先在家庭会议讨论。"
        ),
    ),
    DemoAnswer(
        id="fridge-warranty",
        patterns=(r"冰箱",),
        evidence=("2027-11-10", "400-699-9999", "BCD-501WGHFD14S9U1"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：海尔冰箱 BCD-501WGHFD14S9U1 购于 2024-11-11，整机保修 3 年，到 2027-11-10；"
            "压缩机保修 10 年。售后电话 400-699-9999。目前仍在整机保修期内。"
        ),
    ),
    DemoAnswer(
        id="air-conditioner",
        patterns=(r"空调",),
        evidence=("滤网", "400-836-5315"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：格力空调 KFR-35GW/(35592)FNhAa-A1 购于 2022-05-20，整机保修 6 年（至 2028-05-19），"
            "售后电话 400-836-5315。建议每年 5 月和 11 月清洗滤网，遥控器电池每年更换。"
        ),
    ),
    DemoAnswer(
        id="water-heater",
        patterns=(r"热水器",),
        evidence=("400-889-9315", "8年"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：美的燃气热水器 JSQ30-16HCB 购于 2022-09-10，整机保修 8 年（至 2030-09-09），"
            "售后电话 400-889-9315。2025-10-18 已清洗水垢，排烟管每年检查一次，判废年限为 8 年。"
        ),
    ),
    DemoAnswer(
        id="water-purifier",
        patterns=(r"净水器", r"滤芯"),
        evidence=("2027-04-01", "400-100-5678"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小米净水器 MR424-A 的 1 号滤芯已于 2026-10-01 更换，下次更换时间是 2027-04-01；"
            "2 号滤芯预计 2027 年 10 月更换。售后电话 400-100-5678。"
        ),
    ),
    DemoAnswer(
        id="winter-travel",
        patterns=(r"寒假.{0,8}(旅行|旅游|去哪)", r"旅行.{0,8}(计划|预算|几天|去哪)", r"西双版纳"),
        evidence=("西双版纳", "1月30日", "20000", "18600", "5天4晚"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：2027 年寒假安排的是西双版纳亲子 5 日游，1 月 30 日出发、2 月 3 日返回，5 人同行。"
            "预估 18,600 元，另留 1,400 元机动，总预算 20,000 元。机票、酒店和接送机已预订；"
            "记得在 1 月 25 日前买旅游意外险、1 月 26 日前订景区门票，药品要带足 10 天量并随身携带。"
        ),
    ),
    DemoAnswer(
        id="tomato-beef",
        patterns=(r"番茄牛腩", r"牛腩.{0,8}(怎么做|做法)"),
        evidence=("牛腩", "番茄", "土豆", "不放辣椒"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：番茄牛腩用牛腩 500g、番茄 3 个、土豆 1 个、洋葱半个、姜 3 片、番茄酱 2 汤匙。"
            "牛腩焯水后，与洋葱、姜和一半番茄炒香，加热水和番茄酱小火炖 50 分钟；再加土豆和剩余番茄炖 15 分钟，"
            "最后加盐。全程不放辣椒，爸爸和小雨都能吃；爷爷那份少放盐。"
        ),
    ),
    DemoAnswer(
        id="steamed-bass",
        patterns=(r"鲈鱼", r"清蒸鱼"),
        evidence=("8分钟", "鲈鱼"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：清蒸鲈鱼选约 600g 的鲈鱼，水开后大火蒸 8 分钟，关火再焖 2 分钟；"
            "倒掉盘中汤汁，换新鲜葱丝，淋蒸鱼豉油和少许热油。爷爷那份不额外加盐，只滴几滴豉油。"
        ),
    ),
    DemoAnswer(
        id="chicken-soup",
        patterns=(r"香菇鸡汤", r"鸡汤.{0,6}(怎么做|做法)"),
        evidence=("香菇", "红枣", "60分钟"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：香菇鸡汤用鸡半只、干香菇 6 朵、红枣 4 颗、姜 3 片。香菇提前泡发，鸡块焯水，"
            "加足量清水大火煮开后转小火炖 60 分钟，出锅前加盐，不放香菜。"
        ),
    ),
    DemoAnswer(
        id="gas-leak",
        patterns=(r"燃气泄漏", r"燃气.{0,4}漏气", r"煤气.{0,4}泄漏"),
        evidence=("关闭", "通风", "0311-0000-5678"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：发现燃气泄漏，立即关闭灶前阀和燃气总阀，轻开门窗通风；不要开关任何电器、"
            "不要使用手机、不要点火。迅速到室外安全处拨打燃气抢修 0311-0000-5678；有起火或爆炸危险立即拨 119。"
        ),
    ),
    DemoAnswer(
        id="wifi-password",
        patterns=(r"wifi", r"wi-fi", r"无线网", r"上网.{0,4}密码", r"访客网络"),
        evidence=("ShiguangHome", "Family2026", "Shiguang-Guest", "Welcome2026"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：家里 Wi-Fi 名称是 ShiguangHome，密码是 Family2026!；访客网络是 Shiguang-Guest，"
            "密码 Welcome2026。家庭网络为联通 1000M 宽带，路由器在客厅电视柜上。"
        ),
    ),
    DemoAnswer(
        id="child-allergy",
        patterns=(r"小雨.{0,8}过敏", r"芒果过敏", r"孩子.{0,8}(过敏|不吃什么)", r"小雨.{0,6}(不吃|忌口)"),
        evidence=("芒果", "香菜"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨对芒果过敏，吃芒果后可能口周发红、发痒或起皮疹，要避免芒果及含芒果的果汁、"
            "果干和甜品；另外她不吃香菜，最喜欢番茄牛腩。误食后先清水漱口，出现嘴唇肿胀、呼吸困难等要立即拨打 120。"
        ),
    ),
    DemoAnswer(
        id="child-birthday",
        patterns=(r"小雨.{0,6}(几岁|多大|生日|姓名|叫什么)", r"孩子.{0,6}(几岁|多大|生日|姓名|叫什么)"),
        evidence=("张小雨", "2017-09-02"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：孩子叫张小雨，出生于 2017 年 9 月 2 日，今年 9 岁，在裕华区实验小学三年级（2）班。"
            "她的生日是每年 9 月 2 日。"
        ),
    ),
    DemoAnswer(
        id="family-members",
        patterns=(r"家庭成员", r"家里(有|都有)哪些人", r"成员.{0,4}(介绍|信息)", r"一家.{0,4}(有谁|几口人)"),
        evidence=("张明远", "李婉清", "张小雨", "张建国", "王秀兰"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：张先生一家共 5 口人——爸爸张明远（软件工程师）、妈妈李婉清（小学美术教师）、"
            "女儿张小雨（三年级学生）、爷爷张建国（退休中学教师）和奶奶王秀兰（退休会计）。"
            "如果需要某位成员的电话或邮箱，可以继续问我。"
        ),
    ),
    DemoAnswer(
        id="emergency",
        patterns=(r"紧急.{0,4}(电话|联系人)", r"急救电话", r"应急电话", r"报警电话"),
        evidence=("120", "119", "0311-0000-8888"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：急救 120、火警 119、报警 110；物业 24 小时值班 0311-0000-8888；"
            "社区医生李静 0311-0000-1202；姑姑张明霞 139-0000-0301。紧急情况下先确保人身安全，再拨打对应电话。"
        ),
    ),
    DemoAnswer(
        id="family-budget",
        patterns=(r"家庭.{0,4}(预算|月度预算)", r"每月.{0,4}预算", r"应急金"),
        evidence=("10000", "30000", "2000"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：家庭月度总预算是 10,000 元，其中餐饮 3,200 元、孩子教育 1,200 元、储蓄/应急金 2,000 元等；"
            "另有 30,000 元应急金，平时不动用。单笔超过 1,000 元的非必要支出，先在家庭会议讨论。"
        ),
    ),
    DemoAnswer(
        id="chores",
        patterns=(r"家务.{0,4}(分工|值日)", r"谁.{0,8}(洗碗|倒垃圾|做饭)", r"倒垃圾"),
        evidence=("倒垃圾", "洗碗", "浇花"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：做饭由爸爸负责周二、四、六，妈妈负责周一、三、五；洗碗由不做饭的人负责，"
            "小雨摆碗筷擦桌子；爸爸周一、三、五倒垃圾，妈妈周二、四、六倒垃圾；爷爷浇花，奶奶整理药盒。"
        ),
    ),
    DemoAnswer(
        id="express",
        patterns=(r"快递", r"菜鸟驿站"),
        evidence=("菜鸟驿站", "08:30", "21:00"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小区菜鸟驿站位于 3 号楼底商，取件时间是 08:30–21:00，凭取件码取件；"
            "大件快递可打电话送上门，爸爸手机尾号 0101。"
        ),
    ),
    DemoAnswer(
        id="family-meeting",
        patterns=(r"家庭会议", r"家庭日"),
        evidence=("第一个周日", "最后一个周日"),
        min_evidence=1,
        answer=(
            "根据家庭资料库：家庭会议在每月第一个周日 19:30 于客厅召开，聊上月账单、下月安排和小雨的议题；"
            "家庭日在每月最后一个周日，全家一起外出或活动，尽量不看手机。"
        ),
    ),
    DemoAnswer(
        id="birthday-anniversary",
        patterns=(r"生日", r"结婚纪念日", r"纪念日"),
        evidence=("5月20日", "2011", "10月16日", "9月2日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：爸爸生日 10 月 16 日，妈妈 5 月 8 日，小雨 9 月 2 日，爷爷 8 月 20 日，奶奶 11 月 3 日；"
            "爸爸妈妈的结婚纪念日是 2011 年 5 月 20 日。"
        ),
    ),
    DemoAnswer(
        id="trash-sorting",
        patterns=(r"垃圾.{0,4}(分类|投放|怎么扔)", r"垃圾分类"),
        evidence=("厨余", "有害垃圾", "07:00"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小区投放点为 07:00–09:00 和 18:00–20:00；厨余垃圾破袋投放，可回收物压扁，"
            "废电池、过期药、灯管属于有害垃圾，投放红色桶；大件垃圾联系物业预约。"
        ),
    ),
    DemoAnswer(
        id="medicine-cabinet",
        patterns=(r"药箱", r"常备药", r"急救包"),
        evidence=("布洛芬", "碘伏", "创可贴"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：家庭药箱放在客厅高柜第二层并带儿童锁，常备电子体温计、耳温枪、碘伏棉签、创可贴、"
            "无菌纱布、生理盐水、布洛芬混悬液、氯雷他定片、蒙脱石散、口服补液盐Ⅲ和烫伤膏。"
            "每季度第一个周末检查有效期，过期药送到社区有害垃圾回收箱。"
        ),
    ),
    DemoAnswer(
        id="dad-diet",
        patterns=(r"爸爸.{0,8}(不吃|喜欢|口味|饮食|晨跑)", r"爸爸.{0,4}吃什么"),
        evidence=("不吃辣", "晨跑"),
        min_evidence=1,
        answer=(
            "根据家庭资料库：爸爸张明远不吃辣，偏爱清淡家常菜，周末喜欢晨跑；家里做番茄牛腩等菜时全程不放辣椒。"
        ),
    ),
    DemoAnswer(
        id="mom-hobby",
        patterns=(r"妈妈.{0,8}(喜欢|爱好|兴趣)", r"白百合"),
        evidence=("白百合", "烘焙"),
        min_evidence=1,
        answer=(
            "根据家庭资料库：妈妈李婉清喜欢白百合、烘焙和养绿植；因为花粉过敏，家里不摆鲜花，改摆绿植。"
        ),
    ),
    DemoAnswer(
        id="winter-break",
        patterns=(r"寒假.{0,6}(什么时候|几号|开始|开学)", r"开学时间"),
        evidence=("1月24日", "2月22日"),
        min_evidence=2,
        answer=(
            "根据家庭资料库：小雨的寒假从 2027 年 1 月 24 日开始，2 月 22 日开学；寒假作业每天上午完成 40 分钟，阅读打卡不间断。"
        ),
    ),
)


_BLOCK_RE = re.compile(
    r"\[片段(\d+)\]\s*\n章节：([^\n]*)\n小节：([^\n]*)\n内容：(.*?)(?=\n\n\[片段|\Z)",
    re.S,
)


def parse_context_blocks(context: str) -> list[dict[str, str | int]]:
    """解析 RAG 提示词中的上下文块（已做 HTML 反转义，仅用于离线演示匹配）。"""
    blocks: list[dict[str, str | int]] = []
    for m in _BLOCK_RE.finditer(context or ""):
        blocks.append(
            {
                "index": int(m.group(1)),
                "chapter": _html.unescape(m.group(2).strip()),
                "section": _html.unescape(m.group(3).strip()),
                "content": _html.unescape(m.group(4).strip()),
            }
        )
    return blocks


def _match_entry(question: str, entries: Iterable[DemoAnswer] = DEMO_ANSWERS) -> DemoAnswer | None:
    q = question.strip()
    for entry in entries:
        if any(re.search(p, q, re.I) for p in entry.patterns):
            return entry
    return None


def _citations_for(entry: DemoAnswer, blocks: list[dict[str, str | int]]) -> list[int] | None:
    """检查证据是否在上下文中，并返回应引用的片段编号（最多 2 个）。"""
    normalized_blocks = [
        normalize_for_match(str(b["content"])) + normalize_for_match(str(b["section"]))
        for b in blocks
    ]
    all_text = "\n".join(normalized_blocks)
    evidence = [normalize_for_match(x) for x in entry.evidence if x]
    found = [e for e in evidence if e in all_text]
    needed = min(entry.min_evidence, len(evidence))
    if len(found) < needed:
        return None
    scored: list[tuple[int, int]] = []
    for block, text in zip(blocks, normalized_blocks):
        hits = sum(1 for e in found if e in text)
        if hits:
            scored.append((hits, int(block["index"])))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [idx for _, idx in scored[:2]] or None


def compose_scripted_rag_answer(question: str, context: str) -> str:
    """离线演示模式的 RAG 生成：模板 + 证据校验 + 引用编号。

    该函数只会在 LLM_MODE=scripted 时被 ScriptedFamilyChatModel 调用。
    """
    blocks = parse_context_blocks(context)
    if not blocks:
        return FALLBACK_ANSWER
    entry = _match_entry(question)
    if entry is None:
        return FALLBACK_ANSWER
    citations = _citations_for(entry, blocks)
    if not citations:
        return FALLBACK_ANSWER
    cite = "、".join(f"[片段{i}]" for i in citations)
    return f"{entry.answer}（依据：{cite}）"
