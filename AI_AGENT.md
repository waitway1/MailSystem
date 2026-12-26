# MailSystem AI Agent Guide

本文档用于让能够访问本机 HTTP 服务的 AI 助手理解并操作 MailSystem。项目运行后，服务默认监听 `http://127.0.0.1:8766`。

## 启动项目

在 Windows 中运行根目录的 `Start Customer System.cmd`。停止服务运行 `Stop Customer System.cmd`。服务静态根目录是 `Source code/`，首页是 `index.html`。

AI 助手开始工作前应确认服务可访问，并先读取一次 `/api/state`。

## 安装和客户导入

当用户说“帮我安装此项目”时，AI 应指导或调用用户环境允许的安装工具完成以下步骤：确认 Windows Python 3.10 或更新版本，运行 `py -3 -m pip install -r "Source code/requirements.txt"`，运行 `Start Customer System.cmd`，然后检查 `http://127.0.0.1:8766/` 是否可访问。Node.js 只用于运行 `navigation-test.cjs`，不是系统运行依赖。

客户资料由用户发送给 AI 后导入。输入可以是 Excel、CSV、JSON、邮件内容或网页资料。AI 应先识别并整理 `rowId`、`customer`、`model`、`country`、`contact`、`companyEmail`、`website` 等字段，报告缺失字段、重复客户和无法确认的值，得到用户确认后再写入系统。导入完成后重新读取 `/api/state`，报告实际导入数量和失败记录。除非用户明确要求，AI 不应直接覆盖现有客户或删除旧数据。

```powershell
Invoke-RestMethod http://127.0.0.1:8766/api/state
```

## 数据原则

- 客户的稳定主键是 `rowId`。如果记录没有 `rowId`，使用当前系统返回的 `rowId` 或兼容键，不要用客户名称作为新的主键。
- 客户数据、邮件线程和发送记录保存在本机 `app-data/`。通过 API 读写，不要直接改写这些 JSON 文件。
- `/api/state` 返回的是经过客户编辑、旧邮箱编辑、删除记录、排除规则和发送策略处理后的可用状态。
- 读取到空客户列表时，先检查 `syncStatus`、服务日志和网络状态，不要直接把已有结果清空或判断数据已删除。
- 发送邮件、删除客户和批量修改前必须向用户展示拟执行对象和变更内容，并等待明确确认。

## 可用接口

### 读取状态

`GET /api/state`

返回 `customers`、`threads`、`modelNames`、`deletedKeys`、`syncStatus`、`mailConfigured`、`mailSettings` 和同步时间等字段。

常用客户字段包括 `rowId`、`customer`、`model`、`country`、`contact`、`companyEmail`、`website`、发送计数和暂停信息。字段可能因历史数据而缺失，AI 应按缺失字段处理，不要臆造值。

### 同步邮箱

`POST /api/sync`

请求体为 JSON 对象。空对象即可启动同步：

```json
{}
```

同步可能需要较长时间。启动后重新读取 `/api/state`，检查 `syncStatus`、`syncedAt`、`threads` 和客户发送记录。

### 编辑客户

`POST /api/customer-edit`

请求体：

```json
{
  "updates": [
    {
      "key": "row:example-001",
      "customer": "新客户名称",
      "country": "Germany",
      "contact": "负责人",
      "companyEmail": "sales@example.com"
    }
  ]
}
```

页面编辑使用 `row:<rowId>` 作为 `key`。提交后重新调用 `/api/state` 验证结果。

### 兼容旧邮箱编辑

`POST /api/email`

保留用于旧数据兼容。新操作优先使用 `/api/customer-edit`，除非需要处理没有 `rowId` 的历史记录。

### 修改车型名称

`POST /api/model-name`

```json
{
  "model": "原车型键",
  "name": "新的显示名称"
}
```

### 删除客户

`POST /api/delete`

请求体使用页面当前客户键。删除前必须显示客户名称、邮箱和键值，并取得明确确认。删除后重新读取 `/api/state`。

### 恢复客户

`POST /api/return-customer`

用于将已删除客户恢复到客户数据中。恢复后必须重新读取状态并确认记录出现。

### 邮箱设置

`POST /api/mail-settings`

用于保存邮箱连接设置。凭据由服务端按 Windows 本机机制处理。AI 不应在对话中重复展示授权码或密码。

### 发送记录

`POST /api/send-record`

用于登记发送结果。只有在用户明确确认发送流程并且调用方已经实际完成发送时才可使用，不能把预览或计划写成已发送。

## 推荐对话流程

1. 解析用户目标，判断是查询、编辑、同步、删除、恢复还是发送相关操作。
2. 调用 `GET /api/state`，使用 `rowId` 精确定位客户。
3. 查询操作直接基于最新状态回答，并标注同步时间或同步错误。
4. 修改操作先展示变更前后值，获得确认后调用对应 POST 接口。
5. 写操作完成后再次调用 `/api/state`，向用户报告实际保存结果。
6. 发送相关操作额外检查退信、暂停、排除规则、发送次数和本轮限制。没有明确确认时只生成计划或草稿。

## 可直接使用的指令

- “读取最新客户状态，列出本轮还可以发送的客户。”
- “同步邮箱，然后告诉我新增了哪些客户回复和退信。”
- “把 rowId 为 example-001 的客户邮箱改成 sales@example.com。”
- “找出最近收到回复但还没有处理的客户。”
- “显示某客户完整的收件和已发送往来。”
- “先生成发送计划，不要发送，也不要写入发送记录。”

## AI 连接说明

将本文件提供给 AI 可以让 AI 理解安装、导入和 API 规则，但普通网页聊天本身不能在用户电脑上执行安装命令，也不能直接访问 `127.0.0.1:8766`。具备本地终端和文件工具的 AI 客户端可以直接完成安装和调用。没有这些工具时，需要用户执行安装命令，或配置本地 HTTP/MCP 桥接服务。连接配置应放在 AI 客户端自己的工具配置中，不要把邮箱凭据、授权码或本机敏感数据写入本文件或提交到 GitHub。

## 验证

源码改动后，在 `Source code/` 目录运行：

```powershell
node navigation-test.cjs
```

测试通过后再向用户报告页面或 API 操作已完成。
