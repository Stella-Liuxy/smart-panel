---
name: fetch-issue
description: 抓取并查看 issue。Use this when 用户说"issue"、"抓一下 issue"。
uses_mcp: true
---

## 什么时候用
- 用户说"抓一下 issue""看看这个仓库的 issue""fetch issue"等想查看 issue 的时候。

## 步骤
1. 先确认仓库名：如果用户给了就用，没给就问一句"哪个仓库"（如 owner/repo）。
2. 调用 MCP 工具 `fetch_issue`，把仓库名作为参数传进去。
3. 拿到返回后，把 issue 整理成编号 + 标题的清单，一行一个。
4. 如果用户要某个具体 issue 的详情，标注"当前 MCP 只返回列表，详情需进一步接入"。

## 不要做什么
- 不要自己编造 issue 内容，一切以 fetch_issue 工具返回为准。
- 不要跳过 MCP 工具、用自己脑子里猜的数据回答。
- 不要一次问一堆问题，先拿到列表再说。

## 怎么算做完了
把 issue 清单清清楚楚列出来，并标明数据来源是 MCP 工具 fetch_issue。
