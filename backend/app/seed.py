"""内置商业文档及海运提单提取模板。"""

from sqlalchemy.orm import Session

from app.models import Template
from app.services.quantities import UNITS


BUILTIN_TEMPLATES = [
    {
        "id": "tpl_invoice_cn",
        "name": "财务发票 / 电子收据",
        "category": "finance",
        "description": "自动提取增值税发票、商业收据中的购销双方、税号、金额、税额及开票日期，适用于财务报销与自动入账。",
        "system_prompt": (
            "你是一位资深财务单据审核专家。请严格按照目标字段 Schema 从发票或收据中提取结构化信息。"
            "金额请保留两位小数，日期统一格式化为 YYYY-MM-DD，无法辨认或模糊的字段请如实降低 confidence 置信度。"
        ),
        "fields_schema": [
            {
                "key": "invoice_number",
                "label": "发票号码",
                "field_type": "text",
                "required": True,
                "description": "右上角或票头标明的发票号码（通常为 8 位或 20 位数字）",
                "example": "25442000000189324102",
            },
            {
                "key": "issue_date",
                "label": "开票日期",
                "field_type": "date",
                "required": True,
                "description": "发票开具日期，格式 YYYY-MM-DD",
                "example": "2026-10-18",
            },
            {
                "key": "buyer_name",
                "label": "购买方名称",
                "field_type": "text",
                "required": True,
                "description": "购买方（付款抬头）公司全称",
                "example": "星辰云帆科技有限公司",
            },
            {
                "key": "buyer_tax_id",
                "label": "购买方税号",
                "field_type": "text",
                "required": False,
                "description": "购买方统一社会信用代码/纳税人识别号",
                "example": "91440300MA5F8K219X",
            },
            {
                "key": "seller_name",
                "label": "销售方名称",
                "field_type": "text",
                "required": True,
                "description": "销售方（收款开票方）公司全称",
                "example": "智汇云计算服务有限公司",
            },
            {
                "key": "item_summary",
                "label": "主要服务/商品名称",
                "field_type": "text",
                "required": True,
                "description": "货物或应税劳务、服务名称摘要",
                "example": "*信息技术服务*企业级AI算力月度订阅费",
            },
            {
                "key": "amount_excl_tax",
                "label": "不含税金额",
                "field_type": "currency",
                "required": True,
                "description": "合计金额（不含税），仅保留数字",
                "example": "12800.00",
            },
            {
                "key": "tax_amount",
                "label": "税额",
                "field_type": "currency",
                "required": False,
                "description": "合计税额，仅保留数字",
                "example": "768.00",
            },
            {
                "key": "total_amount",
                "label": "价税合计（小写）",
                "field_type": "currency",
                "required": True,
                "description": "价税合计小写总金额，仅保留数字",
                "example": "13568.00",
            },
            {
                "key": "line_items",
                "label": "费用/商品明细表",
                "field_type": "table",
                "required": False,
                "description": "逐行提取票面商品或服务明细（项目名称、数量、单价、金额）",
                "example": "[]",
                "columns": [
                    {"key": "description", "label": "项目名称", "type": "text"},
                    {"key": "qty", "label": "数量", "type": "number"},
                    {"key": "unit_price", "label": "单价", "type": "currency"},
                    {"key": "amount", "label": "金额", "type": "currency"},
                ],
            },
        ],
        "validation_rules": [
            {
                "id": "invoice_math_total",
                "type": "math_sum",
                "name_zh": "价税合计财务勾稽",
                "name_en": "Invoice Total Math Cross-Check",
                "left_keys": ["amount_excl_tax", "tax_amount"],
                "right_key": "total_amount",
                "tolerance": 0.02,
                "severity": "error",
            },
            {
                "id": "invoice_line_items_sum",
                "type": "table_sum",
                "name_zh": "明细行合计校验",
                "name_en": "Line Items Sum Check",
                "table_key": "line_items",
                "column_key": "amount",
                "target_key": "amount_excl_tax",
                "tolerance": 0.02,
                "severity": "warning",
            },
        ],
    },
    {
        "id": "tpl_contract_cn",
        "name": "商业合同关键条款",
        "category": "legal",
        "description": "从服务协议、采购合同、外包协议中精准抽取签约主体、合同总额、付款节点、交付周期及违约条款。",
        "system_prompt": (
            "你是一位企业法务与商务审核专家。请仔细阅读合同文本，精准抽取关键商业与法律条款。"
            "若条款分散或存在歧义，请在降低 confidence 的同时给出最准确的核心摘要。"
        ),
        "fields_schema": [
            {
                "key": "contract_title",
                "label": "合同名称",
                "field_type": "text",
                "required": True,
                "description": "合同首页主标题",
                "example": "企业级智能文档处理系统定制开发协议",
            },
            {
                "key": "contract_no",
                "label": "合同编号",
                "field_type": "text",
                "required": False,
                "description": "合同右上角或首页标明的编号",
                "example": "HT-2026-AI-0089",
            },
            {
                "key": "party_a",
                "label": "甲方（委托方）",
                "field_type": "text",
                "required": True,
                "description": "甲方企业或机构全称",
                "example": "华东供应链管理集团有限公司",
            },
            {
                "key": "party_b",
                "label": "乙方（受托方）",
                "field_type": "text",
                "required": True,
                "description": "乙方企业或服务商全称",
                "example": "深瞳数科软件工作室",
            },
            {
                "key": "contract_amount",
                "label": "合同总金额（元）",
                "field_type": "currency",
                "required": True,
                "description": "合同含税总价金额数字",
                "example": "168000.00",
            },
            {
                "key": "effective_date",
                "label": "签署/生效日期",
                "field_type": "date",
                "required": True,
                "description": "合同签署日期或生效起始日，格式 YYYY-MM-DD",
                "example": "2026-11-01",
            },
            {
                "key": "delivery_deadline",
                "label": "交付截止日期",
                "field_type": "date",
                "required": False,
                "description": "项目最终交付或验收截止日期",
                "example": "2027-01-15",
            },
            {
                "key": "payment_terms",
                "label": "付款方式与比例",
                "field_type": "text",
                "required": True,
                "description": "分期付款节点与比例说明（如 40%/40%/20%）",
                "example": "签约后 5 个工作日内支付 40%，上线验收支付 40%，质保期满支付 20%",
            },
            {
                "key": "liability_clause",
                "label": "违约与争议管辖",
                "field_type": "text",
                "required": False,
                "description": "逾期违约金比例及争议解决地/仲裁机构",
                "example": "每逾期一日按合同总额 0.1% 支付违约金；争议提交甲方所在地人民法院诉讼解决",
            },
        ],
        "validation_rules": [
            {
                "id": "contract_date_order",
                "type": "date_order",
                "name_zh": "生效日与交付日顺序校验",
                "name_en": "Contract Date Order Check",
                "start_key": "effective_date",
                "end_key": "delivery_deadline",
                "severity": "error",
            }
        ],
    },
    {
        "id": "tpl_resume_cn",
        "name": "候选人简历结构化解析",
        "category": "hr",
        "description": "将非标 PDF/图片简历快速转换为标准化人才库记录，提取联系方式、学历、工作年限、核心技能与最近履历。",
        "system_prompt": (
            "你是一位资深技术招聘官（HRBP）。请从候选人简历中准确提取关键招聘字段，"
            "技能标签请用中文逗号分隔，工作年限请换算为数字年数。"
        ),
        "fields_schema": [
            {
                "key": "candidate_name",
                "label": "候选人姓名",
                "field_type": "text",
                "required": True,
                "description": "简历顶部候选人真实姓名",
                "example": "林知远",
            },
            {
                "key": "target_role",
                "label": "求职意向/岗位",
                "field_type": "text",
                "required": True,
                "description": "应聘目标职位名称",
                "example": "高级 AI 全栈开发工程师",
            },
            {
                "key": "phone",
                "label": "联系电话",
                "field_type": "phone",
                "required": True,
                "description": "手机号码",
                "example": "138-0013-8826",
            },
            {
                "key": "email",
                "label": "电子邮箱",
                "field_type": "email",
                "required": True,
                "description": "个人联系邮箱",
                "example": "linzhiyuan.dev@example.com",
            },
            {
                "key": "years_experience",
                "label": "工作年限（年）",
                "field_type": "number",
                "required": True,
                "description": "累计全职工作年数（数字）",
                "example": "6",
            },
            {
                "key": "education",
                "label": "最高学历与院校",
                "field_type": "text",
                "required": True,
                "description": "毕业院校、专业及学历层次",
                "example": "浙江大学 · 计算机科学与技术 · 硕士",
            },
            {
                "key": "latest_company",
                "label": "最近就职公司与职位",
                "field_type": "text",
                "required": True,
                "description": "最近一段工作经历的公司名与头衔",
                "example": "极光智能科技有限公司 · 资深后端研发",
            },
            {
                "key": "core_skills",
                "label": "核心技术栈",
                "field_type": "text",
                "required": True,
                "description": "主要技能关键词，逗号分隔",
                "example": "Python, FastAPI, TypeScript, React, LLM Agent, RAG, PostgreSQL",
            },
            {
                "key": "expected_salary",
                "label": "期望薪资",
                "field_type": "text",
                "required": False,
                "description": "简历中注明的期望月薪或年薪范围",
                "example": "35K-42K · 15薪",
            },
        ],
        "validation_rules": [
            {
                "id": "resume_email_format",
                "type": "regex",
                "name_zh": "候选人邮箱格式校验",
                "name_en": "Candidate Email Format Check",
                "field_key": "email",
                "pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$",
                "severity": "warning",
            }
        ],
    },
]


BOL_FIELDS = {
    "bl_number": "提单号", "shipper": "发货人", "consignee": "收货人",
    "notify_party": "通知人", "vessel": "船名", "voyage": "航次",
    "port_of_loading": "装货港", "port_of_discharge": "卸货港",
    "container_numbers": "集装箱号（逗号分隔）", "container_count": "集装箱数",
    "package_count": "包装件数", "package_unit": "包装单位",
    "gross_weight_kg": "毛重 (KG)", "volume_cbm": "体积 (CBM)",
    "goods_description": "货物名称", "shipped_date": "装船日期",
}

BUILTIN_TEMPLATES.append({
    "validation_rules": [
        dict(id="bol_"+key, type="bol", field_key=key, severity="error",
             name_zh=zh, name_en=en, aliases=UNITS if key=="package_count" else {})
        for key, zh, en in [
            ("bl_number", "请填写提单号", "Enter the B/L number"),
            ("gross_weight_kg", "请核对毛重及单位（KG）", "Check gross weight and unit"),
            ("volume_cbm", "请核对体积及单位（CBM）", "Check volume and unit"),
            ("container_numbers", "请核对所有续页，柜号应无重复且数量与柜数相符", "Check all pages: unique container IDs must match the count"),
            ("container_count", "请填写整数柜数", "Check container count"),
            ("package_count", "请核对包装件数与包装单位是否一致", "Check package count and unit"),
        ]
    ],
    "id": "tpl_bill_of_lading", "name": "海运提单 / Bill of Lading",
    "category": "logistics", "description": "海运提单、柜号、包装件数、毛重和体积",
    "system_prompt": ("按整票提单提取，优先使用整票合计，不重复累加分柜明细。"
                      "区分柜数和包装件数，保留包装单位如 DRUMS、TANKS、CTNS。"
                      "柜号排除封条号。毛重统一为千克，体积统一为立方米。"
                      "数量仅返回数字，单位不明或缺失留空，禁止推测。"
                      "逐页查找集装箱号，包括续页、附件和分柜表。合并所有页的真实柜号，按出现顺序去重，"
                      "保留前导零，英文逗号和空格分隔。核对柜数，少号就重查每一页，不得推算补号。"
                      "船名和航次必须分栏，即使原文印在同一行也要拆开，航次去掉 V. 前缀，保留方向字母。"
                      "发货人、收货人、通知人仅填完整公司名或指示抬头，不含地址、电话、税号、联系人。"
                      "品名仅填商品名，排除浓度、包装说明和危险品条款。港口只写港名，不附国家。"
                      "包装单位保留 ISO TANKS 等完整规格。装船日期用 YYYY-MM-DD。"),
    "fields_schema": [
        dict(key=k, label=v, description=v, required=k=="bl_number",
             field_type="number" if k.endswith(("_count","_kg","_cbm")) else "date" if k=="shipped_date" else "text")
        for k,v in BOL_FIELDS.items()
    ],
})


def seed_builtin_templates(db: Session) -> None:
    """若内置模板不存在则自动写入，若已存在则幂等补齐新增字段（如 line_items 与 validation_rules）。"""
    for item in BUILTIN_TEMPLATES:
        existing = db.get(Template, item["id"])
        if existing is None:
            db.add(
                Template(
                    id=item["id"],
                    name=item["name"],
                    category=item["category"],
                    description=item["description"],
                    fields_schema=item["fields_schema"],
                    validation_rules=item.get("validation_rules", []),
                    system_prompt=item["system_prompt"],
                    is_builtin=True,
                )
            )
        else:
            if item["id"] == "tpl_bill_of_lading" and existing.is_builtin:
                ids = {rule.get("id") for rule in existing.validation_rules or []}
                existing.validation_rules = [*(existing.validation_rules or []),
                    *(rule for rule in item["validation_rules"] if rule["id"] not in ids)]
                if existing.system_prompt == item["system_prompt"].split("逐页查找")[0]:
                    existing.system_prompt = item["system_prompt"]
            # 幂等升级：为老数据库中的内置模板补全 validation_rules 和发票 line_items
            if not existing.validation_rules and item.get("validation_rules"):
                existing.validation_rules = item["validation_rules"]
            existing_keys = {f.get("key") for f in (existing.fields_schema or [])}
            missing_fields = [
                f for f in item["fields_schema"] if f.get("key") not in existing_keys
            ]
            if missing_fields:
                existing.fields_schema = [*(existing.fields_schema or []), *missing_fields]
    db.commit()
