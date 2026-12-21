# MailSystem

Windows 本地客户开发工作台，支持 IMAP 邮件同步、客户分组、回复跟踪和发送统计。

- 按车型或产品线分组管理客户，支持行内编辑。
- 读取收件箱及已发送文件夹，匹配客户往来、识别自动回复和退信。
- 首次同步后每 30 分钟检查一次邮箱。右上角显示最近成功同步时间。

## 启动

1. 安装 Windows 版 Python 3.10 或更新版本，确保命令行可运行 `py -3` 或 `python`。
2. 克隆仓库后双击 `Start Customer System.cmd`。页面地址为 [127.0.0.1:8766](http://127.0.0.1:8766/)。
3. 打开右上角「邮箱配置」，填写 IMAP 主机、TLS 端口（通常为 993）、邮箱账号及第三方授权码或应用密码。已发送文件夹可留空自动识别。凭据由 Windows DPAPI 加密保存在本地。

## 客户数据

首次启动会在本地创建 `app-data/model-pages.json`。它是 UTF-8 JSON 数组，每条记录可填写以下字段：

```json
[
  {
    "rowId": "example-001",
    "customer": "示例客户",
    "model": "示例分组",
    "country": "中国",
    "companyEmail": "sales@example.com",
    "website": "https://example.com"
  }
]
```

`rowId` 应在所有记录中唯一。批量载入时，在后台关闭期间写入客户文件，并以相同记录为 `app-data/live-mail.json` 的 `customers`，保留 `threads: []` 和 `syncedAt: null`。若没有现成的 `live-mail.json`，首次启动会从客户文件创建它。客户资料、邮件记录和邮箱凭据均存放在本地 `app-data/`。

## 开发检查

安装 Node.js 后执行 `node "Source code/navigation-test.cjs"`。
