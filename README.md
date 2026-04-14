# Logistics Pre-entry Audit Skill

首版实现：对单个物流预录单 PDF 做自动核对。

## 核对资料存放位置
跨机器统一规则：默认核对资料目录固定为**项目根目录下的 `materials/`**。

也就是：

```bash
<project-root>/materials
```

例如你这台机器当前就是：

```bash
/Users/tzh/Projects/logistics-preentry-audit/materials
```

后续长期使用时，把报关明细 Excel 和报关资料 PDF 放这里。`sample file/` 只保留为样例，不再视为正式资料目录。

建议把核对用的参考资料集中放到一个资料根目录里，然后通过 `--materials-root` 或环境变量 `LOGISTICS_PREENTRY_MATERIALS_ROOT` 指定。

这个根目录下允许继续保留你自己的子目录结构，工具会递归查找：
- 报关明细 Excel
- `{IV NO}报关资料&申报要素.pdf`

预录单不放在这里。预录单是每次单独上传的输入文件，执行时直接把上传后的文件路径传给 CLI。

项目里已经预留了一个目录：
```bash
export LOGISTICS_PREENTRY_MATERIALS_ROOT="/Users/tzh/Projects/logistics-preentry-audit/materials"
```

之后把报关明细和报关资料 PDF 放到这个目录下面即可，文件不需要强制放在固定一层。

## 当前能力
- 提取订单号
- 解析 Excel `订单号 -> IV NO`
- 定位对应报关资料 PDF
- 核对汇总字段：IV NO、总箱数、毛重、净重、总数量、总金额
- 核对明细字段：品名、数量、单价、金额
- 输出 JSON 审计结果和差异说明

## NPM wrapper
这个项目现在提供了一个 npm CLI 包装层，外部命令是：

```bash
logistics-preentry-audit
```

它内部会调用现有 Python 核心，不会重写业务逻辑。
如果没有显式传 `--materials-root`，wrapper 会默认使用 `<project-root>/materials`。

本地安装包装层与技能链接：

```bash
cd /Users/tzh/Projects/logistics-preentry-audit
sh scripts/bootstrap-local.sh
```

这个安装脚本会同时执行：

```bash
python3 -m venv .venv
.venv/bin/python3 -m pip install --upgrade pip
.venv/bin/python3 -m pip install --no-build-isolation .
```

也就是会在项目内创建独立虚拟环境并安装 Python 依赖。
当前 PDF 文本提取使用纯 Python 的 `pypdf`，不再依赖系统级 `pdftotext`，更适合分发到 Windows。

之后可以直接运行：

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" \
  --message-only
```

## GitHub 发布说明
为了避免把业务资料和样例单据一起传上 GitHub，下面这些目录默认不纳入版本控制：

- `materials/`
- `sample file/`

这意味着：
- GitHub 仓库默认只包含代码、skill、包装脚本和文档
- 别的电脑拉下仓库后，需要自行把核对资料放进 `<project-root>/materials`

## 运行
```bash
cd /Users/tzh/Projects/logistics-preentry-audit
PYTHONPATH=src python3 -m logistics_preentry_audit "sample file/报关资料/预录单/BAZUS001172463上海锦语澄电子商务有限公司+30.pdf" --pretty
```

也可以只给文件名，再配合资料根目录：
```bash
cd /Users/tzh/Projects/logistics-preentry-audit
PYTHONPATH=src python3 -m logistics_preentry_audit "sample file/报关资料/预录单/BAZUS001172463上海锦语澄电子商务有限公司+30.pdf" --materials-root "sample file/报关资料" --pretty
```

## 只输出业务消息模版
```bash
PYTHONPATH=src python3 -m logistics_preentry_audit "sample file/报关资料/预录单/BAZUS001172463上海锦语澄电子商务有限公司+30.pdf" --message-only
```

## 限制
- 只支持可直接抽文本的 PDF
- 不做 OCR
- 不支持批量
- 不支持其他 Excel 模板
