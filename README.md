# 达妙机器人自动检索 MCP

**Damiao Robotics Auto-Retrieval MCP**

让 AI 助手在本地检索达妙科技的 4,537 页《机器人学笔记》，返回相关段落和 PDF 页码，放大查看公式与插图。启用[可选的对话集成](#可选的对话集成)后，提问时可自动检索并附上原文片段。

建库和检索都在本机完成，无需模型密钥、在线嵌入服务或独立的向量数据库。

> 这是一个独立的社区工具。仓库只提供程序及测试，不分发原书、逐页文本或索引。请自行取得有权使用的 PDF。开发和验证使用的是 gpf 的《机器人学笔记》（达妙科技，0.1 版，4,537 页）。

## 试一个问题

在连接了服务的客户端里问「机械臂伸直后，为什么有个方向动不了？请给出原书页码。」

在 0.1 版上，`search_book` 的首条结果指向 PDF 第 **2629** 页、第 109.1 节。可继续用 `read_page` 查看本页，或用 `page_image` 核对图和公式。页码从 PDF 第一页算起，可能与书内印刷页码不同。

| MCP 工具 | 参数示例 | 结果 |
| --- | --- | --- |
| `search_book` | `query="Delta 并联机器人 逆运动学", limit=3` | 章节、片段和本地 PDF 页码链接，最多 6 个不同页面 |
| `read_page` | `page=2630` | 指定页面的文本，最多 9,500 个字符 |
| `page_image` | `page=2630, region="bottom"` | PNG 页面截图，可选 `full`、`top`、`middle`、`bottom` |

## 安装

需要 Git 和 Python 3.11 或更高版本。以下步骤使用 Windows PowerShell，实测环境为 Windows、Python 3.13。macOS 和 Linux 可将 `python` 换成 `python3`，虚拟环境解释器路径换成 `.venv/bin/python`。

1. 克隆项目，在项目目录创建虚拟环境并安装依赖。

   ```powershell
   git clone https://github.com/NHK-DOT/damiao-robotics-auto-retrieval-mcp.git
   cd damiao-robotics-auto-retrieval-mcp
   python -m venv .venv
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   ```

2. 可先运行自检。测试会在临时目录生成三页示例 PDF，建立索引，通过 stdio 连接实际 MCP 服务并调用三个工具。此步无需原书。

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 test_smoke.py
   ```

3. 将自己的 PDF 放在 `build.py` 同级目录，命名为 `book.pdf`。构建完成后会生成 `book.sqlite3`。用命令行确认能查到原书页码。

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 build.py
   .\.venv\Scripts\python.exe -X utf8 search.py "机械臂伸直后有个方向动不了"
   ```

4. 在 MCP 客户端添加本地 stdio 服务。若使用 Codex CLI，可在仓库根目录执行以下命令。已配置同名服务的用户可以直接核对原设置。

   ```powershell
   $python = (Resolve-Path .\.venv\Scripts\python.exe).Path
   $server = (Resolve-Path .\server.py).Path
   codex mcp add robotics_kb -- $python -E -s -B -X utf8 $server
   codex mcp list
   ```

   其他支持 `mcpServers` 的客户端可参照下面的配置，将两处示例路径替换成上一步解析的绝对路径。仅合并 `robotics_kb` 条目，保留已有服务。

   ```json
   {
     "mcpServers": {
       "robotics_kb": {
         "command": "C:/projects/damiao-robotics-auto-retrieval-mcp/.venv/Scripts/python.exe",
         "args": ["-E", "-s", "-B", "-X", "utf8", "C:/projects/damiao-robotics-auto-retrieval-mcp/server.py"]
       }
     }
   }
   ```

5. 重新加载客户端或新建会话，检查工具列表。若阅读器忽略链接中的 `#page=`，可按需导出单页并验证内容。输出文件保存在本地 `pages/` 目录。

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 cite.py 2629 2630
   ```

## 索引和检索

`build.py` 读取 PDF 的文本层和目录，将重叠片段、倒排索引和潜在语义向量写入一个 SQLite 文件。0.1 版共生成 10,983 个片段，PDF 第 2 至 51 页为目录，仍可按页读取。文档词频来自中文双字和英文词，语义向量由本书语料的截断 SVD 得到，最高 128 维。

`search.py` 结合 BM25、语义相似度、术语别名和章节标题排序。公式编号可直接检索，例如 `式 (109.3)`。对于矩阵、上下标、正负号等易被 PDF 提取打乱的内容，请先看原图再转写。扫描件需要先具备可检索的文本层。

更换 PDF 后先停止读取旧索引的进程，再运行 `build.py`。脚本使用临时数据库，经完整性检查后替换旧索引。书、索引、临时库和导出单页共享 512 MiB 的建库预算。不同版本的页码和目录范围可能变化，换书时请将旧的 `pages/` 另行保存。

## 可选的对话集成

MCP 本身可独立运行。仅在需要自动附加检索片段时启用以下集成。

- **Codex** 的 `hook.py` 可作为 `UserPromptSubmit` 钩子运行。命令与 MCP 配置相同，将最后的 `server.py` 换成 `hook.py`，按客户端要求审核并启用。运行 `check_codex.py` 可检查支持该接口的 Codex CLI 上的服务及钩子状态。
- **OpenCode 1.x** 可将 `robotics-kb.js` 放入用户插件目录 `~/.config/opencode/plugins/`，启动前设置 `ROBOTICS_KB_HOME` 为本仓库的绝对路径，`ROBOTICS_KB_PYTHON` 为虚拟环境解释器的绝对路径。插件使用实验性消息转换接口，简短追问可能用到上一条用户消息。
- 在提问中加入 `[no-kb]` 可跳过本仓库的自动摘录。客户端或模型主动调用 MCP 工具由其自身设置控制。

## 验证和隐私

`python -X utf8 test_kb.py` 使用本地 0.1 版和已建索引验证全文、页码、检索、钩子与 MCP。缺少原书或索引时会跳过。使用 OpenCode 插件时可额外运行 `node test_opencode.mjs`，建议 Node.js 22.7+。测试无需模型密钥。

三个 MCP 工具只读，按需在内存中渲染页面。检索过程本身不连接云端。若客户端使用云端模型，模型提供方可能收到查询、命中的文本、图片和本地文件路径。请按资料使用权限和客户端隐私设置决定是否启用自动摘录。

## 许可

项目代码以 [AGPL-3.0-only](LICENSE) 发布。原书及其他输入文档的权利归各自权利人所有，代码许可不涵盖这些资料。
