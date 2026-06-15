# 邮件分类与区间摘要报告

## 功能范围

当用户通过 `POST /run/163-mail` 读取指定日期范围内的 163 邮件时，系统会额外完成：

- 对区间内所有邮件进行分类。
- 判断邮件是否有价值。
- 对有价值邮件生成一段话精简摘要。
- 生成时间段内所有邮件的总体概览。
- 导出 `.txt` 或 `.xls` 报告文件。

## 分类类型

当前内置分类：

- `work`：工作邮件。
- `job`：求职/招聘邮件。
- `spam`：垃圾/营销邮件。
- `security`：账号安全邮件。
- `finance`：财务/账单邮件。
- `notification`：通知邮件。
- `personal`：个人邮件。
- `other`：其他邮件。

## 价值判断

系统根据以下因素计算价值分：

- 分类是否属于工作、求职、账号安全、财务或个人。
- 是否包含动作词，例如“请”“需要”“TODO”“action”“截止”“尽快”。
- 是否包含安全或财务关键词。
- 是否来自低价值营销类发件人。
- 垃圾/营销邮件默认降低价值分。

价值分大于等于 2 的邮件会进入单封邮件摘要列表。

## API 参数

`POST /run/163-mail` 新增参数：

```json
{
  "generate_mail_report": true,
  "report_formats": ["txt", "xls"],
  "report_output_dir": null
}
```

说明：

- `generate_mail_report`：是否生成邮件区间报告，默认 `true`。
- `report_formats`：支持 `txt` 和 `xls`。
- `report_output_dir`：自定义报告输出目录，不传时默认 `data/mail_reports/`。

## 返回结构

接口返回结果新增 `mail_report` 字段：

```json
{
  "mail_report": {
    "date_from": "2026-06-12",
    "date_to": "2026-06-12",
    "total_messages": 10,
    "valuable_messages": 4,
    "category_counts": {
      "work": 3,
      "job": 1,
      "spam": 2
    },
    "overview": "区间总体概览...",
    "classifications": [],
    "valuable_summaries": [],
    "export_paths": {
      "txt": "data/mail_reports/mail_digest_2026-06-12_to_2026-06-12.txt",
      "xls": "data/mail_reports/mail_digest_2026-06-12_to_2026-06-12.xls"
    }
  }
}
```

## 导出格式

- `.txt`：纯文本报告，包含总体概览、分类统计和有价值邮件摘要。
- `.xls`：Excel 可打开的 HTML 表格文件，无需安装额外依赖。

## 测试覆盖

新增测试覆盖：

- 工作/求职/垃圾邮件分类。
- 有价值邮件摘要生成。
- 区间总体概览生成。
- `.txt` 和 `.xls` 导出。
- 163 邮箱读取流程可关闭报告，避免测试污染真实输出目录。
