# Function Calling 本地示例说明（Ollama / OpenAI-Compatible）

本项目演示了一个完整的 Function Calling 闭环：

1. 把用户问题 + 可用工具定义发给模型  
2. 模型返回 `tool_calls`（例如 `get_weather`）  
3. Python 脚本调用本地工具服务接口  
4. 工具结果回传给模型  
5. 模型生成最终自然语言回答（简体中文）

---

## 1. 你的 Python 解释器说明

你当前安装的 Python 在：

`E:\python\main\python.exe`

这就是“解释器可执行文件”（python.exe）。  
本 README 里所有命令都显式使用这个路径，确保不会跑错环境。

---

## 2. 项目文件结构

- `dify_function_calling_demo.py`  
  Function Calling 主流程脚本（调模型、接 tool_calls、调用工具、二次总结）
- `tool_server.py`  
  本地工具服务（FastAPI），暴露 `/tools/get_weather`
- `requirements.txt`  
  依赖版本

---

## 3. 先决条件

1. Python 已安装在 `E:\python\main\python.exe`  
2. 本机已安装 Ollama（如果你要用本地模型）  
3. 当前目录是项目目录：

```powershell
cd <project_dir>
```

---

## 4. 安装依赖

```powershell
E:\python\main\python.exe -m pip install -r requirements.txt
```

---

## 5. 启动工具服务（必须）

```powershell
E:\python\main\python.exe -m uvicorn tool_server:app --host 127.0.0.1 --port 8000
```

说明：
- `tool_server:app` = 加载 `tool_server.py` 里的 `app` 对象
- `127.0.0.1` = 仅本机访问
- `8000` = 服务端口

健康检查：

```powershell
curl http://127.0.0.1:8000/health
```

期待结果：

```json
{"ok":true}
```

---

## 6. 启动/检查 Ollama（可替换）

拉取模型：

```powershell
ollama pull qwen2.5:14b
```

若 Ollama 未启动：

```powershell
ollama serve
```

查看本地模型：

```powershell
ollama list
```

---

## 7. 运行 Function Calling 脚本

另开一个终端（工具服务终端保持运行）：

```powershell
cd <project_dir>
E:\python\main\python.exe dify_function_calling_demo.py
```

---

## 8. 环境变量配置说明

可选配置（PowerShell）：

```powershell
$env:OLLAMA_BASE_URL="http://127.0.0.1:11434/v1"
$env:OLLAMA_API_KEY="ollama"
$env:OLLAMA_MODEL_NAME="qwen2.5:14b"
$env:TOOL_SERVER_URL="http://127.0.0.1:8000"
$env:MAX_TOOL_ROUNDS="3"
$env:MAX_HTTP_RETRIES="2"
$env:RETRY_BACKOFF_SECONDS="0.8"
$env:MAX_MODEL_RETRIES="2"
```

参数含义：
- `OLLAMA_BASE_URL`：模型接口地址（OpenAI-Compatible）
- `OLLAMA_API_KEY`：鉴权字段；本地 Ollama 常用任意非空值（如 `ollama`）
- `OLLAMA_MODEL_NAME`：模型名（如 `qwen2.5:14b`）
- `TOOL_SERVER_URL`：本地工具服务地址
- `MAX_TOOL_ROUNDS`：最多进行几轮“模型决定调用工具 -> 工具执行”
- `MAX_HTTP_RETRIES`：工具接口失败时的 HTTP 重试次数
- `RETRY_BACKOFF_SECONDS`：重试等待基数（指数/递增退避）
- `MAX_MODEL_RETRIES`：模型请求失败时的重试次数

---

## 9. 重点：Ollama 只是默认配置，可替换为其他接口

`dify_function_calling_demo.py` 里虽然变量名写的是 `OLLAMA_*`，但本质上它调用的是 **OpenAI-Compatible Chat Completions**。  
所以你可以替换成任意兼容接口（包括 Dify 的 OpenAI 兼容网关、其他本地网关、云端代理等）。

只要改这三项即可：

1. `OLLAMA_BASE_URL` 改为你的兼容接口地址（例如 `https://your-endpoint/v1`）  
2. `OLLAMA_API_KEY` 改为你的 key  
3. `OLLAMA_MODEL_NAME` 改为目标模型名

脚本主体逻辑不用改。

---

## 10. 代码解析（dify_function_calling_demo.py）

### 10.1 配置区
- 读取 `base_url / api_key / model / 重试参数`
- 使用 `OpenAI(...)` 客户端连接兼容接口
- 使用 `httpx.Client(trust_env=False)`，避免被系统代理环境变量干扰

### 10.2 `TOOLS` 定义
- 声明可调用函数 `get_weather`
- 明确参数结构：`city`、`date(YYYY-MM-DD)`
- 这部分是给模型看的“函数说明书”

### 10.3 `SYSTEM_RULES`
- 规定调用行为：
- 天气问题先调工具
- 禁止编造工具结果
- 参数格式必须合法
- 出错后可修正并重试
- 最终输出简体中文

### 10.4 `call_local_tool(...)`
- 解析模型返回的函数参数 JSON
- 分发到 `get_weather` 对应的 HTTP 接口
- 请求失败时自动重试
- 返回统一错误结构，便于模型理解错误并修正下一次调用

### 10.5 `create_completion_with_retry(...)`
- 对模型请求做重试封装
- 处理偶发 5xx/网络抖动

### 10.6 `main()` 主流程
1. 发送首轮消息（系统规则 + 用户问题 + tools）
2. 如果模型返回 `tool_calls`，逐个执行工具
3. 将工具结果以 `role=tool` 回传模型
4. 模型二次生成最终答案
5. 若工具失败则提示模型修正参数并继续下一轮

---

## 11. 代码解析（tool_server.py）

### 11.1 `WeatherInput`
- 使用 Pydantic 严格校验输入
- `city` 不能为空
- `date` 必须是 `YYYY-MM-DD`

### 11.2 `GET /health`
- 健康检查接口，判断服务是否在线

### 11.3 `POST /tools/get_weather`
- 接收结构化参数
- 返回结构化结果（当前是 Demo 固定数据）
- 你后续可以替换为真实天气 API / 数据库 / 内部系统调用

---

## 12. 快速替换成你的业务函数

假设你要做“查订单”：

1. 在 `TOOLS` 里把 `get_weather` 改成 `query_order`，定义订单参数  
2. 在 `call_local_tool(...)` 新增 `query_order` 分发逻辑  
3. 在 `tool_server.py` 新增 `/tools/query_order` 实现  
4. 保持返回 JSON 结构稳定（建议统一 `ok/data/error_code/message`）

---

## 13. 常见问题排查

1. 打开浏览器看到 `Not Found`
- 正常，根路径 `/` 没定义
- 用 `http://127.0.0.1:8000/health` 或 `http://127.0.0.1:8000/docs`

2. `python` 命令不可用
- 直接用绝对路径运行：`E:\python\main\python.exe ...`

3. 模型请求报 502/连接失败
- 确认 `ollama serve` 正在运行
- 确认 `OLLAMA_BASE_URL` 正确
- 脚本已内置模型请求重试

4. 工具接口 422
- 说明入参校验没通过（常见是 `date` 格式不对）

5. 语言跑偏（非中文）
- 已在系统规则中限制简体中文；若仍偏离，可进一步强化系统提示词

---

## 14. 运行命令汇总

终端 1（启动工具服务）：

```powershell
cd <project_dir>
E:\python\main\python.exe -m uvicorn tool_server:app --host 127.0.0.1 --port 8000
```

终端 2（运行脚本）：

```powershell
cd <project_dir>
E:\python\main\python.exe dify_function_calling_demo.py
```
